#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
export AIRFLOW_HOME="${LCML_AIRFLOW_HOME:-$HOME/.lcml-airflow}"
export AIRFLOW__CORE__DAGS_FOLDER="$PWD/dags"
export AIRFLOW__CORE__LOAD_EXAMPLES=False
venv="${AIRFLOW_VENV:-$HOME/airflow/airflow_venv}"
"$venv/bin/python" dags/shop_agent_lifecycle.py "$1" "${2:-dec17}"
