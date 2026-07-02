"""Thin Groq (OpenAI-compatible) chat client with JSON-mode helper."""
import json
import re
import httpx
from . import config


class LLMError(Exception):
    pass


def chat(messages, max_tokens=None, temperature=0.4, json_mode=False):
    """Single blocking chat completion. Returns the assistant string content."""
    if not config.LLM_API_KEY:
        raise LLMError("LLM_API_KEY / GROQ_API_KEY is not set (check falconforge/.env.local).")

    body = {
        "model": config.LLM_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens or config.LLM_MAX_TOKENS,
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}

    try:
        resp = httpx.post(
            f"{config.LLM_BASE_URL}/chat/completions",
            headers={"Authorization": f"Bearer {config.LLM_API_KEY}"},
            json=body,
            timeout=config.LLM_TIMEOUT,
        )
    except httpx.HTTPError as e:
        raise LLMError(f"Network error calling LLM ({config.LLM_BASE_URL}): {e}") from e

    if resp.status_code != 200:
        raise LLMError(f"LLM {resp.status_code}: {resp.text[:400]}")

    data = resp.json()
    return data["choices"][0]["message"]["content"]


def chat_json(messages, max_tokens=None, temperature=0.3):
    """Chat expecting a JSON object back. Robust to code-fenced / prefixed output."""
    raw = chat(messages, max_tokens=max_tokens, temperature=temperature, json_mode=True)
    return _extract_json(raw)


def _extract_json(text):
    text = text.strip()
    # strip ```json fences if the model added them despite json_mode
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # last resort: grab the outermost {...}
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            return json.loads(text[start : end + 1])
        raise LLMError(f"Model did not return valid JSON: {text[:300]}")
