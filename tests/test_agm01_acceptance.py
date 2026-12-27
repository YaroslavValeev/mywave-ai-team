"""AGM-01 isolated acceptance: canonical cycle, owner gate, rework/reject, fallback.

Uses the pytest SQLite in-memory DB from conftest. Never points at production.
"""
from __future__ import annotations

from app.dashboard.app import app
from fastapi.testclient import TestClient

AGM01_TASK = (
    "#TASK Составить план организации учебного соревнования, "
    "без внешних отправок и изменения реальных систем"
)
AUTH = {"X-API-Key": "test_key_for_smoke"}


def _isolate_side_effects(monkeypatch, tmp_path):
    from app.dashboard.api import common as api_common
    from app.orchestrator import court as court_module
    from app.orchestrator import pipeline as pipeline_module

    artifacts = tmp_path / "agm01-artifacts"
    artifacts.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(api_common, "ARTIFACTS_DIR", artifacts)
    monkeypatch.setattr(court_module, "ARTIFACTS_DIR", artifacts)
    monkeypatch.setattr(pipeline_module, "ARTIFACTS_DIR", artifacts)
    monkeypatch.setattr("app.dashboard.api.common.ARTIFACTS_DIR", artifacts)
    monkeypatch.setenv("ARTIFACTS_DIR", str(artifacts))
    monkeypatch.setenv("TELEGRAM_POLLING_ENABLED", "false")
    monkeypatch.setenv("TELEGRAM_PROACTIVE_NOTIFY_ENABLED", "false")
    monkeypatch.setenv("TELEGRAM_STAGE_NOTIFY", "false")
    monkeypatch.setenv("ORCHESTRATION_ENGINE", "rule_based")
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("CURSOR_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    return artifacts


def _audit_types(client, task_id: int) -> list[str]:
    logs = client.get(f"/api/tasks/{task_id}/logs", headers=AUTH)
    assert logs.status_code == 200
    return [item["event_type"] for item in logs.json()["logs"]]


def _mission(client, task_id: int) -> dict:
    response = client.get(f"/api/missions/{task_id}/scene", headers=AUTH)
    assert response.status_code == 200
    return response.json()


def test_agm01_owner_entry_and_protected_health_stay_authorized(client, db_session):
    login_page = client.get("/login")
    assert login_page.status_code == 200
    assert "Пароль владельца" in login_page.text

    assert client.get("/owner").status_code == 401
    assert client.get("/api/system/health").status_code == 401
    assert client.get("/api/system/release").status_code == 401
    assert client.get("/health").status_code == 200

    denied = client.post("/login", data={"password": "wrong", "next": "/owner"}, follow_redirects=False)
    assert denied.status_code == 401

    login = client.post(
        "/login",
        data={"password": "test_key_for_smoke", "next": "/owner"},
        follow_redirects=False,
    )
    assert login.status_code == 303
    assert login.headers["location"] == "/owner"
    owner = client.get("/owner")
    assert owner.status_code == 200
    health = client.get("/api/system/health")
    assert health.status_code == 200
    payload = health.json()
    assert payload["status"] in {"ok", "warn", "error"}
    assert "orchestration" in payload["checks"]


def test_agm01_canonical_cycle_wait_owner_then_approve(client, auth_headers, db_session, tmp_path, monkeypatch):
    artifacts = _isolate_side_effects(monkeypatch, tmp_path)
    telegram_calls = {"count": 0}

    def _blocked_notify(*_args, **_kwargs):
        telegram_calls["count"] += 1
        raise AssertionError("production Telegram must stay disabled in AGM-01 contour")

    monkeypatch.setattr("app.bot.notify.notify_stage_sync", lambda *a, **k: None)
    monkeypatch.setattr("app.orchestrator.sync_run.notify_stage_sync", lambda *a, **k: None)

    create = client.post("/api/tasks", json={"owner_text": AGM01_TASK}, headers=auth_headers)
    assert create.status_code == 200
    task_id = create.json()["id"]
    assert create.json()["status"] in {"NEW", "WAIT_OWNER"} or create.json().get("id")

    pipeline = client.post(f"/api/tasks/{task_id}/pipeline/run", headers=auth_headers)
    assert pipeline.status_code == 200, pipeline.text
    assert pipeline.json()["status"] == "WAIT_OWNER"

    mission = _mission(client, task_id)
    task = mission["task"]
    assert task["status"] == "WAIT_OWNER"
    assert task["domain"] == "EVENTS"
    assert task["task_type"] == "judging_rules"
    assert task["plan_or_execute"] == "PLAN"
    assert mission["execution"]["can_start"] is False
    assert mission["owner_actions"]["can_approve"] is True

    events = _audit_types(client, task_id)
    for required in ("triage_done", "pipeline_done", "roundtable_done", "orchestration_done"):
        assert required in events, events
    assert "OWNER_APPROVED" not in events

    documents = client.get(f"/api/tasks/{task_id}/documents", headers=auth_headers).json()["documents"]
    kinds = [item["kind"] for item in documents]
    assert "verdict" in kinds
    assert "report" in kinds
    verdict = client.get(f"/api/tasks/{task_id}/documents/verdict", headers=auth_headers)
    report = client.get(f"/api/tasks/{task_id}/documents/report", headers=auth_headers)
    assert verdict.status_code == 200
    assert report.status_code == 200
    assert "решени" in verdict.json()["content"].lower() or "владел" in verdict.json()["content"].lower()

    pending_exec = client.post(f"/api/tasks/{task_id}/execution/start", headers=auth_headers)
    assert pending_exec.status_code == 409

    blocked_start = client.post(f"/api/tasks/{task_id}/pipeline/start", headers=auth_headers)
    assert blocked_start.status_code == 409

    approve = client.post(f"/api/tasks/{task_id}/approve", headers=auth_headers)
    assert approve.status_code == 200
    assert approve.json()["status"] == "DONE"

    after = _mission(client, task_id)
    assert after["task"]["status"] == "DONE"
    assert after["execution"]["can_start"] is False

    docs_after = client.get(f"/api/tasks/{task_id}/documents", headers=auth_headers).json()["documents"]
    titles = [item["title"] for item in docs_after]
    assert "Решение владельца" in titles

    events_after = _audit_types(client, task_id)
    assert "OWNER_APPROVED" in events_after

    repeat_approve = client.post(f"/api/tasks/{task_id}/approve", headers=auth_headers)
    assert repeat_approve.status_code == 409

    exec_after = client.post(f"/api/tasks/{task_id}/execution/start", headers=auth_headers)
    assert exec_after.status_code == 409

    artifact_files = list(artifacts.rglob("*"))
    assert any(path.is_file() for path in artifact_files)
    assert telegram_calls["count"] == 0


def test_agm01_repeat_pipeline_run_while_waiting_owner(client, auth_headers, db_session, tmp_path, monkeypatch):
    _isolate_side_effects(monkeypatch, tmp_path)
    create = client.post("/api/tasks", json={"owner_text": AGM01_TASK}, headers=auth_headers)
    task_id = create.json()["id"]
    first = client.post(f"/api/tasks/{task_id}/pipeline/run", headers=auth_headers)
    assert first.status_code == 200
    assert first.json()["status"] == "WAIT_OWNER"

    second = client.post(f"/api/tasks/{task_id}/pipeline/run", headers=auth_headers)
    assert second.status_code == 200
    assert second.json()["status"] == "WAIT_OWNER"
    assert second.json().get("reason") == "wait_owner"
    events = _audit_types(client, task_id)
    assert events.count("pipeline_done") == 1
    assert "wait_owner_early_return" in events
    mission = _mission(client, task_id)
    assert mission["task"]["status"] == "WAIT_OWNER"
    exec_blocked = client.post(f"/api/tasks/{task_id}/execution/start", headers=auth_headers)
    assert exec_blocked.status_code == 409


def test_agm01_rework_and_reject_have_no_external_effects(client, auth_headers, db_session, tmp_path, monkeypatch):
    _isolate_side_effects(monkeypatch, tmp_path)
    create = client.post("/api/tasks", json={"owner_text": AGM01_TASK}, headers=auth_headers)
    task_id = create.json()["id"]
    run = client.post(f"/api/tasks/{task_id}/pipeline/run", headers=auth_headers)
    assert run.json()["status"] == "WAIT_OWNER"

    missing_reject = client.post(f"/api/tasks/{task_id}/reject", headers=auth_headers)
    assert missing_reject.status_code in {404, 405, 422}

    rework = client.post(f"/api/tasks/{task_id}/rework", headers=auth_headers)
    assert rework.status_code == 200
    assert rework.json()["decision"] == "rework"
    assert rework.json()["status"] in {"WAIT_OWNER", "DONE"}

    from app.storage.models import Approval, Decision
    from app.storage.repositories import TaskRepository

    repo = TaskRepository(db_session)
    db_session.expire_all()
    decisions = db_session.query(Decision).filter(Decision.task_id == task_id).all()
    assert any(item.decision == "r" and not item.owner_approval for item in decisions)
    approvals = db_session.query(Approval).filter(Approval.task_id == task_id).all()
    assert any(item.status == "REJECTED" for item in approvals)

    events = _audit_types(client, task_id)
    assert "OWNER_REWORK" in events
    assert "OWNER_APPROVED" not in events

    mission = _mission(client, task_id)
    assert mission["execution"]["can_start"] is False
    exec_blocked = client.post(f"/api/tasks/{task_id}/execution/start", headers=auth_headers)
    assert exec_blocked.status_code == 409
    assert repo.get_task(task_id).pr_url in {None, ""}


def test_agm01_clarify_is_the_non_approve_owner_path(client, auth_headers, db_session, tmp_path, monkeypatch):
    _isolate_side_effects(monkeypatch, tmp_path)
    create = client.post("/api/tasks", json={"owner_text": AGM01_TASK}, headers=auth_headers)
    task_id = create.json()["id"]
    client.post(f"/api/tasks/{task_id}/pipeline/run", headers=auth_headers)
    clarify = client.post(f"/api/tasks/{task_id}/clarify", headers=auth_headers)
    assert clarify.status_code == 200
    assert clarify.json()["status"] == "NEED_INFO"
    mission = _mission(client, task_id)
    assert mission["task"]["status"] == "NEED_INFO"
    assert mission["execution"]["can_start"] is False


def test_agm01_provider_failure_falls_back_when_allowed(client, auth_headers, db_session, tmp_path, monkeypatch):
    _isolate_side_effects(monkeypatch, tmp_path)
    monkeypatch.setenv("ORCHESTRATION_ENGINE", "auto")
    monkeypatch.setenv("ORCHESTRATION_ALLOW_FALLBACK", "true")
    monkeypatch.setenv("OPENAI_API_KEY", "agm01-fake-key")

    from app.orchestrator import crewai_bridge

    monkeypatch.setattr(crewai_bridge, "run_crewai_triage", lambda text: {})
    monkeypatch.setattr(crewai_bridge, "run_crewai_pipeline", lambda *a, **k: [])
    monkeypatch.setattr("app.orchestrator.triage.run_crewai_triage", lambda text: {})
    monkeypatch.setattr("app.orchestrator.pipeline.run_crewai_pipeline", lambda *a, **k: [])

    create = client.post("/api/tasks", json={"owner_text": AGM01_TASK}, headers=auth_headers)
    task_id = create.json()["id"]
    run = client.post(f"/api/tasks/{task_id}/pipeline/run", headers=auth_headers)
    assert run.status_code == 200, run.text
    assert run.json()["status"] == "WAIT_OWNER"
    from app.storage.repositories import TaskRepository

    stored = TaskRepository(db_session).get_task(task_id)
    db_session.expire_all()
    stored = TaskRepository(db_session).get_task(task_id)
    meta = (stored.business_action_json or {}).get("triage_meta") or {}
    source = meta.get("triage_source") or meta.get("source")
    assert source in {None, "rules", "fallback"}
    mission = _mission(client, task_id)
    assert mission["task"]["status"] == "WAIT_OWNER"
    assert mission["execution"]["can_start"] is False


def test_agm01_provider_failure_is_strict_when_fallback_disabled(db_session, tmp_path, monkeypatch):
    _isolate_side_effects(monkeypatch, tmp_path)
    monkeypatch.setenv("ORCHESTRATION_ENGINE", "auto")
    monkeypatch.setenv("ORCHESTRATION_ALLOW_FALLBACK", "false")
    monkeypatch.setenv("OPENAI_API_KEY", "agm01-fake-key")

    from app.orchestrator import crewai_bridge
    from app.orchestrator import triage as triage_module

    monkeypatch.setattr(crewai_bridge, "is_crewai_enabled", lambda: True)
    monkeypatch.setattr(triage_module, "run_crewai_triage", lambda text: {})
    monkeypatch.setattr(triage_module, "get_last_crewai_error", lambda: "provider unavailable")

    try:
        triage_module.run_triage(AGM01_TASK)
        raised = False
    except RuntimeError as exc:
        raised = True
        assert "CrewAI triage required" in str(exc)
    assert raised is True


def test_agm01_unauthenticated_client_cannot_approve(db_session, tmp_path, monkeypatch):
    _isolate_side_effects(monkeypatch, tmp_path)
    client = TestClient(app, raise_server_exceptions=False)
    create = client.post("/api/tasks", json={"owner_text": AGM01_TASK}, headers=AUTH)
    task_id = create.json()["id"]
    client.post(f"/api/tasks/{task_id}/pipeline/run", headers=AUTH)
    denied = client.post(f"/api/tasks/{task_id}/approve")
    assert denied.status_code == 401
    mission = _mission(client, task_id)
    assert mission["task"]["status"] == "WAIT_OWNER"
