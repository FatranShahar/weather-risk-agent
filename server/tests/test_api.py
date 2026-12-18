"""POST /api/chat contract, with the mock client and a failing client."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.chat.client import UpstreamError
from app.chat.mock_client import MockClient
from app.main import create_app
from app.models import AgentAnswer, ChatMessage


@pytest.fixture
def api(db_path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    from test_weather_stat import synthetic_year

    from app.ingest import open_meteo
    monkeypatch.setattr(open_meteo, "fetch_daily", lambda hub, s, e: synthetic_year(s.year, snow_days=43))
    path = tmp_path / "api.db"
    path.write_bytes(db_path.read_bytes())
    return TestClient(create_app(MockClient(path), "mock", path))


def ask(api: TestClient, *contents: str) -> dict:
    roles = ["user", "assistant"]
    msgs = [{"role": roles[i % 2], "content": c} for i, c in enumerate(contents)]
    r = api.post("/api/chat", json={"messages": msgs})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["reply"] == body["structured"]["answer"]
    AgentAnswer.model_validate(body["structured"])
    return body["structured"]


def test_q1_rank(api: TestClient) -> None:
    s = ask(api, "Which hubs in the Midwest are most exposed to winter disruption?")
    assert s["question_type"] == "rank" and s["hubs_referenced"][0] == "MSP" and s["tools_used"] == ["rank_hubs"]
    assert "72.2" in s["answer"] and s["caveats"]


def test_q2_compare(api: TestClient) -> None:
    s = ask(api, "Compare Miami and Houston in terms of hurricane and flood exposure.")
    assert s["question_type"] == "compare" and s["hubs_referenced"] == ["MIA", "HOU"]
    assert "98.9" in s["answer"] and "91.6" in s["answer"]


def test_q3_stat_and_freeze_follow_up(api: TestClient) -> None:
    s = ask(api, "What percentage of days in Denver last year had snowfall?")
    assert s["question_type"] == "stat" and s["tools_used"] == ["get_weather_stat"] and s["hubs_referenced"] == ["DEN"]
    assert "43 of 365" in s["answer"] and "11.8%" in s["answer"] and "not station observations" in s["caveats"][0]
    f = ask(api, "What percentage of days in Denver last year had snowfall?", s["answer"], "And how many freezing days?")
    assert f["question_type"] == "stat" and f["hubs_referenced"] == ["DEN"] and "182 of 365" in f["answer"]


def test_q4_explain(api: TestClient) -> None:
    s = ask(api, "Why is the Dallas hub's weather disruption risk high?")
    assert s["question_type"] == "explain" and s["hubs_referenced"] == ["DAL"] and "driven by tornado" in s["answer"]


def test_follow_up_uses_last_user_message(api: TestClient) -> None:
    s = ask(api, "Which hubs in the Midwest are most exposed to winter disruption?", "MSP ...",
            "And what about Chicago specifically?")
    assert s["hubs_referenced"] == ["CHI"]


def test_out_of_scope(api: TestClient) -> None:
    s = ask(api, "Where should I build a new hub?")
    assert s["question_type"] == "out_of_scope" and s["tools_used"] == []


@pytest.mark.parametrize("body", [{}, {"messages": []}, {"messages": [{"role": "system", "content": "x"}]},
                                  {"messages": [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "x"}]}])
def test_bad_request_is_400_with_detail(api: TestClient, body: dict) -> None:
    r = api.post("/api/chat", json=body)
    assert r.status_code == 400 and isinstance(r.json()["detail"], str)


def test_upstream_error_is_502() -> None:
    class Failing:
        def answer(self, messages: list[ChatMessage]) -> AgentAnswer:
            raise UpstreamError("model returned an invalid answer after one retry")

    r = TestClient(create_app(Failing(), "mock")).post("/api/chat", json={"messages": [{"role": "user", "content": "q"}]})
    assert r.status_code == 502 and "retry" in r.json()["detail"]


def test_unhandled_error_is_500() -> None:
    class Broken:
        def answer(self, messages: list[ChatMessage]) -> AgentAnswer:
            raise RuntimeError("boom")

    api = TestClient(create_app(Broken(), "mock"), raise_server_exceptions=False)
    r = api.post("/api/chat", json={"messages": [{"role": "user", "content": "q"}]})
    assert r.status_code == 500 and r.json() == {"detail": "Internal server error."}


def test_health_reports_mode_and_data(api: TestClient) -> None:
    r = api.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"mode": "mock", "model": None, "nri_version": "December 2025", "hubs": 12}


def test_health_shows_model_in_real_mode(db_path: Path) -> None:
    from app import config

    class Never:
        def answer(self, messages):  # noqa: ANN001, ANN202
            raise AssertionError("not called")

    body = TestClient(create_app(Never(), "real", db_path)).get("/api/health").json()  # type: ignore[arg-type]
    assert body["mode"] == "real" and body["model"] == config.CLAUDE_MODEL


def test_admin_refresh_and_alerts_endpoints(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.ingest import nws
    monkeypatch.setattr(nws, "fetch_active", lambda: [])
    r = api.post("/api/admin/refresh")
    assert r.status_code == 200 and r.json()["status"] == "ok" and r.json()["hubs_scored"] == 12
    assert api.get("/api/alerts").json() == {"alerts": []}


def test_admin_refresh_nws_failure_is_502(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.ingest import nws

    def down() -> list:
        raise ConnectionError("down")

    monkeypatch.setattr(nws, "fetch_active", down)
    r = api.post("/api/admin/refresh")
    assert r.status_code == 502 and "NWS ingest failed" in r.json()["detail"]
