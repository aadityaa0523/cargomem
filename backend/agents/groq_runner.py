"""Hardened Groq structured-output & flat tool-calling runner with 2-retry Pydantic self-healing."""

from __future__ import annotations

import json
import re
from typing import Any, Callable, TypeVar

from groq import Groq
from pydantic import BaseModel, ValidationError

from backend.config import get_settings

TModel = TypeVar("TModel", bound=BaseModel)

THINK_TAG_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL | re.IGNORECASE)

# Flat tool schemas (max 5 tools per AGENTS.md)
FLAT_AGENT_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "lookup_contract_clause",
            "description": "Look up an authoritative carrier SLA/MSA clause from carrier-contracts-kb.",
            "parameters": {
                "type": "object",
                "properties": {
                    "carrier": {"type": "string"},
                    "query": {"type": "string"},
                },
                "required": ["carrier", "query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "recall_past_claims",
            "description": "Recall historical won/denied claim Experiences from Hindsight memory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_filing_deadline",
            "description": "Check hours_since_delivery against the carrier's strict contractual window.",
            "parameters": {
                "type": "object",
                "properties": {
                    "carrier": {"type": "string"},
                    "claim_type": {"type": "string"},
                    "hours_since_delivery": {"type": "integer"},
                },
                "required": ["carrier", "claim_type", "hours_since_delivery"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "verify_evidence_completeness",
            "description": "Check attached evidence items against carrier-mandatory checklist.",
            "parameters": {
                "type": "object",
                "properties": {
                    "carrier": {"type": "string"},
                    "claim_type": {"type": "string"},
                    "attached_count": {"type": "integer"},
                },
                "required": ["carrier", "claim_type", "attached_count"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "flag_authority_conflict",
            "description": "Flag when an informal ops memo conflicts with an authoritative Knowledge Bank PDF clause.",
            "parameters": {
                "type": "object",
                "properties": {
                    "conflicting_claim": {"type": "string"},
                    "clause": {"type": "string"},
                },
                "required": ["conflicting_claim", "clause"],
            },
        },
    },
]

assert len(FLAT_AGENT_TOOLS) <= 5, "AGENTS.md requires max 5 flat tools"


def strip_markdown_json(raw: str) -> str:
    """Strip <think> blocks and markdown ```json fences before JSON parsing."""
    cleaned = THINK_TAG_RE.sub("", raw or "").strip()
    fence_match = FENCE_RE.search(cleaned)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    else:
        # Attempt to locate outermost JSON object if extra prose surrounds it
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            cleaned = cleaned[start : end + 1]
    return cleaned


class HardenedGroqRunner:
    """Runs Groq models with strict Pydantic v2 validation and a 2-retry self-healing loop."""

    def __init__(self, client: Groq | None = None) -> None:
        settings = get_settings()
        self.settings = settings
        if client is not None:
            self.client = client
        elif settings.groq_api_key:
            self.client = Groq(api_key=settings.groq_api_key)
        else:
            self.client = None

    @property
    def is_live(self) -> bool:
        return self.client is not None

    def run_structured(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        schema_cls: type[TModel],
        fallback_fn: Callable[[], TModel] | None = None,
        max_retries: int = 2,
        temperature: float = 0.1,
    ) -> tuple[TModel, int, str]:
        """Return (validated_model, retries_used, mode_tag)."""
        if self.client is None:
            if fallback_fn is not None and self.settings.allow_fallback:
                return fallback_fn(), 0, "fallback_no_groq_key"
            raise RuntimeError("GROQ_API_KEY is not configured in .env")

        schema_json = json.dumps(schema_cls.model_json_schema(), indent=2)
        messages: list[dict[str, str]] = [
            {
                "role": "system",
                "content": (
                    f"{system_prompt}\n\n"
                    "Respond ONLY with valid JSON conforming strictly to this JSON Schema:\n"
                    f"{schema_json}"
                ),
            },
            {"role": "user", "content": user_prompt},
        ]

        last_error: str = ""
        for attempt in range(max_retries + 1):
            try:
                completion = self.client.chat.completions.create(
                    model=model,
                    messages=messages,  # type: ignore[arg-type]
                    temperature=temperature,
                    max_tokens=1600,
                )
                raw_text = (completion.choices[0].message.content or "").strip()
                cleaned = strip_markdown_json(raw_text)
                parsed = json.loads(cleaned)
                validated = schema_cls.model_validate(parsed)
                return validated, attempt, "live"
            except (json.JSONDecodeError, ValidationError, KeyError, IndexError) as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                if attempt < max_retries:
                    messages.append({"role": "assistant", "content": raw_text if "raw_text" in locals() else "{}"})
                    messages.append(
                        {
                            "role": "user",
                            "content": (
                                f"Your previous output failed strict Pydantic validation ({last_error}). "
                                "Fix the JSON and return ONLY a valid JSON object matching the schema."
                            ),
                        }
                    )
                    continue
                if fallback_fn is not None and self.settings.allow_fallback:
                    return fallback_fn(), attempt, f"fallback_after_error:{type(exc).__name__}"
                raise ValueError(f"Groq output failed validation after {max_retries} retries: {last_error}") from exc
            except Exception as exc:
                if fallback_fn is not None and self.settings.allow_fallback:
                    return fallback_fn(), attempt, f"fallback_api_error:{type(exc).__name__}"
                raise

        raise RuntimeError(f"Unreachable retry exit: {last_error}")
