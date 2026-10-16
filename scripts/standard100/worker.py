"""One bounded request at a time to a local llama.cpp OpenAI endpoint."""

from __future__ import annotations

import json
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


OUTPUT_TOKEN_CAPS = {
    "evalplus": 1200,
    "gsm8k": 384,
    "arc_challenge": 384,
    "hellaswag": 384,
    "practical": 384,
}


def build_chat_request(task: dict[str, Any], model_alias: str) -> dict[str, Any]:
    category = task.get("category")
    max_tokens = task.get("output_token_cap") or OUTPUT_TOKEN_CAPS.get(category, 384)
    body = {
        "model": model_alias,
        "messages": [{"role": "user", "content": task["prompt"]}],
        "temperature": 0,
        "seed": 42,
        "top_p": 1,
        "max_tokens": max_tokens,
        "stream": False,
        "timings_per_token": True,
    }
    sampling = task.get("sampling")
    if sampling is not None:
        if "temperature" in sampling:
            body["temperature"] = sampling["temperature"]
        if "top_p" in sampling:
            body["top_p"] = sampling["top_p"]
    if task.get("tools"):
        body["tools"] = task["tools"]
        body["tool_choice"] = task.get("tool_choice", "auto")
    return body


def generate_one(base_url: str, task: dict[str, Any], timeout_seconds: int,
                 model_alias: str = "standard100") -> dict[str, Any]:
    body = json.dumps(build_chat_request(task, model_alias)).encode("utf-8")
    request = Request(
        base_url.rstrip("/") + "/v1/chat/completions",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    started = time.monotonic()
    try:
        with urlopen(request, timeout=timeout_seconds) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:1000]
        raise RuntimeError(f"llama.cpp HTTP {exc.code}: {detail}") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(f"llama.cpp request failed: {exc}") from exc
    elapsed = time.monotonic() - started
    choices = payload.get("choices") or []
    message = choices[0].get("message") if choices else None
    content = message.get("content") if isinstance(message, dict) else None
    tool_calls = message.get("tool_calls") if isinstance(message, dict) else None
    has_tool_calls = isinstance(tool_calls, list) and bool(tool_calls)
    # A tool-only response is the native path (design 6.3): the template/parser may strip the
    # parsed call out of the generated text, leaving content blank with a populated tool_calls.
    if (not isinstance(content, str) or not content.strip()) and not has_tool_calls:
        raise RuntimeError("llama.cpp returned no completion text")
    usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
    timings = payload.get("timings")
    if not isinstance(timings, dict):
        extra = payload.get("model_extra")
        timings = extra.get("timings", {}) if isinstance(extra, dict) else {}
    return {
        "response": content if isinstance(content, str) else "",
        "elapsed_seconds": round(elapsed, 3),
        "prompt_tokens": usage.get("prompt_tokens"),
        "completion_tokens": usage.get("completion_tokens"),
        "prompt_tokens_per_second": _number(timings.get("prompt_per_second")),
        "generation_tokens_per_second": _number(timings.get("predicted_per_second")),
        "usage": usage,
        "timings": timings,
        "tool_calls": tool_calls,
        "finish_reason": choices[0].get("finish_reason") if choices else None,
    }


def _number(value: Any) -> float | None:
    return round(float(value), 3) if isinstance(value, (float, int)) else None
