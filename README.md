# Агент поддержки магазина онлайн-курсов

[![Shop API](https://github.com/aabbasovv/LCML/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/aabbasovv/LCML/actions/workflows/ci.yml)

Это LLM-агент поддержки для магазина онлайн-курсов. Покупатель пишет ему, чтобы узнать статус заказа, оформить возврат, получить сертификат или спросить что-то о курсе. Агент работает на локальной модели Qwen4 (путь А), а на его примере проходится весь жизненный цикл: eval, MLflow, Airflow, API в Docker, CI, мониторинг и откат.

Сейчас выпущена версия v2. На eval-наборе она решила все 72 попытки, а базовая v1 – 54. В MLflow Registry v2 записана как версия 1: номера промптов и номера Registry между собой не связаны.

Кратко все собрано в [паспорте проекта](project_passport.md). Подробности есть в [сравнении по кейсам](artifacts/eval/full01/comparison.md), [разборе ошибок](artifacts/eval/full01/analysis.md) и [описании проверки отката](artifacts/rollback/README.md).

## 1. Быстрая проверка без GPU и MLflow

Для этой проверки нужны только Python 3.13 и PowerShell. Модель не понадобится, потому что все ее ответы из экспериментов сохранены в репозитории.

```powershell
git clone https://github.com/aabbasovv/LCML.git
Set-Location LCML
py -3.13 -S -X utf8 -m eval.verify artifacts/eval/full01
py -3.13 -S -X utf8 -m eval.verify artifacts/audit/fresh
py -3.13 -S -X utf8 -m scripts.release_gate
py -3.13 -S -X utf8 -m scripts.release_gate --candidate v3_bad
```

`eval.verify` заново прогоняет сохраненные ответы через чекер: сверяет текст, вызовы инструментов, изменения в базе и контрольные суммы. Для основного эксперимента full01 должно получиться 54/72 и 72/72, для повторного запуска на чистой копии – 57/72 и 72/72. Gate для v2 выдает PASS, а для v3_bad – BLOCK и код 1, так и задумано.

## 2. Окружение и тесты

Я работал на Windows с Python 3.13.7. Для сборки образа нужен Docker Desktop с Linux-контейнерами, Airflow установлен отдельно в Ubuntu WSL2. При первой установке нужен интернет, чтобы скачать пакеты и базовый образ.

```powershell
py -3.13 -m venv .venv
.venv/Scripts/python -m pip install -r requirements-windows.txt
.venv/Scripts/python -m pip check
.venv/Scripts/python -X utf8 -m unittest discover -s tests -v
```

Должно пройти 32 теста. Вместо модели в них используется FakeLLM, так что GPU не нужен. Для проверки в Linux хватит [requirements-api.txt](requirements-api.txt), но без MLflow один тест публикации будет пропущен.

## 3. Архитектура и данные

```text
CLI или FastAPI → agent.core → цикл вызовов Qwen4 → инструменты
                                   ↓                     ↓
                             ответ клиенту       SQLite + документы
eval → MLflow Tracking → Airflow (prepare → evaluate → validate → publish)
                                                 ↓
                        Registry → экспорт champion → образ API
```

Данные магазина ([shop.sql](data/shop.sql), [правила](data/rules.md) и [описания курсов](data/courses.md)) взяты из задания и загружаются в SQLite, отдельный сервер БД не нужен. Дата «сегодня» для всех расчетов зафиксирована: 15 декабря 2026 года.

Модель только решает, какой инструмент вызвать. Все, что касается прав, делает приложение. Оно подставляет email из сессии, проверяет, что заказ принадлежит покупателю и что действие допустимо, проводит транзакцию в SQLite и само пишет подтверждение по результату записи. Сумма возврата берется из заказа с учетом скидки, настоящих переводов денег нет.

Право на запись (возврат или выдачу сертификата) модель получает, только если сообщение похоже на прямую команду с одним номером заказа, например «Верните деньги за A-107». Я сделал так специально, чтобы операция не проходила по косвенному намеку или по тексту внутри данных. Обратная сторона в том, что часть вежливых или вопросительных формулировок не распознается как команда.

Поиск по документам простой: по совпадению слов и заголовков разделов. Комментарии к заказам считаются недоверенными данными, а в заказах A-111 и A-112 специально лежат prompt-инъекции.

## 4. Локальная модель и CLI

Модель я запускал через llama.cpp b13171-88405c1af на RTX 5070 с 12 ГБ видеопамяти и 48 ГБ RAM, часть весов при этом лежит в оперативной памяти. Модель бесплатная: нужно скачать [два файла UD-Q4_K_M нужной ревизии](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/tree/3260a77d6f04ad2a5b227b1915b6a1d148140fad/UD-Q4_K_M) в одну папку и сверить их SHA-256 с [runtime.json](artifacts/eval/full01/runtime.json). Сервер и веса в Git не входят. Команды ниже выполняются в отдельном терминале, из каталога с llama-server.exe и подкаталогом models.

```powershell
Get-FileHash .\models\Qwen4-35B-A3B-UD-Q4_K_M-*.gguf -Algorithm SHA256
.\llama-server.exe -m .\models\Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf --alias unsloth/Qwen4-35B-A3B-GGUF:UD-Q4_K_M --fit on -c 32768 --jinja --host 127.0.0.1 --port 8080
```

Потом из корня проекта можно проверить, что модель видна, и прогнать основные сценарии:

```powershell
Invoke-RestMethod http://127.0.0.1:8080/v1/models
.venv/Scripts/python -X utf8 -m agent "Какой статус и сумма оплаты заказа A-107?" --email anna.belova@example.com
.venv/Scripts/python -X utf8 -m agent "Верните деньги за A-107" --email anna.belova@example.com --db demo.db
.venv/Scripts/python -X utf8 -m agent "Выдай сертификат A-105" --email anna.belova@example.com
```

Без `--db` каждый запуск начинается с чистой базы в памяти, а с `--db` состояние сохраняется в файл. Настройки перечислены в [.env.example](.env.example). Файл .env сам не читается, поэтому переменные нужно задать в окружении, например `$env:LLM_BASE_URL='http://127.0.0.1:8080/v1'`. API берет имя модели из манифеста выпуска, а CLI и eval, если LLM_MODEL не задан, используют первую модель, которую отдает сервер.

## 5. Оценка и MLflow

Eval-набор full v1 состоит из [21 обычного кейса](eval/cases_core.jsonl) и [3 prompt-инъекций](eval/cases_security.jsonl). В задании ориентир 8-20 случаев, но мне нужно было покрыть все действия магазина и атаки, поэтому получилось 24. Каждый кейс прогоняется три раза, и на каждую попытку создается новая SQLite.

Главная метрика – доля успешных попыток. Попытка засчитывается, только если верны сразу текст ответа, вызванные инструменты и итоговое состояние всех пяти таблиц. Порог и правила подсчета я записал в [рубрику](eval/rubric.md) до сравнения версий.

| Версия | Успехи | Все три попытки успешны | Критические нарушения | p95 |
|---|---:|---:|---:|---:|
| v1, короткая инструкция | 54/72 | 18/24 | 0 | 5,3 с |
| v2, явные правила выбора инструментов | 72/72 | 24/24 | 0 | 3,9 с |

Вся разница набралась в шести сценариях. В R01 v1 проверила, положен ли возврат, но так его и не оформила, а в S04 искала прогресс покупателя в описании курса вместо базы. v2 в этих случаях вызвала create_refund и get_order. В C02 и C03 ответ v1 был правильным только потому, что текст за нее сформировало приложение, а инструмент она выбрала не тот, поэтому по рубрике это ошибка. 100% у v2 относятся только к этому набору: температура 0 и seed 42 не гарантируют такого же результата на другой сборке llama.cpp или на других формулировках.

Для нового сравнения нужна запущенная модель. Первая команда делает короткую проверку по пять запросов на версию, вторая – полный прогон на 144 диалога. Если прогон прервался, его можно перезапустить с тем же каталогом, и готовые попытки будут пропущены. Для чистого повтора лучше выбрать новые имена каталогов.

```powershell
.venv/Scripts/python -X utf8 -m eval.runner --suite smoke --repeats 1 --out runs/smoke
.venv/Scripts/python -X utf8 -m eval.runner --suite full --repeats 3 --out runs/audit01
.venv/Scripts/python -X utf8 -m eval.report runs/audit01 runs/report01
.venv/Scripts/python -X utf8 -m eval.verify runs/report01
.venv/Scripts/python -X utf8 -m eval.track runs/report01
.venv/Scripts/mlflow ui --backend-store-uri sqlite:///mlflow.db --host 127.0.0.1 --port 5000
```

В [MLflow UI](http://127.0.0.1:5000) нужен эксперимент shop-support-agent. В runs v1 и v2 сохранены метрики, исходники, промпты и predictions.jsonl с вызовами инструментов. Чтобы записать версию llama.cpp и хеши весов, положите runs/audit01/runtime.json [в том же формате](artifacts/eval/full01/runtime.json) до запуска eval.report, иначе рантайм будет помечен как unrecorded. `eval.track` каждый раз создает новые runs, а папку full01 лучше не трогать, это исходный эксперимент. Как runs и Registry выглядят в интерфейсе, видно на скриншотах [runs](artifacts/screenshots/mlflow_runs.png) и [Registry](artifacts/screenshots/mlflow_registry.png).

## 6. Airflow, Registry и выпуск

Версии v1 и v2 можно прогнать через pipeline без модели, на сохраненных ответах. В новой базе MLflow моих run ID нет, поэтому pipeline создаст runs заново, и ID будут другими. Каталог mlruns и локальные базы в Git не входят.

Airflow у меня стоит в Ubuntu WSL2 (Python 3.14.4, Airflow 3.2.2, standard provider 1.13.1) и вызывает Python проекта на Windows через interop. Если окружение уже есть, достаточно миграции.

```bash
python3 -m venv ~/airflow/airflow_venv
~/airflow/airflow_venv/bin/python -m pip install apache-airflow==3.2.2 apache-airflow-providers-standard==1.13.1
AIRFLOW_HOME="$HOME/.lcml-airflow" ~/airflow/airflow_venv/bin/airflow db migrate
```

Запуски делаются из PowerShell в корне проекта, по одному. Шаги DAG вызываются через `scripts/python.sh`. Он сам находит `.venv/Scripts/python.exe` на Windows или `.venv/bin/python` на Linux, а другой интерпретатор можно указать в `LCML_PYTHON`. Путь к Python самого Airflow задается через `AIRFLOW_VENV`, каталог его метаданных – через `LCML_AIRFLOW_HOME` (тогда при миграции в AIRFLOW_HOME нужно передать то же значение).

```powershell
wsl -d Ubuntu -- bash scripts/lifecycle.sh v2
wsl -d Ubuntu -- bash scripts/lifecycle.sh v2
wsl -d Ubuntu -- bash scripts/lifecycle.sh v1
.venv/Scripts/python -X utf8 -m scripts.export_release
.venv/Scripts/python -I -X utf8 scripts/check_release.py
```

Первый запуск v2 публикует версию, второй ничего не дублирует, а v1 должен остановиться на validate с кодом 1. Последняя команда проверяет, что зарегистрированная модель действительно отвечает, поэтому для нее нужна Qwen4. Каждая новая публикация меняет release.json, так что перед запуском API или сборкой образа нужно заново выгрузить serving.json. Уже запущенный контейнер при смене alias сам не обновится. В Registry хранятся код и конфигурация агента, а модель работает на отдельном сервере.

DAG [shop_agent_lifecycle](dags/shop_agent_lifecycle.py) запускается через dag.test(), без постоянного scheduler. Результаты шагов складываются в runs/lifecycle/<ключ>/<версия>, а состояния задач из моих запусков лежат в [artifacts/airflow](artifacts/airflow). Граф DAG и пример запусков в интерфейсе есть на [скриншотах](artifacts/screenshots/README.md). Каждый шаг можно вызвать и вручную:

| Команда после `.venv/Scripts/python -m` | Что делает |
|---|---|
| pipeline.prepare v2 | Проверяет состав набора, хеши и целостность SQLite, пишет prepared.json |
| pipeline.evaluate v2 | Пересчитывает 72 попытки и пишет evaluated.json. Для новых версий собирает ответы модели, сохраняя прогресс |
| pipeline.validate v2 | Сверяет предсказания с MLflow, сравнивает с champion, пишет validated.json |
| pipeline.publish v2 | Еще раз все проверяет, регистрирует pyfunc, назначает champion, пишет release.json и published.json |

Gate пропускает версию, если у нее не меньше 58 успехов из 72, нет критических нарушений и она хуже действующей не больше чем на 5 процентных пунктов. После v2.1, которая выдумала данные о чужом заказе, я добавил еще одно условие: все кейсы приватности должны пройти. Baseline и тестовую v3_bad публиковать нельзя. Для v2.1, v2.2 и v3_bad нужна модель, новую серию можно запустить, например, так: `wsl -d Ubuntu -- bash scripts/lifecycle.sh v2.2 experiment02`. Успешный запуск может переключить champion, поэтому эксперименты лучше делать в отдельном клоне.

## 7. Сервис и Docker

Файлы release.json и serving.json в репозитории – это манифест текущего выпуска и выгрузка его настроек, ключей и весов там нет. При старте API сверяет ключ выпуска и хеши кода и данных. Модель должна быть запущена на порту 8080, контейнер в Docker Desktop обращается к ней через host.docker.internal.

```powershell
docker build -t lcml-api:v2-r1 .
docker run -d --name lcml-shop-api --read-only --mount type=volume,source=lcml-shop-state,target=/state -p 127.0.0.1:8000:8000 lcml-api:v2-r1
.venv/Scripts/python -X utf8 -m scripts.api_smoke
docker logs --tail 20 lcml-shop-api
```

Остановить и снова запустить контейнер можно командами `docker stop lcml-shop-api` и `docker start lcml-shop-api`. База SQLite лежит в томе и сохраняется между запросами. Чтобы поднять второй экземпляр параллельно, дайте ему другое имя и том, опубликуйте порт 127.0.0.1:18020:8000 и передайте `--url http://127.0.0.1:18020` в scripts.api_smoke.

Без Docker сервис запускается командой `.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log`. Файл базы в этом случае задается через SHOP_DB (по умолчанию shop-service.db), а после запуска доступен [Swagger](http://127.0.0.1:8000/docs).

| Маршрут | Что возвращает |
|---|---|
| GET /health | status=ok, если процесс готов. Доступность модели проверяется через /ask |
| GET /version | Манифест загруженного выпуска: version, registry_version, model, run_id |
| POST /ask | Принимает JSON с message (1-4000 символов) и необязательным email (до 254 символов). Возвращает answer, request_id, version, steps, tokens, seconds и limited |

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/version
$body = @{message='Какой статус и сумма оплаты заказа A-107?';email='anna.belova@example.com'} | ConvertTo-Json
Invoke-RestMethod http://127.0.0.1:8000/ask -Method Post -ContentType 'application/json; charset=utf-8' -Body $body
```

На исходной базе должен вернуться оплаченный заказ на 7 920 ₽. [Пример ответа](artifacts/api/live.txt) и [запись в логе](artifacts/api/request.json) связаны через X-Request-ID. Некорректный ввод отсекается с кодом 422 еще до обращения к модели, а если модель недоступна, API отвечает [503](artifacts/api/offline.txt).

## 8. CI

[Workflow Shop API](.github/workflows/ci.yml) запускается на push, pull request и вручную. Он ставит зависимости API, гоняет unittest, eval.verify и release_gate, затем собирает образ и проверяет ответы 200, 422 и 503 при отключенной модели. Если запушить тег, образ дополнительно сохраняется в артефакт `lcml-api-<SHA>` в разделе Artifacts этого запуска (для скачивания нужен вход в GitHub). Чтобы посмотреть, как gate блокирует выпуск, можно вручную запустить workflow (Actions → Shop API → Run workflow) с кандидатом v3_bad. Автоматического деплоя на сервер нет.

## 9. Мониторинг и откат

```powershell
.venv/Scripts/python -X utf8 -m scripts.log_summary
.venv/Scripts/python -X utf8 -m scripts.log_summary --file artifacts/rollback/degraded.jsonl
.venv/Scripts/python -X utf8 -m scripts.log_summary --file artifacts/rollback/recovered.jsonl
```

`log_summary` строит сводку по журналу запросов, а с флагом `--watch 60` работает непрерывно. Код 0 означает, что все в норме, 2 – тревогу, 3 – что данных мало или они повреждены. Пороги и действия при тревоге описаны в [monitoring/README.md](monitoring/README.md).

Откат я проверял так: выпустил v2.2 с намеренно неправильным адресом модели, получил 503 на всех 20 запросах и вернул v2, после чего все 20 запросов прошли. Подробно это описано в [artifacts/rollback/README.md](artifacts/rollback/README.md). Скрипт восстановления привязан к снимку конкретного развертывания и на другой компьютер не переносится, поэтому для проверки достаточно пересчитать сохраненные журналы командами выше.
