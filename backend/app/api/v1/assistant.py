"""Online AI assistant endpoint (Bottle) proxying Google Gemini securely."""
from __future__ import annotations

import logging
import re
import threading
import time
from collections import OrderedDict, deque
from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.core.config import get_settings

logger = logging.getLogger(__name__)
router = APIRouter()

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
CACHE_MAX_ENTRIES = 128
CACHE_TTL_SECONDS = 30 * 60

_state_lock = threading.Lock()
_preferred_model: str | None = None
_response_cache: OrderedDict[tuple[str, str, str], tuple[float, str, str]] = OrderedDict()
_rate_buckets: dict[str, deque[float]] = {}


class AssistantHistoryMessage(BaseModel):
    role: Literal["user", "assistant", "model"]
    content: str = Field(default="", max_length=2000)


class AssistantChatRequest(BaseModel):
    item: str = Field(default="waste item", max_length=200)
    category: str = Field(default="general", max_length=100)
    rule_summary: str = Field(default="", max_length=2000)
    history: list[AssistantHistoryMessage] = Field(default_factory=list)
    query: str = Field(..., min_length=1, max_length=1500)
    language: str | None = Field(default="en", max_length=10)


class AssistantChatResponse(BaseModel):
    reply: str
    model: str | None = None


def _normalize_query(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _check_rate_limit(client_ip: str, limit_per_minute: int) -> None:
    now = time.monotonic()
    cutoff = now - 60.0
    with _state_lock:
        bucket = _rate_buckets.setdefault(client_ip, deque())
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= limit_per_minute:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please wait a moment and try again.",
            )
        bucket.append(now)


def _get_cached_reply(cache_key: tuple[str, str, str]) -> tuple[str, str] | None:
    now = time.monotonic()
    with _state_lock:
        entry = _response_cache.get(cache_key)
        if entry is None:
            return None
        expires_at, reply, model_name = entry
        if expires_at < now:
            del _response_cache[cache_key]
            return None
        _response_cache.move_to_end(cache_key)
        return reply, model_name


def _set_cached_reply(cache_key: tuple[str, str, str], reply: str, model_name: str) -> None:
    with _state_lock:
        _response_cache[cache_key] = (time.monotonic() + CACHE_TTL_SECONDS, reply, model_name)
        _response_cache.move_to_end(cache_key)
        while len(_response_cache) > CACHE_MAX_ENTRIES:
            _response_cache.popitem(last=False)


def _ordered_models(configured_models: list[str]) -> list[str]:
    with _state_lock:
        preferred = _preferred_model
    if preferred and preferred in configured_models:
        return [preferred] + [m for m in configured_models if m != preferred]
    return list(configured_models)


def _set_preferred_model(model_id: str) -> None:
    global _preferred_model
    with _state_lock:
        _preferred_model = model_id


def _build_system_instruction(req: AssistantChatRequest) -> str:
    rule_context = req.rule_summary.strip() or f"Item category: {req.category}"
    return (
        'You are "Bottle", a friendly, knowledgeable, concise waste segregation and '
        "recycling assistant for India.\n"
        "- Answer the user's exact question naturally in 1-3 short paragraphs or bullet points.\n"
        "- Ground disposal advice in Indian Solid Waste Management Rules 2016 "
        "(Green = Wet/Organic, Blue = Dry Recyclables, Orange = E-Waste, "
        "Red = Hazardous/Sanitary, Black = Inert Non-Recyclable).\n"
        "- MANDATORY SAFETY RULE: For hazardous waste (batteries, chemicals, broken tube "
        "lights/mercury, medical/sanitary waste), clearly advise NEVER to burn, crush, "
        "or dump into open drains.\n"
        f"- Active Item: {req.item} ({req.category})\n"
        f"- Disposal Context: {rule_context}"
    )


def _build_gemini_contents(
    history: list[AssistantHistoryMessage], query: str
) -> list[dict]:
    clean_query = query.strip()
    prior = [m for m in history if m.content.strip()]
    while prior and prior[-1].role == "user" and prior[-1].content.strip() == clean_query:
        prior.pop()
    prior = prior[-6:]
    while prior and prior[0].role != "user":
        prior.pop(0)

    contents: list[dict] = []
    for msg in prior:
        role = "user" if msg.role == "user" else "model"
        text = msg.content.strip()
        if contents and contents[-1]["role"] == role:
            contents[-1]["parts"].append({"text": text})
        else:
            contents.append({"role": role, "parts": [{"text": text}]})

    if contents and contents[-1]["role"] == "user":
        contents[-1]["parts"].append({"text": clean_query})
    else:
        contents.append({"role": "user", "parts": [{"text": clean_query}]})
    return contents


@router.post("/chat", response_model=AssistantChatResponse)
async def assistant_chat(
    payload: AssistantChatRequest,
    request: Request,
) -> AssistantChatResponse:
    settings = get_settings()
    client_ip = request.client.host if request.client else "unknown"
    _check_rate_limit(client_ip, settings.assistant_rate_limit_per_minute)

    api_key = settings.gemini_api_key.get_secret_value().strip()
    if not api_key:
        logger.warning("Assistant chat requested but GEMINI_API_KEY is not configured")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Online assistant is not configured on the server.",
        )

    is_single_turn = len([m for m in payload.history if m.content.strip()]) == 0
    cache_key = (
        (payload.language or "en").strip().lower(),
        payload.category.strip().lower(),
        _normalize_query(payload.query),
    )
    if is_single_turn:
        cached = _get_cached_reply(cache_key)
        if cached is not None:
            reply_text, model_name = cached
            logger.info("assistant_cache_hit", extra={"model": model_name})
            return AssistantChatResponse(reply=reply_text, model=model_name)

    models = _ordered_models(settings.gemini_model_list)
    if not models:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No AI models configured on the server.",
        )

    request_body = {
        "system_instruction": {"parts": [{"text": _build_system_instruction(payload)}]},
        "contents": _build_gemini_contents(payload.history, payload.query),
        "generationConfig": {
            "temperature": 0.7,
            "topK": 40,
            "topP": 0.95,
            "maxOutputTokens": 400,
        },
    }
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key,
    }

    last_error = "No model responded"
    async with httpx.AsyncClient(timeout=settings.gemini_timeout_seconds) as client:
        for model_id in models:
            url = f"{GEMINI_BASE_URL}/{model_id}:generateContent"
            try:
                resp = await client.post(url, json=request_body, headers=headers)
            except httpx.HTTPError as exc:
                last_error = f"{model_id} network error"
                logger.warning("assistant_upstream_error model=%s error=%s", model_id, type(exc).__name__)
                continue

            if resp.status_code != 200:
                last_error = f"{model_id} HTTP {resp.status_code}"
                logger.warning("assistant_upstream_http model=%s status=%d", model_id, resp.status_code)
                if resp.status_code in (404, 429, 503):
                    continue
                break

            data = resp.json()
            candidates = data.get("candidates") or []
            parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
            reply_text = (parts[0].get("text") or "").strip() if parts else ""
            if reply_text:
                _set_preferred_model(model_id)
                if is_single_turn:
                    _set_cached_reply(cache_key, reply_text, model_id)
                logger.info("assistant_reply_ok model=%s", model_id)
                return AssistantChatResponse(reply=reply_text, model=model_id)

            last_error = f"{model_id} empty response"

    logger.error("assistant_all_models_failed reason=%s", last_error)
    raise HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail="Online assistant is temporarily unavailable.",
    )
