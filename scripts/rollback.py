import argparse
import json
from pathlib import Path
import subprocess
import time
from urllib.error import URLError

from app.release import verify
from pipeline.common import NAME, read, save
from pipeline.validate import registry, champion
from scripts.api_smoke import request

BASE = "http://127.0.0.1:8000"
ORIGINAL = "lcml-shop-api"
CANDIDATE = "lcml-shop-candidate"
SNAPSHOT = Path("runs/rollback-target.json")
EVIDENCE = Path("artifacts/rollback")


def docker(*args):
    return subprocess.check_output(
        ["docker", *args], text=True, encoding="utf8", timeout=45
    ).strip()


def inspect(name):
    obj = json.loads(docker("inspect", name))[0]
    if obj["HostConfig"]["PortBindings"]["8000/tcp"][0] != {
        "HostIp": "127.0.0.1",
        "HostPort": "8000",
    }:
        raise ValueError("Unexpected service port")
    volume = next(m["Name"] for m in obj["Mounts"] if m["Destination"] == "/state")
    return dict(
        container=name, id=obj["Id"], image=obj["Image"], tag=obj["Config"]["Image"], volume=volume
    )


def live(expected, url=BASE):
    for i in range(30):
        try:
            actual = request(url, "/version")
            if actual != expected:
                raise RuntimeError("Wrong running version")
            return actual
        except (ConnectionError, URLError):
            if i == 29:
                raise
            time.sleep(0.5)


def smoke(expected, url=BASE):
    live(expected, url)
    if request(url, "/health")["status"] != "ok":
        raise RuntimeError("Unhealthy service")
    result = request(
        url,
        "/ask",
        {
            "email": "anna.belova@example.com",
            "message": "Какой статус и сумма оплаты заказа A-107?",
        },
    )
    if result["version"] != expected["version"] or "7920" not in "".join(result["answer"].split()):
        raise RuntimeError("Unexpected inference result")
    return result


def matches(model, release):
    return (
        model is not None
        and model.run_id == release["run_id"]
        and str(model.version) == str(release["registry_version"])
        and model.tags.get("lifecycle") == release["key"]
    )


def snapshot():
    client = registry()
    current = read(Path("release.json"))
    bundle = read(Path("serving.json"))
    verify(current, bundle)
    if not matches(champion(client), current):
        raise RuntimeError("Registry mismatch")
    original = inspect(ORIGINAL)
    proof = dict(release=current, deployment=original, smoke=smoke(current))
    SNAPSHOT.parent.mkdir(exist_ok=True)
    EVIDENCE.mkdir(exist_ok=True, parents=True)
    save(SNAPSHOT, dict(**proof, bundle=bundle))
    save(EVIDENCE / "before.json", proof)


def restore(client):
    target = read(SNAPSHOT)
    original = target["deployment"]
    previous = target["release"]
    current = read(Path("release.json"))
    verify(previous, target["bundle"])
    if original != inspect(ORIGINAL) or previous != read(Path("release.previous.json")):
        raise RuntimeError("Rollback target has changed")
    model = client.get_model_version(NAME, str(previous["registry_version"]))
    if not matches(model, previous):
        raise RuntimeError("Rollback version mismatch")
    old = champion(client)
    if not (matches(old, current) or matches(old, previous)):
        raise RuntimeError("Unrelated champion")
    if docker("ps", "-q", "--filter", "name=^/" + CANDIDATE + "$"):
        candidate = inspect(CANDIDATE)
        if candidate["volume"] != original["volume"]:
            raise RuntimeError("Unexpected volume")
        docker("stop", CANDIDATE)
    docker("start", ORIGINAL)
    live(previous)
    client.set_registered_model_alias(NAME, "champion", str(model.version))
    save(Path("release.json"), previous)
    save(Path("serving.json"), target["bundle"])
    if not matches(champion(client), previous):
        raise RuntimeError("Alias mismatch")
    save(
        EVIDENCE / "after.json",
        dict(
            release=previous, deployment=inspect(ORIGINAL), smoke=smoke(previous), alias="champion"
        ),
    )
    print("Restored", previous["version"], original["image"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["snapshot", "restore"])
    if parser.parse_args().action == "snapshot":
        snapshot()
    else:
        restore(registry())
