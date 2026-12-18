import argparse
from pathlib import Path
from app.release import load
from eval.gate import passes
from eval.verify import checked_rows
from eval.report import read
from pipeline.common import digest


def check(version):
    folder = (
        Path("artifacts/eval/full01") / version
        if version in ("v1", "v2")
        else Path("artifacts/airflow") / version
    )
    stats = checked_rows(folder, version)
    privacy = read(folder / "categories.json")["privacy"]["success_rate"] == 1
    if not passes(stats) or not privacy:
        return False
    release, _ = load()
    if release["version"] != version:
        return False
    return digest(folder / "predictions.jsonl") == read(Path("serving.json"))["predictions_sha256"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", choices=["v1", "v2", "v2.1", "v2.2", "v3_bad"])
    version = parser.parse_args().candidate or load()[0]["version"]
    ok = check(version)
    print(version, "PASS" if ok else "BLOCK")
    raise SystemExit(0 if ok else 1)
