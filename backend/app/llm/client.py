from __future__ import annotations
import json, re
import httpx

LLM_BASE_URL = "http://127.0.0.1:8080"

class LocalLLMClient:
    def __init__(self, base_url: str = LLM_BASE_URL) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = httpx.Timeout(600.0, connect=10.0)

    async def chat(
        self,
        model: str,
        system: str,
        user: str,
        max_tokens: int = 2048,
        temperature: float = 0.2,
    ) -> str:
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(f"{self.base_url}/v1/chat/completions", json=payload)
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"].strip()

    async def unload_model(self, model: str) -> None:
        """Explicitly unload a model in llama-server Router Mode to keep 8 GB VRAM clean."""
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                await client.post(f"{self.base_url}/models/unload", json={"model": model})
            except Exception:
                # --models-max 1 still guarantees LRU eviction on next stage
                pass

    @staticmethod
    def extract_json(raw: str) -> dict:
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.S)
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            m = re.search(r"\{.*\}", cleaned, flags=re.S)
            if m:
                return json.loads(m.group(0))
            return {"raw_fallback": raw.strip()}