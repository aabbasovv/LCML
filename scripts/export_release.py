import json
from pathlib import Path
import mlflow
from app.release import verify
from pipeline.common import digest, read, save

mlflow.set_tracking_uri("sqlite:///mlflow.db")
client = mlflow.MlflowClient()
release = read(Path("release.json"))
name = release["name"]
model = client.get_model_version_by_alias(name, "champion")
if (
    str(model.version) != str(release["registry_version"])
    or model.run_id != release["run_id"]
    or model.tags["lifecycle"] != release["key"]
):
    raise RuntimeError("Release manifest does not match champion")
wrapper = mlflow.pyfunc.load_model(f"models:/{name}/{model.version}")
predictions = Path(client.download_artifacts(model.run_id, "evaluation/predictions.jsonl"))
bundle = dict(
    release=release, spec=wrapper.unwrap_python_model().spec, predictions_sha256=digest(predictions)
)
verify(release, bundle)
save(Path("serving.json"), bundle)
print(json.dumps(release))
