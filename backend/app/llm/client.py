from __future__ import annotations

import json
import os
import re
from typing import Any, AsyncGenerator

import httpx


class LocalLLMClient:
    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8081",
        api_key: str = "",
        is_external: bool = False,
        model_map: dict[str, str] | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = (api_key or "").strip()
        self.is_external = is_external
        self.model_map = model_map or {}

    @classmethod
    def from_store(cls, store: Any) -> "LocalLLMClient":
        cfg = store.get_llm_config() if hasattr(store, "get_llm_config") else {}
        if cfg.get("mode") == "external" and cfg.get("base_url"):
            return cls(
                base_url=cfg["base_url"],
                api_key=cfg.get("api_key", ""),
                is_external=True,
                model_map={
                    "scout": cfg.get("scout_model") or cfg.get("architect_model") or "gpt-4o-mini",
                    "architect": cfg.get("architect_model") or cfg.get("scout_model") or "gpt-4o-mini",
                },
            )
        router_url = os.environ.get("LLM_ROUTER_URL", "http://127.0.0.1:8081")
        return cls(base_url=router_url, is_external=False)

    def _chat_url(self) -> str:
        if self.base_url.endswith("/chat/completions"):
            return self.base_url
        if self.base_url.endswith("/v1") or self.base_url.endswith("/openai"):
            return f"{self.base_url}/chat/completions"
        return f"{self.base_url}/v1/chat/completions"

    def _headers(self) -> dict[str, str]:
        h = {"Content-Type": "application/json"}
        if self.api_key:
            h["Authorization"] = f"Bearer {self.api_key}"
        return h

    def _resolve_model(self, model: str) -> str:
        return self.model_map.get(model, model)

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
            "model": self._resolve_model(model),
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": False,
        }
        if (not self.is_external) and (enable_thinking is not None):
            payload["chat_template_kwargs"] = {"enable_thinking": enable_thinking}

        async with httpx.AsyncClient(timeout=httpx.Timeout(600.0, connect=20.0)) as client:
            r = await client.post(self._chat_url(), json=payload, headers=self._headers())
            if r.status_code >= 400:
                raise RuntimeError(f"HTTP {r.status_code}: {r.text[:350]}")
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
            "model": self._resolve_model(model),
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": True,
        }
        async with httpx.AsyncClient(timeout=httpx.Timeout(600.0, connect=20.0)) as client:
            async with client.stream(
                "POST", self._chat_url(), json=payload, headers=self._headers()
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
        if self.is_external:
            return True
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