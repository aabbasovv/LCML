import json
import sys
from datetime import timedelta
from pathlib import Path

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG, Param

ROOT = Path(__file__).resolve().parents[1]
STEPS = ("prepare", "evaluate", "validate", "publish")

with DAG(
    "shop_agent_lifecycle",
    schedule=None,
    catchup=False,
    max_active_runs=1,
    params={
        "version": Param("v2", enum=["v1", "v2", "v2.1", "v2.2", "v3_bad"]),
        "key": Param("dec17", type="string", pattern="^[a-zA-Z0-9_-]+$"),
    },
) as dag:
    previous = None
    for step in STEPS:
        task = BashOperator(
            task_id=step,
            cwd=str(ROOT),
            bash_command=f'bash scripts/python.sh -m pipeline.{step} "$VERSION" --key "$KEY"',
            env={"VERSION": "{{ params.version }}", "KEY": "{{ params.key }}"},
            append_env=True,
            retries=int(step == "evaluate"),
            retry_delay=timedelta(seconds=5),
        )
        if previous:
            previous >> task
        previous = task

if __name__ == "__main__":
    version, key = sys.argv[1], sys.argv[2]
    result = dag.test(run_conf={"version": version, "key": key})
    states = {ti.task_id: str(ti.state) for ti in result.get_task_instances()}
    record = dict(
        run_id=result.run_id, version=version, key=key, state=str(result.state), tasks=states
    )
    folder = ROOT / "artifacts" / "airflow"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / (result.run_id.replace(":", "_") + ".json")).write_text(json.dumps(record, indent=2))
    print(record)
    raise SystemExit(0 if result.state == "success" else 1)
