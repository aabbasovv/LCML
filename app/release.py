import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def verify(release, bundle):
    spec = bundle["spec"]
    key = hashlib.sha256(
        json.dumps([spec, bundle["predictions_sha256"]], sort_keys=True).encode()
    ).hexdigest()
    if (
        key != release["key"]
        or bundle["release"] != release
        or any(spec[k] != release[k] for k in ("version", "model", "eval_sha256"))
    ):
        raise RuntimeError("Release mismatch")
    for file, digest in spec["sha256"].items():
        if (
            file.startswith(("agent/", "data/"))
            and hashlib.sha256((ROOT / file).read_bytes()).hexdigest() != digest
        ):
            raise RuntimeError("Mismatched file: " + file)
    return spec


def load():
    release = json.loads((ROOT / "release.json").read_text(encoding="utf8"))
    bundle = json.loads((ROOT / "serving.json").read_text(encoding="utf8"))
    return release, verify(release, bundle)
