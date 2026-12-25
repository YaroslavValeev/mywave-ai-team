# AGM-01_REPORT

**Тема:** подтверждение runtime, версии и полного цикла человеческого согласования  
**Дата аудита:** 2026-12-25, около 13:00–13:10 MSK  
**Репозиторий:** `YaroslavValeev/mywave-ai-team`  
**Ветка проверки кода:** `main` @ `5c16cb7aaf21557bfaeb035e3813945410dc7517`  
**Production:** только чтение. Образ не пересобирался, `.env` не менялся, секреты не читались в отчёт.

Статус приёмки: **частично закрыта**.  
Автоматический изолированный цикл доказан. Provenance production-образа = **UNKNOWN**. Фактический production engine по трассировке = **UNKNOWN**. Человеческий Approve владельца в тестовой среде **ещё не выполнен**.

---

## 1. Что обнаружено

### 1.1 Публичный production (read-only HTTP)

Проверено 2026-12-25 13:00 MSK:

| Проверка | Результат |
|---|---|
| `GET https://agm.mywavewake.ru/health` | `200`, `status=ok` |
| `release.version` | `dev` |
| `release.commit_sha` | `unknown` |
| `release.environment` | `production` |
| `release.build_timestamp` | `unknown` |
| `release.migration_version` | `007` |
| `GET /login` | `200`, форма «Пароль владельца» |
| `GET /` | `200`, та же форма входа, без обхода auth |
| `GET /office` | `200`, форма входа без сессии |
| `GET /owner` без авторизации | `401` |
| `GET /api/system/health` без авторизации | `401` |
| `GET /api/system/release` без авторизации | `401` |
| legacy AGM hostname `/health` | недоступен / ошибка TLS; канонический хост сейчас `agm.mywavewake.ru` |

Факт письма подтверждён: публичный `/health` живой, но provenance релиза пустой (`dev` / `unknown`).

Миграция `007` совпадает с головой Alembic в текущем `main`. Это **не** доказывает, что код контейнера равен `main`.

### 1.2 Образ, digest, Git HEAD деплоя

| Поле | Значение | Источник |
|---|---|---|
| Контейнер `ai-team-app-1` healthy | заявлено в письме; **независимо не перепроверено** | нет SSH с этой среды |
| Image id `f0cc0180a4ed` | заявлено в письме; **независимо не перепроверено** | нет SSH / docker inspect |
| Digest | **UNKNOWN** | нет inspect |
| Дата сборки образа | **UNKNOWN** | `build_timestamp=unknown` |
| Revision label | **UNKNOWN** | в текущем production `/health` нет SHA; labels образа не прочитаны |
| Git HEAD каталога `/opt/mywave/ai-team` | **UNKNOWN** | нет SSH |
| Актуальный `origin/main` | `5c16cb7aaf21557bfaeb035e3813945410dc7517` | GitHub, merge PR #99, 2026-11-24 02:04 MSK |

Связать запущенный образ с Git SHA **нельзя**. Provenance = **UNKNOWN**.

Вероятная причина пустых полей (конфигурация репозитория, не серверный inspect):

- `.env.example` содержит `APP_VERSION=dev` и `APP_COMMIT_SHA=unknown`
- `docker-compose.yml` подставляет те же default
- `/health` читает только env, а не Git и не docker label

### 1.3 Engine: конфигурация vs фактический вызов

Документы и checkpoint **расходятся**. Без `/api/system/health` с owner-ключом и без `printenv` контейнера фактический production engine не доказан.

| Источник | Что утверждает | Тип доказательства |
|---|---|---|
| `docs/audits/CHECKPOINT_2026-11-23.md` | `ORCHESTRATION_ENGINE=rule_based`, lite image | исторический checkpoint |
| `docs/OWNER-SETUP-AND-SERVER.md` §6 | office-full, `ORCHESTRATION_ENGINE=auto`, CrewAI health enabled | playbook, не свежий inspect |
| `docs/decisions/ADR-005-crewai-no-fallback.md` | на RU был GO: `ALLOW_FALLBACK=false` | решение 2026-07-24 |
| `docker-compose.yml` default | `rule_based` | репозиторий |
| `docker-compose.server-full.yml` default | `auto` | репозиторий |
| Код `app/config/__init__.py` default | `auto`, если env пуст | репозиторий |
| Код `is_crewai_enabled()` | `auto` включает CrewAI только при LLM credentials; иначе fallback, если он разрешён | репозиторий |
| Публичный `/health` | engine **не публикует** | live HTTP |
| Трассировка реального LLM-вызова на production | **нет** | не выполнялась |

**Нельзя** считать `auto`/`crewai` доказательством LLM-вызова.

Изолированный контур AGM-01 специально шёл на `rule_based`, без `OPENAI_API_KEY`. Это проверка управляемого цикла, не доказательство production CrewAI.

### 1.4 Owner entry / session / system health

Канон входа владельца:

1. `GET /login` или форма на `/` и `/office`
2. `POST /login` → HttpOnly cookie owner session
3. Дальше `/office`, `/owner`, `/api/*`

Без сессии и без `X-API-Key`:

- `/owner` → 401
- `/api/system/health` → 401

Авторизацию для обхода не отключали.

`/office` без сессии возвращает 200 с формой входа. Это не открытый Owner UI.

### 1.5 Изолированная приёмка

Контур:

- SQLite `/tmp/agm01-contour/`
- artifacts в том же каталоге
- Telegram polling/notify выключены
- GitHub token / Cursor / OpenAI не заданы
- pytest fixtures работают на тестовой БД

Синтетическая задача:

```text
#TASK Составить план организации учебного соревнования, без внешних отправок и изменения реальных систем
```

Наблюдаемый результат:

| Шаг | Факт |
|---|---|
| Intake | task создана, статус `NEW` |
| Triage | `EVENTS` / `judging_rules` / `PLAN` / `HIGH` |
| Pipeline | 5 handoff: PS, EVENT, DATA, LEGAL, ARCH |
| Roundtable | 3 риска, `owner_approval_needed=true` |
| Court | verdict + report, «Требуется решение владельца: Да» |
| Gate | `WAIT_OWNER` |
| До Approve | `execution.can_start=false`, `POST /execution/start` → 409 |
| Повторный `pipeline/run` на `WAIT_OWNER` | после правки в этой ветке — early return, без второго круга |
| Автоматический API Approve в pytest | `DONE`, документ «Решение владельца», audit `OWNER_APPROVED` |
| Повторный Approve | 409 |
| Rework | Approval `REJECTED`, execution не стартует, `pr_url` пуст |
| Mission-level Reject | маршрута нет, `404`; отказ вердикта = Rework |
| Clarify | `NEED_INFO`, execution недоступен |
| Fallback on | `auto` + пустой CrewAI → rule-based, снова `WAIT_OWNER` |
| Fallback off | `CrewAI triage required`, без тихого продолжения |

Источники в этой миссии: handoff-документы pipeline + verdict/report суда. Отдельный внешний Knowledge retrieval в rule-based контуре не вызывался.

Человеческий Approve: агент **не нажимал**. На изолированном dashboard `127.0.0.1:18080` миссия `#1` оставлена в `WAIT_OWNER`.

### 1.6 Тесты

Полный `pytest tests/` на этой среде (Python 3.12, SQLite, без production DB):

```text
390 passed, 4 skipped
```

Контур AGM-01:

```text
65 passed
```

Плюс `bash scripts/agm01_check_scripts.sh`: `bash -n` и разбор Python-фрагментов.

Команда: `bash scripts/agm01_isolated_contour.sh`

---

## 2. Почему это важно

Без SHA нельзя сказать, совпадает ли healthy-контейнер с `main`.  
Без system health нельзя сказать, работает ли CrewAI или rule-based.  
Без человеческого Approve нельзя закрыть критерий письма: «отдельное человеческое согласование».

При этом каркас управления в коде живой: суд доводит PLAN-миссию до `WAIT_OWNER`, исполнение до решения закрыто, auth на месте.

---

## 3. Какое решение предлагается

1. Зафиксировать production provenance как **UNKNOWN** до read-only inspect на сервере.
2. Не обновлять и не пересобирать production без отдельного решения Owner.
3. Для следующего согласованного релиза внедрить release metadata:
   - Git SHA / version / build timestamp в env **и** docker labels
   - не оставлять в production `.env` значения `dev` / `unknown`
4. На сервере выполнить read-only скрипт `scripts/agm01_readonly_runtime_audit.sh` и приложить вывод без секретов.
5. Owner вручную делает Approve в изолированном контуре.
6. Сохранить границу: FVLS Executive Control Center ≠ AGM ≠ Knowledge. Новый Control Center не создавать.

В этой review-ветке уже подготовлено, без выкладки на сервер:

- идемпотентный early-return для повторного запуска на `WAIT_OWNER`
- AGM-01 тесты и скрипты
- docker build args/labels для следующего релиза

---

## 4. Какие файлы / модули / папки затрагиваются

- `docs/audits/AGM-01_REPORT.md`
- `docs/audits/AGM-01_SCENARIO.md`
- `tests/test_agm01_acceptance.py`
- `scripts/agm01_isolated_contour.sh`
- `scripts/agm01_readonly_runtime_audit.sh`
- `scripts/agm01_owner_manual_approve.sh`
- `scripts/agm01_check_scripts.sh`
- `tests/test_agm01_scripts.py`
- `app/orchestrator/sync_run.py`
- `Dockerfile`, `docker-compose.yml`, `docker-compose.server-full.yml`, `.env.example`

Production-сервер не изменялся.

---

## 5. Что переносим как есть

- Governance-цикл `sync_run`: triage → pipeline → roundtable → court → `WAIT_OWNER`
- Owner session / `X-API-Key`
- Разделение `/health` (public) и `/api/system/health` (protected)
- Knowledge intake как отдельный draft → approve контур внутри AGM, не как FVLS registry

---

## 6. Что рефакторим

Уже в review-ветке:

- повторный orchestration на `WAIT_OWNER` больше не должен перезапускать команду
- подготовка release identity для следующего согласованного релиза

Не делалось:

- смена production engine
- включение/выключение fallback на сервере
- merge в `main`

---

## 7. Что откладываем

- Production rebuild / deploy
- Живой Telegram E2E на боевом боте
- Доказательство реального LLM-вызова CrewAI на RU
- Подключение FVLS Executive Control Center
- Смешение БД AGM и Knowledge

---

## 8. Риски

| Риск | Статус |
|---|---|
| Образ нельзя связать с Git SHA | подтверждён, UNKNOWN |
| Путаница `auto` и реального LLM | сохраняется, пока нет health/trace |
| Документы спорят: lite/rule_based vs office-full/auto | не снято без server inspect |
| Два оркестратора | в этом аудите не включали Molt owner path |
| Расхождение каналов | проверяли API + login; боевой Telegram не трогали |
| Повторный `pipeline/run` до этой ветки перезапускал суд | найдено; закрыто в review-ветке |
| Человеческий Approve не сделан | блокер полной приёмки AGM-01 |

---

## 9. Критерий готовности

| Критерий письма | Статус |
|---|---|
| Таблица настроенного и фактического engine | настроено в репо описано; production configured/actual = **UNKNOWN** |
| Provenance релиза либо обоснованный UNKNOWN | **UNKNOWN**, обоснование выше |
| Автоматические тесты | **PASS** |
| Отдельное человеческое согласование | **ожидает Owner** |
| Артефакт тестовой миссии | verdict/report получены в изолированном контуре |
| Доказательство отсутствия внешних эффектов | Telegram/GitHub/Cursor/deploy в контуре выключены; execution до Approve = 409 |

Полная приёмка AGM-01 закрывается только после:

1. read-only server inspect
2. ручного Approve владельца
3. отдельного решения Owner по следующему релизу metadata

---

## 10. Таблица engine

| Контур | Configured | CrewAI package | Credentials | Фактически применён | Fallback | Доказательство |
|---|---|---|---|---|---|---|
| Production `agm.mywavewake.ru` | **UNKNOWN** | **UNKNOWN** | **UNKNOWN** | **UNKNOWN** | **UNKNOWN** | нет inspect / нет authorized health |
| Repo default lite compose | `rule_based` | нет в lite image | не требуется | rule-based | не нужен | compose + Dockerfile |
| Repo office-full compose | `auto` | да, если target `full` | нужны для реального LLM | зависит от ключей и fallback | `ALLOW_FALLBACK` | код `crewai_bridge` |
| AGM-01 isolated | `rule_based` | не использовался | нет | rule-based | n/a | pytest + mission audit `triage_source=rules` |
| AGM-01 fallback test | `auto` | mocked empty | fake key only in test | rule-based fallback | allowed | `tests/test_agm01_acceptance.py` |
| AGM-01 strict test | `auto` + fallback false | mocked empty | fake key only in test | hard fail | запрещён | тот же файл |

---

## 11. Архитектурная граница

| Система | Владеет | Не владеет |
|---|---|---|
| **FVLS Executive Control Center** | реестр проектов, статусы, решения владельца на уровне портфеля | миссиями агентов, handoff, судом AGM |
| **AGM / этот репозиторий** | миссии агентов, гейты исполнения, артефакты, audit миссии | мастер-реестром FVLS, канонической Knowledge DB |
| **MyWave Knowledge** | проверенные факты и источники | approve исполнения и project registry |

Правила:

- не создавать второй Control Center внутри AGM
- `/owner` в AGM — owner surface governance-слоя, не замена FVLS ECC
- не смешивать SQLite/Postgres AGM с Knowledge store
- Knowledge в AGM сейчас = intake drafts → owner approve → memory; это не FVLS registry

Слои этого репо по канону: Agents = governance. Molt = runtime. Personal_Helper / FVLS product surfaces не дублировать здесь.

---

## 12. Точные инструкции владельцу

### A. Read-only на production-сервере

Не пересобирать. Не править `.env`. Не печатать секреты.

```bash
ssh <RU_USER>@<RU_HOST>
cd /opt/mywave/ai-team
bash scripts/agm01_readonly_runtime_audit.sh
```

Read-only скрипт передаёт Python в контейнер через quoted heredoc и `docker exec -i`, без `python -c` и без экранирования кавычек.

Если скрипта ещё нет на сервере, достаточно:

```bash
cd /opt/mywave/ai-team
git rev-parse HEAD
docker ps --filter name=ai-team-app-1
docker inspect ai-team-app-1 --format '{{.Image}} {{.Created}} {{index .Config.Labels "org.opencontainers.image.revision"}}'
docker exec ai-team-app-1 printenv ORCHESTRATION_ENGINE ORCHESTRATION_ALLOW_FALLBACK APP_VERSION APP_COMMIT_SHA APP_BUILD_TIMESTAMP APP_ENVIRONMENT
curl -s -H "X-API-Key: $OWNER_API_KEY" https://agm.mywavewake.ru/api/system/health
```

Ключ в чат не присылать. Нужны только `checks.orchestration.message` и `release.*`.

### B. Ручной Approve в тестовой среде

Запускать **только из чистой изолированной копии** этой ветки: без реального `.env` и без боевых токенов в окружении. Production `.env` в этот каталог не копировать.

Скрипт сам проверяет изоляцию и отказывается стартовать, если найден `.env` / токен / production-признак:

```bash
bash scripts/agm01_owner_manual_approve.sh --guard-only
bash scripts/agm01_owner_manual_approve.sh
```

Синтаксис shell и Python-фрагмента read-only скрипта:

```bash
bash scripts/agm01_check_scripts.sh
```

1. Открыть http://127.0.0.1:18080/login
2. Пароль тестового контура: локальный `agm01-local-only`
3. Открыть Office / миссию
4. Создать задачу:  
   `Составить план организации учебного соревнования, без внешних отправок и изменения реальных систем`
5. Дождаться `WAIT_OWNER`
6. Прочитать verdict и report
7. Убедиться, что исполнение недоступно
8. **Самому нажать Approve**
9. Проверить статус, документ «Решение владельца», отсутствие внешних отправок

Отдельно повторить на новой миссии **Rework** и **Clarify**. Кнопки Reject у миссии нет: отказ вердикта = Rework.

Production Telegram для этого шага не использовать.

### C. Что считать GO / NO-GO

**NO-GO на объявление production engine/SHA**, пока inspect не снимет UNKNOWN.  
**NO-GO на закрытие AGM-01**, пока Owner сам не нажмёт Approve в тестовой среде.  
**GO на review этой ветки** — без merge в `main` и без production deploy.

---

## 13. Команды Owner

- `AGM-01 inspect` — выполнить read-only audit на RU и вернуть таблицу без секретов
- `AGM-01 approve` — ручной Approve в изолированном контуре
- `AGM-01 hold` — не релизить metadata и не трогать production
- `AGM-01 release-meta` — отдельное решение на следующий согласованный релиз identity
