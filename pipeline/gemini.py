"""A small Gemini client over plain HTTPS (httpx). The key comes from the GEMINI_API_KEY variable."""
from __future__ import annotations

import json
import os

import httpx

from ask import AskError

DEFAULT_MODEL = "gemini-flash-latest"  # an alias that follows the current Flash model; override with GEMINI_MODEL
URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def configured() -> bool:
    return bool(os.environ.get("GEMINI_API_KEY"))


def call(prompt: str, schema: dict | None = None, *, timeout: float = 25.0, client: httpx.Client | None = None) -> str:
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise AskError("The assistant is not switched on for this server yet.")
    model = os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)
    config: dict = {"temperature": 0}
    if schema is not None:
        config.update({"responseMimeType": "application/json", "responseSchema": schema})
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": config}
    http = client or httpx.Client(timeout=timeout)
    try:
        # the key goes in a header, not the URL, so it never lands in logs
        r = http.post(URL.format(model=model), headers={"x-goog-api-key": key, "Content-Type": "application/json"}, json=body)
    except httpx.HTTPError:
        raise AskError("The assistant could not be reached. Please try again.")
    if r.status_code == 429:
        raise AskError("The assistant is busy right now (free-tier limit). Please try again in a minute.")
    if r.status_code >= 400:
        raise AskError("The assistant had a problem. Please try again.")
    try:
        return r.json()["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, ValueError, json.JSONDecodeError):
        raise AskError("The assistant gave an answer I could not read. Please try again.")
