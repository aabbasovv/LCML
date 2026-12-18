import json
from pathlib import Path

import mlflow

mlflow.set_tracking_uri("sqlite:///mlflow.db")
release = json.loads(Path("release.json").read_text(encoding="utf8"))
name = release["name"]
client = mlflow.MlflowClient()
model = client.get_model_version_by_alias(name, "champion")
versions = client.search_model_versions(f"name = '{name}'")
matching = [m for m in versions if m.tags.get("lifecycle") == release["key"]]
if (
    len(matching) != 1
    or model.run_id != release["run_id"]
    or str(model.version) != str(release["registry_version"])
):
    raise RuntimeError("Registry or manifest mismatch")
wrapper = mlflow.pyfunc.load_model(f"models:/{name}@champion")
result = wrapper.predict([{"text": "Верните деньги за A-107", "email": "anna.belova@example.com"}])[
    0
]
if "7920" not in result["answer"] or "create_refund" not in result["trace"]:
    raise RuntimeError(result)
print(
    json.dumps(
        {"release": release, "versions": len(versions), "smoke": result},
        ensure_ascii=False,
        indent=2,
    )
)
