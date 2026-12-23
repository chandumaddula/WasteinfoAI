"""Tests for /api/v1/assistant/chat proxy endpoint."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.api.v1 import assistant as assistant_mod
from app.main import app


@pytest.fixture(autouse=True)
def reset_assistant_state():
    assistant_mod._preferred_model = None
    assistant_mod._response_cache.clear()
    assistant_mod._rate_buckets.clear()
    yield
    assistant_mod._preferred_model = None
    assistant_mod._response_cache.clear()
    assistant_mod._rate_buckets.clear()


def _mock_gemini_response(status_code: int, text: str = "Put it in the Blue Bin.") -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    if status_code == 200:
        resp.json.return_value = {
            "candidates": [{"content": {"parts": [{"text": text}]}}]
        }
    else:
        resp.json.return_value = {"error": {"code": status_code}}
    return resp


def test_build_gemini_contents_deduplicates_and_alternates():
    history = [
        assistant_mod.AssistantHistoryMessage(role="assistant", content="Hi! I'm Bottle."),
        assistant_mod.AssistantHistoryMessage(role="user", content="What is plastic?"),
        assistant_mod.AssistantHistoryMessage(role="assistant", content="A synthetic polymer."),
        assistant_mod.AssistantHistoryMessage(role="user", content="Which bin?"),
    ]
    contents = assistant_mod._build_gemini_contents(history, "Which bin?")
    assert [c["role"] for c in contents] == ["user", "model", "user"]
    assert contents[0]["parts"][0]["text"] == "What is plastic?"
    assert contents[-1]["parts"][0]["text"] == "Which bin?"


def test_assistant_returns_503_when_key_missing(monkeypatch):
    monkeypatch.setattr(assistant_mod, "get_settings", lambda: MagicMock(
        gemini_api_key=MagicMock(get_secret_value=lambda: ""),
        assistant_rate_limit_per_minute=20,
    ))
    client = TestClient(app)
    res = client.post(
        "/api/v1/assistant/chat",
        json={"item": "PET Bottle", "category": "plastic", "query": "Which bin?"},
    )
    assert res.status_code == 503


def test_assistant_caches_winning_model_and_single_turn_reply(monkeypatch):
    mock_settings = MagicMock(
        gemini_api_key=MagicMock(get_secret_value=lambda: "fake-test-key"),
        gemini_model_list=["gemini-2.5-flash", "gemini-2.0-flash"],
        gemini_timeout_seconds=5.0,
        assistant_rate_limit_per_minute=20,
    )
    monkeypatch.setattr(assistant_mod, "get_settings", lambda: mock_settings)

    post_mock = AsyncMock(side_effect=[
        _mock_gemini_response(404),
        _mock_gemini_response(200, "Rinse and place it in the Blue Bin."),
        _mock_gemini_response(200, "Second reply from preferred model."),
    ])

    mock_http_client = MagicMock()
    mock_http_client.__aenter__ = AsyncMock(return_value=mock_http_client)
    mock_http_client.__aexit__ = AsyncMock(return_value=False)
    mock_http_client.post = post_mock

    with patch.object(assistant_mod.httpx, "AsyncClient", return_value=mock_http_client):
        client = TestClient(app)
        # 1st call: 2.5 returns 404 -> falls back to 2.0 -> caches both model & reply
        r1 = client.post(
            "/api/v1/assistant/chat",
            json={"item": "PET Bottle", "category": "plastic", "query": "Which bin for plastic?"},
        )
        assert r1.status_code == 200
        assert r1.json()["reply"] == "Rinse and place it in the Blue Bin."
        assert r1.json()["model"] == "gemini-2.0-flash"
        assert post_mock.call_count == 2
        assert assistant_mod._preferred_model == "gemini-2.0-flash"

        # 2nd identical single-turn call: served from LRU cache (0 extra upstream calls)
        r2 = client.post(
            "/api/v1/assistant/chat",
            json={"item": "PET Bottle", "category": "plastic", "query": "  which bin for plastic? "},
        )
        assert r2.status_code == 200
        assert r2.json()["reply"] == "Rinse and place it in the Blue Bin."
        assert post_mock.call_count == 2

        # 3rd call with different query: hits winning model (gemini-2.0-flash) FIRST
        r3 = client.post(
            "/api/v1/assistant/chat",
            json={"item": "Battery", "category": "hazardous", "query": "How to dispose battery?"},
        )
        assert r3.status_code == 200
        assert r3.json()["reply"] == "Second reply from preferred model."
        assert post_mock.call_count == 3
        called_url = post_mock.call_args_list[2].args[0]
        assert "gemini-2.0-flash" in called_url


def test_assistant_rate_limit_enforced(monkeypatch):
    mock_settings = MagicMock(
        gemini_api_key=MagicMock(get_secret_value=lambda: ""),
        assistant_rate_limit_per_minute=2,
    )
    monkeypatch.setattr(assistant_mod, "get_settings", lambda: mock_settings)
    client = TestClient(app)

    assert client.post("/api/v1/assistant/chat", json={"query": "q1"}).status_code == 503
    assert client.post("/api/v1/assistant/chat", json={"query": "q2"}).status_code == 503
    assert client.post("/api/v1/assistant/chat", json={"query": "q3"}).status_code == 429
