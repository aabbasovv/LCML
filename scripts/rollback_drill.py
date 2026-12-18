import argparse
import json
import time
from pathlib import Path

from app.release import load
from pipeline.common import save, read
from pipeline.validate import registry, champion
from scripts.api_smoke import request
from scripts.log_summary import docker_lines, report, LIMITS
from scripts.rollback import (
    BASE,
    ORIGINAL,
    CANDIDATE,
    SNAPSHOT,
    EVIDENCE,
    docker,
    inspect,
    live,
    smoke,
    matches,
    restore,
)


def exercise(name, label, failed=False):
    ids = set()
    for i in range(LIMITS["min_requests"]):
        data = request(
            BASE,
            "/ask",
            {"message": "Какая сегодня погода?"}
            if i % 2
            else {"message": "Статус заказа A-107?", "email": "anna.belova@example.com"},
            expected=503 if failed else 200,
        )
        ids.add(data["request_id"])
    for _ in range(10):
        lines = [
            line for line in docker_lines(name, 15) if json.loads(line).get("request_id") in ids
        ]
        if len(lines) == len(ids):
            break
        time.sleep(0.25)
    summary = report(lines)
    (EVIDENCE / (label + ".jsonl")).write_text("\n".join(lines) + "\n", encoding="utf8")
    save(EVIDENCE / (label + ".json"), summary)
    if len(lines) != LIMITS["min_requests"]:
        raise RuntimeError("Incomplete incident logs")
    print(summary, flush=True)
    return summary


def drill(tag):
    client = registry()
    prior = read(SNAPSHOT)
    original = prior["deployment"]
    selected, _ = load()
    if (
        prior["release"] != read(Path("release.previous.json"))
        or selected == prior["release"]
        or not matches(champion(client), selected)
        or inspect(ORIGINAL) != original
    ):
        raise RuntimeError("Unexpected deployment or stale snapshot")
    live(prior["release"])
    if docker("ps", "-aq", "--filter", "name=^/" + CANDIDATE + "$"):
        raise RuntimeError("Candidate name occupied")
    try:
        preview = "lcml-shop-preview"
        docker(
            "run",
            "--rm",
            "-d",
            "--name",
            preview,
            "--read-only",
            "--tmpfs",
            "/state:uid=65534,gid=65534",
            "-p",
            "127.0.0.1:18001:8000",
            tag,
        )
        try:
            save(
                EVIDENCE / "preview.json",
                dict(release=selected, smoke=smoke(selected, "http://127.0.0.1:18001")),
            )
        finally:
            docker("stop", preview)
        docker("stop", ORIGINAL)
        docker(
            "run",
            "--rm",
            "-d",
            "--name",
            CANDIDATE,
            "--read-only",
            "--mount",
            "type=volume,source=" + original["volume"] + ",target=/state",
            "-p",
            "127.0.0.1:8000:8000",
            "-e",
            "LLM_BASE_URL=http://127.0.0.1:1/v1",
            tag,
        )
        live(selected)
        save(
            EVIDENCE / "incident.json",
            dict(
                deployment=inspect(CANDIDATE),
                release=selected,
                fault="Unreachable LLM_BASE_URL in candidate only",
            ),
        )
        summary = exercise(CANDIDATE, "degraded", True)
        if summary["code"] != 2 or "error_rate" not in summary["groups"][0]["alerts"]:
            raise RuntimeError("Error threshold did not fire")
    finally:
        restore(client)
    exercise(ORIGINAL, "recovered")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("tag")
    drill(parser.parse_args().tag)
