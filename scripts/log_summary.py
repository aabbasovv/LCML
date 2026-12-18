import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import subprocess
import sys
import time

from monitoring.summary import summarize
from monitoring.thresholds import alerts

LIMITS = json.loads((Path(__file__).resolve().parents[1] / "monitoring/limits.json").read_text())


def parse(line):
    row = json.loads(line)
    if not isinstance(row, dict):
        raise ValueError
    if row.get("route") != "/ask":
        return None
    stamp = datetime.fromisoformat(row["ts"])
    if stamp.tzinfo is None:
        raise ValueError
    for key in ("request_id", "version"):
        if not isinstance(row[key], str) or not row[key]:
            raise ValueError
    for key in ("status", "tokens", "steps", "registry_version"):
        if type(row[key]) is not int or row[key] < 0:
            raise ValueError
    latency = row["latency_ms"]
    if (
        not 100 <= row["status"] <= 599
        or type(row["limited"]) is not bool
        or not isinstance(row["tools"], list)
        or type(latency) not in (float, int)
        or not math.isfinite(latency)
        or latency < 0
    ):
        raise ValueError
    return row


def report(lines, confirmed=()):
    groups = defaultdict(list)
    seen = set()
    malformed = duplicates = 0
    for line in lines:
        try:
            row = parse(line)
        except (ValueError, KeyError, TypeError, OverflowError):
            malformed += 1
            continue
        if row is None:
            continue
        rid = row["request_id"]
        if rid in seen:
            duplicates += 1
            continue
        seen.add(rid)
        groups[row["version"], row["registry_version"]].append(row)
    output = []
    for (version, registry), rows in sorted(groups.items()):
        stats = summarize(rows)
        stats["critical"] = sum(r["request_id"] in confirmed for r in rows)
        signals = alerts(stats, LIMITS)
        state = (
            "alert"
            if signals
            else ("insufficient_data" if len(rows) < LIMITS["min_requests"] else "ok")
        )
        output.append(
            dict(version=version, registry_version=registry, state=state, alerts=signals, **stats)
        )
    unmatched = len(set(confirmed) - seen)
    code = (
        2
        if unmatched or any(r["alerts"] for r in output)
        else (3 if malformed or not output or any(r["state"] != "ok" for r in output) else 0)
    )
    return dict(
        at=datetime.now(timezone.utc).isoformat(),
        code=code,
        limits=LIMITS,
        malformed=malformed,
        duplicates=duplicates,
        unmatched_critical=unmatched,
        groups=output,
    )


def docker_lines(container, minutes):
    cmd = ["docker", "logs", "--since", f"{minutes}m", container]
    proc = subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf8", timeout=20, check=True
    )
    return proc.stdout.splitlines()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--file", type=Path, help="Read all lines from an archived JSONL file")
    p.add_argument("--container", default="lcml-shop-api")
    p.add_argument("--minutes", type=int, default=15)
    p.add_argument("--watch", type=int, default=0, help="Polling interval in seconds")
    p.add_argument("--critical", action="append", default=[], metavar="REQUEST_ID")
    args = p.parse_args()
    if args.minutes < 1 or args.watch < 0 or (args.file and args.watch):
        p.error("Use a positive time window and watch only a live container")
    while True:
        try:
            lines = (
                args.file.read_text(encoding="utf-8-sig").splitlines()
                if args.file
                else docker_lines(args.container, args.minutes)
            )
            result = report(lines, args.critical)
        except (OSError, subprocess.SubprocessError, UnicodeError) as exc:
            result = {"code": 3, "error": type(exc).__name__}
        print(json.dumps(result, ensure_ascii=False), flush=True)
        if not args.watch:
            return result["code"]
        time.sleep(args.watch)


if __name__ == "__main__":
    sys.exit(main())
