# Скриншоты MLflow и Airflow

**MLflow** снят 18 декабря по копии моей базы mlflow.db, в которой лежат все эксперименты проекта.

- [mlflow_runs.png](mlflow_runs.png): эксперимент shop-support-agent, пять runs (v1, v2, v2.1, v2.2, v3_bad) и их главные метрики. У v1 success_rate 0,75 и gate_pass 0, у v2 – 1 и 1.
- [mlflow_registry.png](mlflow_registry.png): модель shop-support-agent в Registry. Версия 1 – это v2, на нее указывает alias champion. Версия 2 – это v2.2, оставшаяся после проверки отката.

**Airflow.** Моя база Airflow лежит внутри WSL, поэтому интерфейс я снимал на отдельном проверочном прогоне того же DAG на Linux 18 декабря (ключ e2e). Мои основные запуски на Windows/WSL сохранены в [artifacts/airflow](../airflow).

- [airflow_graph.png](airflow_graph.png): граф DAG shop_agent_lifecycle, prepare → evaluate → validate → publish.
- [airflow_overview.png](airflow_overview.png): три запуска подряд. Первый выпуск v2 прошел успешно, повтор v2 тоже прошел и не создал новую версию, а у v1 упал validate, и publish получил статус upstream_failed.
