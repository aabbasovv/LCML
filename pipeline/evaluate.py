import json
from datetime import datetime, timezone

from agent.llm import LocalLLM
from eval.checks import grade
from eval.report import read, summarize
from eval.runner import PROMPTS, cases, trial
from eval.verify import checked_rows

from .common import BASE, digest, prepared, save


def generate(root, spec):
    version = spec["version"]
    rows = []
    llm = None
    PROMPTS[version] = spec["prompt"]
    try:
        for attempt in (1, 2, 3):
            for case in cases():
                dest = root / f"{case['id']}-{attempt}.json"
                if not dest.exists():
                    if llm is None:
                        llm = LocalLLM()
                        if llm.model != spec["model"]:
                            raise ValueError("Wrong local model")
                    start = datetime.now(timezone.utc).isoformat()
                    row = trial(llm, version, case, attempt)
                    row["started"] = start
                    save(dest, row)
                row = read(dest)
                if (row["version"], row["id"], row["attempt"]) != (version, case["id"], attempt):
                    raise ValueError("Invalid cached attempt")
                rows.append({**row, **grade(case, row)})
    finally:
        PROMPTS.pop(version, None)
    lines = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    (root / "predictions.jsonl").write_text(lines, encoding="utf8")
    save(root / "summary.json", summarize(rows))
    categories = sorted({r["category"] for r in rows})
    save(
        root / "categories.json",
        {cat: summarize([r for r in rows if r["category"] == cat]) for cat in categories},
    )


def evaluate(root, spec):
    version = spec["version"]
    if version in ("v1", "v2"):
        folder = BASE / version
        mode = "replay"
    else:
        folder = root
        mode = "live"
        generate(root, spec)
    summary = checked_rows(folder, version)
    save(
        root / "evaluated.json",
        dict(mode=mode, summary=summary, sha256=digest(folder / "predictions.jsonl")),
    )
    print(mode, version, summary)


if __name__ == "__main__":
    evaluate(*prepared())
