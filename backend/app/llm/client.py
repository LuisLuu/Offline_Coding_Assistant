from __future__ import annotations

import json
import re
from typing import Any, AsyncGenerator

import httpx


class LocalLLMClient:
    def __init__(self, base_url: str = "http://127.0.0.1:8081") -> None:
        self.base_url = base_url.rstrip("/")

    async def chat(
        self,
        model: str,
        system: str,
        user: str,
        max_tokens: int = 2048,
        temperature: float = 0.2,
        enable_thinking: bool | None = None,
    ) -> str:
        payload: dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": False,
        }
        if enable_thinking is not None:
            payload["chat_template_kwargs"] = {"enable_thinking": enable_thinking}

        async with httpx.AsyncClient(timeout=httpx.Timeout(600.0, connect=15.0)) as client:
            r = await client.post(f"{self.base_url}/v1/chat/completions", json=payload)
            r.raise_for_status()
            data = r.json()
        msg = data["choices"][0]["message"]
        return (msg.get("content") or msg.get("reasoning_content") or "").strip()

    async def chat_stream(
        self,
        model: str,
        messages: list[dict[str, Any]],
        max_tokens: int = 3072,
        temperature: float = 0.2,
    ) -> AsyncGenerator[dict[str, str], None]:
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": True,
        }
        async with httpx.AsyncClient(timeout=httpx.Timeout(600.0, connect=15.0)) as client:
            async with client.stream(
                "POST", f"{self.base_url}/v1/chat/completions", json=payload
            ) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    body = line[5:].strip()
                    if body == "[DONE]":
                        break
                    try:
                        chunk = json.loads(body)
                    except Exception:
                        continue
                    choices = chunk.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}
                    if delta.get("reasoning_content"):
                        yield {"type": "reasoning", "text": delta["reasoning_content"]}
                    if delta.get("content"):
                        yield {"type": "token", "text": delta["content"]}

    async def unload_model(self, model: str) -> bool:
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                r = await client.post(f"{self.base_url}/models/unload", json={"model": model})
                return r.status_code < 400
        except Exception:
            return False

    @staticmethod
    def extract_json(raw: str) -> dict[str, Any]:
        text = (raw or "").strip()
        fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
        if fenced:
            text = fenced.group(1)
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            text = text[start : end + 1]
        return json.loads(text)