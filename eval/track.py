"""Persist and read back scored runs. No release alias is touched."""
import argparse
import hashlib
import json
import platform
from pathlib import Path
from tempfile import TemporaryDirectory

import mlflow
from mlflow.tracking import MlflowClient

from .gate import passes, MIN_SUCCESS, MAX_REGRESSION
from .report import read, write
from .runner import PROMPTS, fingerprints
from .verify import checked_rows


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def log_experiment(folder):
    meta=read(folder/"manifest.json")
    if meta["sha256"]!=fingerprints() or meta["prompts"]!=PROMPTS:
        raise ValueError("Unexpected source version")
    runtime=read(folder/"runtime.json") if (folder/"runtime.json").exists() else {"runtime":"unrecorded"}
    hashes={**meta["sha256"],**{p.as_posix():digest(p) for p in Path("eval").glob("*.py")}}
    source_id=hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest()
    eval_id=hashlib.sha256(b"".join(Path(f"eval/cases_{s}.jsonl").read_bytes()
                                    for s in ("core","security"))).hexdigest()
    stats={v:checked_rows(folder/v,v) for v in PROMPTS}
    mlflow.set_tracking_uri("sqlite:///mlflow.db")
    experiment=mlflow.set_experiment("shop-support-agent")
    client=MlflowClient()
    result={"experiment_id":experiment.experiment_id,"name":experiment.name,
            "source_sha256":source_id,"eval_sha256":eval_id,"runs":{}}
    for version,summary in stats.items():
        with mlflow.start_run(run_name=version+"-full-24x3") as run:
            rid=run.info.run_id
            mlflow.set_tags({"stage":"evaluation","version":version,"code_sha256":source_id,
                             "role":"baseline" if version=="v1" else "candidate"})
            mlflow.log_params({k:v for k,v in meta.items() if k not in ("sha256","prompts")})
            mlflow.log_params({**runtime,"python":platform.python_version(),"mlflow":mlflow.__version__,
                               "prompt_version":version,"eval_sha256":eval_id,
                               "shop_sha256":hashes["data/shop.sql"],"enable_thinking":False,
                               "min_success":MIN_SUCCESS,"max_regression":MAX_REGRESSION,
                               "critical_limit":0,"champion":"none"})
            mlflow.log_metrics({**summary,"gate_pass":int(passes(summary))})
            for cat,values in read(folder/version/"categories.json").items():
                mlflow.log_metric("success_"+cat,values["success_rate"])
            mlflow.log_dict(hashes,"source_sha256.json")
            mlflow.log_text(f"python -m eval.runner --suite full --repeats 3 --out runs/{folder.name}\n"
                            f"python -m eval.report runs/{folder.name} {folder.as_posix()}\n"
                            f"python -m eval.track {folder.as_posix()}\n","commands.txt")
            mlflow.log_text(PROMPTS[version],"prompt.txt")
            mlflow.log_artifacts(str(folder/version),"evaluation")
            for filename in ("comparison.md","runtime.json","manifest.json","analysis.md"):
                if (folder/filename).exists():
                    mlflow.log_artifact(str(folder/filename))
            for name in [*hashes,"requirements-windows.txt"]:
                mlflow.log_artifact(name,"source/"+Path(name).parent.as_posix() if "/" in name else "source")
        saved=client.get_run(rid)
        if saved.info.status!="FINISHED" or any(saved.data.metrics[k]!=v for k,v in summary.items()):
            raise RuntimeError("MLflow read-back mismatch")
        with TemporaryDirectory() as tmp:
            for name in ("predictions.jsonl","summary.json","categories.json","errors.json"):
                path=client.download_artifacts(rid,"evaluation/"+name,tmp)
                if digest(Path(path))!=digest(folder/version/name):
                    raise RuntimeError("Artifact mismatch")
        result["runs"][version]=rid
        print(version,rid,"verified",flush=True)
    write(folder/"mlflow.json",result)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("folder",type=Path)
    log_experiment(parser.parse_args().folder)
