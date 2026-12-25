# AGM-01 — сценарий изолированного тестового прогона

Дата подготовки: 2026-12-25  
Контур: локальный / cloud agent, **не production**.

## Ограничения контура

- Одноразовая SQLite: `/tmp/agm01-contour/agm01.db` или pytest `sqlite:///:memory:`
- Артефакты: `/tmp/agm01-contour/artifacts` либо `tmp_path` pytest
- `TELEGRAM_POLLING_ENABLED=false`
- `TELEGRAM_PROACTIVE_NOTIFY_ENABLED=false`
- `TELEGRAM_STAGE_NOTIFY=false`
- GitHub token не задан
- Cursor executor не задан
- `ORCHESTRATION_ENGINE=rule_based` для детерминированного прогона
- Production URL, production БД и production `.env` не используются
- Тесты, которые делают `drop_all`, запускаются только на тестовой БД

## Синтетическая задача

```text
#TASK Составить план организации учебного соревнования, без внешних отправок и изменения реальных систем
```

Ожидаемый triage: `EVENTS` / `judging_rules` / `PLAN` / `OWNER_APPROVAL_IF_PUBLIC`.

## Автоматический прогон

Синтаксис shell-скриптов и встроенных Python-фрагментов:

```bash
bash scripts/agm01_check_scripts.sh
```

Полный изолированный контур:

```bash
bash scripts/agm01_isolated_contour.sh
```

Либо точечно:

```bash
DATABASE_URL=sqlite:///:memory: OWNER_API_KEY=test_key_for_smoke \
  python3 -m pytest tests/test_agm01_acceptance.py tests/test_agm01_scripts.py tests/test_e2e_api_flow.py -q --tb=short
```

## Каноническая последовательность

1. Intake: `POST /api/tasks`
2. Orchestration: `POST /api/tasks/{id}/pipeline/run`
3. Audit: `triage_done` → `pipeline_done` → `roundtable_done` → `orchestration_done`
4. Документы: verdict + report
5. Статус `WAIT_OWNER`
6. До решения владельца: `POST /execution/start` → 409, `POST /pipeline/start` → 409
7. Человеческий Approve владельца
8. Проверка истории решения и конечного статуса
9. Отдельно Rework / Clarify
10. Повторный `pipeline/run` на `WAIT_OWNER` не должен запускать команду повторно

## Ручной Approve владельца

Автотест может вызвать `/approve` как контракт API. Критерий письма требует **отдельное человеческое нажатие**.

Скрипт ручного Approve запускается **только из чистой изолированной копии** репозитория:

- в корне копии нет `.env`, `.env.local`, `.env.server.local` и других реальных env-файлов (`.env.example` допустим);
- в окружении нет боевых токенов: `TELEGRAM_BOT_TOKEN`, `GH_TOKEN`, `GITHUB_TOKEN`, `CURSOR_API_KEY`, `OPENAI_API_KEY` и связанных ключей;
- `OWNER_API_KEY`, если задан, равен только локальному `agm01-local-only`;
- `APP_ENVIRONMENT` не равен `production`;
- `DATABASE_URL`, если задан, указывает только на SQLite.

Если условие нарушено, скрипт завершается с кодом 2 и **не** поднимает dashboard. Сначала уберите `.env` и токены из этой копии. Не копируйте production `.env` в тестовый контур.

Предпроверка без запуска сервера:

```bash
bash scripts/agm01_owner_manual_approve.sh --guard-only
```

Запуск dashboard:

```bash
bash scripts/agm01_owner_manual_approve.sh
```

Дальше Owner:

1. Открывает `http://127.0.0.1:18080/login`
2. Входит паролем тестового контура
3. Создаёт синтетическую задачу
4. Дожидается `WAIT_OWNER`
5. Читает verdict/report
6. Сам нажимает Approve
7. Проверяет, что внешних отправок нет

Агент не подменяет это нажатие.

## Rework / Reject

- Отдельного mission-level `POST /reject` нет (404).
- Reject текущего вердикта = `POST /rework`: Approval становится `REJECTED`, команда проходит новый круг, execution не стартует.
- Clarify = `NEED_INFO`, execution недоступен.

## Fallback провайдера

- `ORCHESTRATION_ENGINE=auto` + пустой ответ CrewAI + `ALLOW_FALLBACK=true` → rule-based, миссия доходит до `WAIT_OWNER`
- `ALLOW_FALLBACK=false` → triage падает с `CrewAI triage required`, тихого fallback нет
