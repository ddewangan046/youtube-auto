"""Free LLM client — OpenAI-compatible endpoint (Gemini free tier).

Free tier par 503/429 aam hain, isliye model fallback chain + retry.
"""
import json
import os
import re
import time

import requests

from .utils import log

DEFAULT_FALLBACKS = "gemini-3.5-flash,gemini-3.5-flash-lite,gemini-3.1-flash-lite"


def _env():
    return (
        os.environ.get(
            "LLM_BASE_URL",
            "https://generativelanguage.googleapis.com/v1beta/openai",
        ).rstrip("/"),
        os.environ.get("LLM_API_KEY", "").strip(),
        os.environ.get("LLM_MODEL", "gemini-4-hydrogen").strip(),
    )


def _models():
    primary = _env()[2]
    raw = os.environ.get("LLM_FALLBACK_MODELS", DEFAULT_FALLBACKS)
    out = [primary]
    for m in raw.split(","):
        m = m.strip()
        if m and m not in out:
            out.append(m)
    return out


def available():
    return bool(_env()[1])


def _post(base, key, payload):
    return requests.post(
        f"{base}/chat/completions",
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=180,
    )


def chat(messages, temperature=0.8, max_tokens=4096, json_mode=False, retries=2):
    base, key, _ = _env()
    if not key:
        raise RuntimeError("LLM_API_KEY set nahi hai — .env me daalo")

    errors = []
    for model in _models():
        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        for attempt in range(1, retries + 1):
            try:
                r = _post(base, key, payload)
                # kuch models response_format support nahi karte
                if r.status_code >= 400 and "response_format" in payload:
                    payload.pop("response_format", None)
                    r = _post(base, key, payload)

                if r.status_code in (429, 503):
                    raise RuntimeError(f"busy ({r.status_code})")
                r.raise_for_status()

                content = r.json()["choices"][0]["message"].get("content") or ""
                if not content.strip():
                    raise RuntimeError("empty response")
                if model != _env()[2]:
                    log(f"model fallback use hua: {model}")
                return content

            except Exception as e:
                errors.append(f"{model}: {e}")
                log(f"LLM {model} try {attempt}/{retries} fail: {e}")
                if attempt < retries:
                    time.sleep(min(2 ** attempt, 8))

    raise RuntimeError("Saare models fail: " + " | ".join(errors[-4:]))


def parse_json(text):
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?", "", text).strip()
    text = re.sub(r"```$", "", text).strip()
    try:
        return json.loads(text)
    except Exception:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            return json.loads(m.group(0))
        raise
