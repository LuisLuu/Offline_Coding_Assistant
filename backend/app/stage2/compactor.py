from __future__ import annotations

import asyncio
import json
import re
from typing import Any

TRIGGER_MSG_COUNT = 12
TRIGGER_CHAR_BUDGET = 14000
KEEP_RECENT_MSGS = 4
MAX_ACTIVE_EPISODES = 8

_LOCKS: dict[str, asyncio.Lock] = {}

COMPACT_SYSTEM = (
    "You are a conversation memory compactor for a coding assistant. "
    "Output ONLY one valid JSON object with no markdown fences and no extra text. "
    "Use this exact schema: "
    '{"intent":"onboarding|planning|debugging|review|refactoring|general",'
    '"topic":"short 1-line title",'
    '"key_points":["up to 4 concise facts or explanations"],'
    '"entities":["up to 6 file, table, route, or module names"],'
    '"outcomes":["up to 4 decisions, fixes, or conclusions"],'
    '"open_threads":["up to 3 unresolved questions or next steps"]}.'
)


def _extract_json(raw: str) -> dict[str, Any] | None:
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", (raw or "").strip(), flags=re.I)
    m = re.search(r"\{.*\}", text, flags=re.S)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
    except Exception:
        return None
    if not isinstance(obj, dict):
        return None
    return {
        "intent": str(obj.get("intent") or "general")[:32],
        "topic": str(obj.get("topic") or "Chat segment")[:140],
        "key_points": [str(x)[:200] for x in (obj.get("key_points") or [])[:4]],
        "entities": [str(x)[:100] for x in (obj.get("entities") or [])[:6]],
        "outcomes": [str(x)[:200] for x in (obj.get("outcomes") or [])[:4]],
        "open_threads": [str(x)[:200] for x in (obj.get("open_threads") or [])[:3]],
    }


def build_qa_memory(store: Any, audit_id: str) -> tuple[str, list[dict[str, str]]]:
    episodes = store.list_qa_compactions(audit_id)
    uncompacted = store.list_uncompacted_qa(audit_id)

    memory_block = ""
    if episodes:
        active = episodes[-MAX_ACTIVE_EPISODES:]
        payload = [
            {"episode": e["episode_num"], "msg_range": [e["from_msg_id"], e["to_msg_id"]], **e["summary"]}
            for e in active
        ]
        compact_json = json.dumps(payload, separators=(",", ":"), ensure_ascii=True)
        memory_block = (
            "\n\nCONVERSATION_MEMORY_JSON (compacted prior chat episodes for this project; "
            "use for continuity, trust live repo files if code changed):\n"
            + compact_json
        )

    recent_turns = [
        {"role": m["role"], "content": str(m["content"])[:4000]}
        for m in uncompacted[-TRIGGER_MSG_COUNT:]
    ]
    return memory_block, recent_turns


async def maybe_compact_qa(store: Any, audit_id: str, llm: Any) -> dict[str, Any] | None:
    lock = _LOCKS.setdefault(audit_id, asyncio.Lock())
    if lock.locked():
        return None
    async with lock:
        uncompacted = store.list_uncompacted_qa(audit_id)
        total_chars = sum(len(str(m.get("content") or "")) for m in uncompacted)
        if len(uncompacted) < TRIGGER_MSG_COUNT and total_chars < TRIGGER_CHAR_BUDGET:
            return None
        to_compact = uncompacted[:-KEEP_RECENT_MSGS]
        if len(to_compact) < 4:
            return None

        transcript = "\n".join(
            f"[{m['id']}] {m['role'].upper()}: {str(m['content'])[:1200]}"
            for m in to_compact
        )
        try:
            raw = await llm.chat(
                model="scout",
                system=COMPACT_SYSTEM,
                user=f"Compact these {len(to_compact)} chat messages:\n\n{transcript}",
                max_tokens=512,
                temperature=0.1,
            )
        except Exception:
            return None

        summary = _extract_json(raw)
        if not summary:
            return None

        existing = store.list_qa_compactions(audit_id)
        ep_num = (existing[-1]["episode_num"] + 1) if existing else 1
        store.save_qa_compaction(
            audit_id=audit_id,
            episode_num=ep_num,
            from_msg_id=to_compact[0]["id"],
            to_msg_id=to_compact[-1]["id"],
            summary=summary,
        )
        return summary