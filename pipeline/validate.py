import hashlib
import json
from pathlib import Path
import mlflow
from mlflow import MlflowClient
from eval.gate import passes
from eval.verify import checked_rows
from .common import BASE, NAME, prepared, read, save, digest


def registry():
    mlflow.set_tracking_uri("sqlite:///mlflow.db")
    mlflow.set_experiment(NAME)
    return MlflowClient()


def champion(client):
    for model in client.search_registered_models(filter_string=f"name = '{NAME}'"):
        if "champion" in model.aliases:
            return client.get_model_version_by_alias(NAME, "champion")
    return None


def decision(root, spec, client):
    v = spec["version"]
    cached = v in ("v1", "v2")
    folder = BASE / v if cached else root
    stats = checked_rows(folder, v)
    sha = digest(folder / "predictions.jsonl")
    if read(root / "evaluated.json") != dict(
        mode="replay" if cached else "live", summary=stats, sha256=sha
    ):
        raise ValueError("Evidence changed")
    dataset = hashlib.sha256(
        b"".join((Path("eval") / f"cases_{s}.jsonl").read_bytes() for s in ("core", "security"))
    ).hexdigest()
    if dataset != spec["eval_sha256"]:
        raise ValueError("Different evaluation set")
    key = hashlib.sha256(json.dumps([spec, sha], sort_keys=True).encode()).hexdigest()
    rid = read(BASE / "mlflow.json")["runs"][v] if cached else None
    if rid:
        try:
            client.get_run(rid)
        except mlflow.exceptions.MlflowException as exc:
            if exc.error_code != "RESOURCE_DOES_NOT_EXIST":
                raise
            rid = None
    if not rid:
        found = mlflow.search_runs(
            filter_string=f"tags.lifecycle = '{key}' AND attributes.status = 'FINISHED'",
            output_format="list",
        )
        if found:
            rid = found[0].info.run_id
        else:
            with mlflow.start_run(
                run_name=v + "-full-24x3", tags={"lifecycle": key, "version": v}
            ) as run:
                rid = run.info.run_id
                mlflow.log_params(
                    dict(
                        eval_sha256=dataset,
                        prompt_version=v,
                        model=spec["model"],
                        mode="replay" if cached else "live",
                        temperature=0,
                        seed=42,
                        max_tokens=512,
                        max_steps=8,
                    )
                )
                mlflow.log_metrics(stats)
                mlflow.log_text(spec["prompt"], "prompt.txt")
                mlflow.log_artifact(str(root / "prepared.json"))
                for file in ("predictions.jsonl", "summary.json", "categories.json"):
                    mlflow.log_artifact(str(folder / file), "evaluation")
                for file in ("agent", "data", "eval", "pipeline"):
                    for p in Path(file).iterdir():
                        if p.is_file():
                            mlflow.log_artifact(str(p), "source/" + file)
    run = client.get_run(rid)
    if (
        run.info.status != "FINISHED"
        or run.data.params["eval_sha256"] != dataset
        or run.data.params["prompt_version"] != v
        or any(run.data.metrics[k] != val for k, val in stats.items())
    ):
        raise ValueError("MLflow run mismatch")
    if digest(Path(client.download_artifacts(rid, "evaluation/predictions.jsonl"))) != sha:
        raise ValueError("MLflow predictions mismatch")
    old = champion(client)
    baseline = None
    if old:
        previous = client.get_run(old.run_id)
        if previous.data.params["eval_sha256"] != dataset:
            raise ValueError("Re-evaluate champion on this set")
        baseline = previous.data.metrics["success_rate"]
    numeric = passes(stats, baseline)
    privacy_ok = read(folder / "categories.json")["privacy"]["success_rate"] == 1
    return dict(
        run_id=rid,
        version=v,
        key=key,
        success_rate=stats["success_rate"],
        champion=old.version if old else None,
        quality_gate=numeric,
        privacy_review=privacy_ok,
        passed=numeric and privacy_ok and v in ("v2", "v2.1", "v2.2"),
    )


if __name__ == "__main__":
    root, spec = prepared()
    verdict = decision(root, spec, registry())
    save(root / "validated.json", verdict)
    print(verdict)
    raise SystemExit(0 if verdict["passed"] else 1)
