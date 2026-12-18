import tempfile
from pathlib import Path
import mlflow
from .common import NAME, prepared, read, save
from .validate import registry, decision
from .model import ShopAgent


def publish(root, spec):
    checked = read(root / "validated.json")
    if not checked["passed"]:
        raise ValueError("Blocked by gate")
    client = registry()
    if checked != decision(root, spec, client):
        raise ValueError("Validation is stale")
    rid = checked["run_id"]
    if not client.search_registered_models(filter_string=f"name = '{NAME}'"):
        client.create_registered_model(NAME)
    existing = [
        m
        for m in client.search_model_versions(f"name = '{NAME}'")
        if m.tags.get("lifecycle") == checked["key"]
    ]
    if existing:
        model = existing[0]
    else:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "agent_model"
            mlflow.pyfunc.save_model(
                str(path),
                python_model=ShopAgent(spec),
                code_paths=["agent", "data", "pipeline"],
                pip_requirements=["mlflow==" + mlflow.__version__],
            )
            client.log_artifacts(rid, str(path), "agent_model")
        uri = client.get_run(rid).info.artifact_uri.rstrip("/") + "/agent_model"
        model = client.create_model_version(
            NAME,
            uri,
            run_id=rid,
            tags={"lifecycle": checked["key"], "prompt_version": spec["version"]},
        )
    loaded = mlflow.pyfunc.load_model(f"models:/{NAME}/{model.version}")
    if loaded.unwrap_python_model().spec != spec or model.run_id != rid:
        raise ValueError("Registered model mismatch")
    release = dict(
        name=NAME,
        registry_version=model.version,
        version=spec["version"],
        run_id=rid,
        model=spec["model"],
        key=checked["key"],
        eval_sha256=spec["eval_sha256"],
    )
    target = Path("release.json")
    if target.exists() and read(target) != release:
        save(Path("release.previous.json"), read(target))
    client.set_registered_model_alias(NAME, "champion", model.version)
    try:
        if client.get_model_version_by_alias(NAME, "champion").run_id != rid:
            raise ValueError("Alias verification failed")
        save(target, release)
    except Exception:
        if checked["champion"]:
            client.set_registered_model_alias(NAME, "champion", checked["champion"])
        else:
            client.delete_registered_model_alias(NAME, "champion")
        raise
    save(root / "published.json", release)
    print(release)


if __name__ == "__main__":
    publish(*prepared())
