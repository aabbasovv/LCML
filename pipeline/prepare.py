from contextlib import closing
from agent.db import connect
from eval.runner import cases
from .common import context, save


if __name__ == "__main__":
    root, spec = context()
    cases()
    with closing(connect()) as db:
        if (
            db.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
            or db.execute("PRAGMA foreign_key_check").fetchall()
        ):
            raise ValueError("Invalid seed database")
    save(root / "prepared.json", spec)
    print(root, "prepared")
