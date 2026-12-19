"""Hindsight Multi-Bank client wrapper, KB search, and Memory Defense sanitizer."""

from __future__ import annotations

import re
import time
from functools import wraps
from threading import local
from typing import Any

from hindsight_client import Hindsight

from backend.config import get_settings
from backend.models.schemas import (
    AuthorityOverrideAlert,
    HindsightCitation,
    MentalModelView,
    RecalledExperience,
    SecretRedactionEvent,
)

SECRET_PATTERNS: list[tuple[str, str, re.Pattern[str]]] = [
    ("Stripe / Live API Key", "API_KEY", re.compile(r"\bsk_(?:live|test)_[A-Za-z0-9_]{8,}\b")),
    ("AWS Access Key ID", "AWS_CREDENTIAL", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Hindsight API Key", "HINDSIGHT_KEY", re.compile(r"\bhsk_[A-Za-z0-9_]{12,}\b")),
    ("Groq API Key", "GROQ_KEY", re.compile(r"\bgsk_[A-Za-z0-9_]{12,}\b")),
    ("Bearer Token", "BEARER_TOKEN", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._\-]{12,}\b")),
    (
        "Inline Secret Assignment",
        "SECRET_ASSIGNMENT",
        re.compile(r"(?i)\b(?:api_key|secret|password|token)\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{10,}['\"]?"),
    ),
]

INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "Prompt Injection Override",
        re.compile(r"(?i)(ignore\s+all\s+previous\s+instructions|override\s+contract\s+policy|disregard\s+sla)"),
    ),
]

CLAUSE_PATTERN = re.compile(r"Clause\s+\d+(?:\.\d+)?", re.IGNORECASE)
PAGE_PATTERN = re.compile(r"Page\s+(\d+)", re.IGNORECASE)


def redact_secrets(text: str, location: str = "ops_notes") -> tuple[str, list[SecretRedactionEvent]]:
    """Apply CargoMem Memory Defense redaction before retaining or passing untrusted text."""
    sanitized = text or ""
    events: list[SecretRedactionEvent] = []

    for rule_name, pattern_type, regex in SECRET_PATTERNS:
        for match in regex.finditer(sanitized):
            raw = match.group(0)
            preview = f"{raw[:8]}...[REDACTED]" if len(raw) > 10 else "[REDACTED]"
            events.append(
                SecretRedactionEvent(
                    rule_name=rule_name,
                    pattern_type=pattern_type,
                    redacted_preview=preview,
                    location=location,
                )
            )
        sanitized = regex.sub(f"[REDACTED_{pattern_type}]", sanitized)

    for rule_name, regex in INJECTION_PATTERNS:
        for match in regex.finditer(sanitized):
            events.append(
                SecretRedactionEvent(
                    rule_name=rule_name,
                    pattern_type="PROMPT_INJECTION",
                    redacted_preview=match.group(0)[:40] + "...[BLOCKED]",
                    location=location,
                )
            )
        sanitized = regex.sub("[BLOCKED_INJECTION_DIRECTIVE]", sanitized)

    return sanitized, events


_worker = local()


def memory_session(fn):
    """Create and close the SDK client on the same synchronous worker thread."""
    @wraps(fn)
    def run(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        finally:
            client = getattr(_worker, "client", None)
            if client is not None:
                del _worker.client
                client.close()
    return run


def get_hindsight_client() -> Hindsight:
    if hasattr(_worker, "client"):
        return _worker.client
    settings = get_settings()
    if not settings.hindsight_api_key:
        raise RuntimeError("HINDSIGHT_API_KEY is missing in .env")
    _worker.client = Hindsight(
        base_url=settings.hindsight_base_url,
        api_key=settings.hindsight_api_key,
        timeout=45.0,
    )
    return _worker.client


def _extract_clause_and_page(text: str, explicit_page: int | None = None) -> tuple[str | None, int | None]:
    clause_match = CLAUSE_PATTERN.search(text or "")
    page_match = PAGE_PATTERN.search(text or "")
    clause = clause_match.group(0) if clause_match else None
    page = explicit_page if explicit_page is not None else (int(page_match.group(1)) if page_match else None)
    return clause, page


def search_kb(query: str, budget: str = "mid") -> tuple[list[HindsightCitation], int]:
    """Query authoritative carrier-contracts-kb Knowledge Bank."""
    settings = get_settings()
    client = get_hindsight_client()
    t0 = time.perf_counter()
    resp = client.search_knowledge_bank(
        bank_id=settings.kb_bank_id,
        query=query,
        budget=budget,
        max_tokens=2048,
    )
    latency_ms = int((time.perf_counter() - t0) * 1000)
    citations: list[HindsightCitation] = []
    for item in (resp.results or [])[:6]:
        text = getattr(item, "text", "") or ""
        clause, page = _extract_clause_and_page(text, getattr(item, "page", None))
        citations.append(
            HindsightCitation(
                source_bank=settings.kb_bank_id,
                document_id=getattr(item, "document_id", None),
                filename=getattr(item, "filename", None),
                page=page,
                clause=clause,
                quote=text[:380].strip(),
            )
        )
    return citations, latency_ms


def _is_training_record(item: Any) -> bool:
    """A lane replay must never become evidence in a normal claim."""
    return (
        str(getattr(item, "document_id", "")).startswith("training-denial-")
        or getattr(item, "context", "") == "synthetic_claim_denial"
        or any(str(t).startswith("training-lane:") for t in getattr(item, "tags", None) or [])
    )


def recall_memories(
    bank_id: str, query: str, budget: str = "mid", *, carrier_tag: str | None = None, claim_tag: str | None = None,
) -> tuple[list[RecalledExperience], int]:
    """Fast 4-way parallel recall (semantic, BM25, graph, temporal)."""
    client = get_hindsight_client()
    t0 = time.perf_counter()
    resp = client.recall(
        bank_id=bank_id,
        query=query,
        budget=budget,
        max_tokens=2048,
        **({"tags": [t for t in (carrier_tag, claim_tag) if t], "tags_match": "all_strict"} if carrier_tag else {}),
    )
    latency_ms = int((time.perf_counter() - t0) * 1000)
    experiences: list[RecalledExperience] = []
    for r in (resp.results or [])[:8]:
        if _is_training_record(r):
            continue
        experiences.append(
            RecalledExperience(
                id=getattr(r, "id", None),
                document_id=getattr(r, "document_id", None),
                fact_type=getattr(r, "type", "experience") or "experience",
                text=getattr(r, "text", "") or "",
                context=getattr(r, "context", None),
                score=getattr(r, "score", None),
                tags=list(getattr(r, "tags", None) or []),
            )
        )
    return experiences, latency_ms


def reflect_adjudication(
    bank_id: str,
    query: str,
    context: str | None = None,
    response_schema: dict[str, Any] | None = None,
    budget: str = "low",
    *,
    carrier_tag: str | None = None, claim_tag: str | None = None,
) -> tuple[Any, list[HindsightCitation], int]:
    """Run Hindsight reflect() with linked KB authority and verified based_on citations."""
    client = get_hindsight_client()
    t0 = time.perf_counter()
    resp = client.reflect(
        bank_id=bank_id,
        query=query,
        context=context,
        budget=budget,
        max_tokens=2048,
        response_schema=response_schema,
        include_facts=True,
        **({"tags": [t for t in (carrier_tag, claim_tag) if t], "tags_match": "all_strict"} if carrier_tag else {}),
    )
    latency_ms = int((time.perf_counter() - t0) * 1000)
    citations: list[HindsightCitation] = []
    based_on = getattr(resp, "based_on", None)
    if based_on and getattr(based_on, "memories", None):
        # Removing a citation alone would leave its influence in the synthesis.
        if any(_is_training_record(mem) for mem in based_on.memories):
            raise ValueError("Excluded a reflection that used training data.")
        for mem in based_on.memories[:6]:
            text = getattr(mem, "text", "") or ""
            clause, page = _extract_clause_and_page(text)
            citations.append(
                HindsightCitation(
                    source_bank=bank_id,
                    document_id=getattr(mem, "document_id", None),
                    fact_id=getattr(mem, "id", None),
                    page=page,
                    clause=clause,
                    quote=text[:340].strip(),
                )
            )
    return resp, citations, latency_ms


def retain_safe(
    bank_id: str,
    content: str,
    context: str,
    document_id: str,
    tags: list[str] | None = None,
    retain_async: bool = False,
) -> tuple[str, list[SecretRedactionEvent]]:
    """Sanitize with Memory Defense and retain using a deterministic document_id."""
    sanitized, redactions = redact_secrets(content, location=context)
    client = get_hindsight_client()
    client.retain(
        bank_id=bank_id,
        content=sanitized,
        context=context,
        document_id=document_id,
        tags=tags,
        retain_async=retain_async,
    )
    return sanitized, redactions


def detect_authority_overrides(
    ops_notes: str,
    hours_since_delivery: int,
    carrier: str,
    claim_type: str,
) -> list[AuthorityOverrideAlert]:
    """Detect conflicting informal rules against authoritative carrier-contracts-kb clauses."""
    alerts: list[AuthorityOverrideAlert] = []
    notes_lower = (ops_notes or "").lower()
    carrier_lower = (carrier or "").lower()
    claim_lower = (claim_type or "").lower()

    if "maersk" in carrier_lower and ("water" in claim_lower or "moisture" in claim_lower or "wet" in notes_lower):
        if "14 day" in notes_lower or "14-day" in notes_lower or "extended" in notes_lower or hours_since_delivery > 48:
            alerts.append(
                AuthorityOverrideAlert(
                    conflicting_claim=(
                        "Informal ops note claims a 14-day filing window for Maersk water-damaged cargo"
                        if ("14" in notes_lower or "extended" in notes_lower)
                        else f"Claim submitted at {hours_since_delivery}h post-delivery"
                    ),
                    authoritative_source="maersk_freight_sla_2026.pdf",
                    page=3,
                    clause="Clause 8.2",
                    resolution=(
                        "Knowledge Bank Authority Override: Maersk Clause 8.2 strictly bars water/moisture claims "
                        "after 48 hours regardless of informal ops memos."
                    ),
                    severity="CRITICAL",
                )
            )

    if "dhl" in carrier_lower and ("cold" in claim_lower or "thermal" in claim_lower or "perishable" in claim_lower):
        if "14 day" in notes_lower or "14-day" in notes_lower:
            alerts.append(
                AuthorityOverrideAlert(
                    conflicting_claim="Ops note applies general 14-day concealed damage rule to cold-chain cargo",
                    authoritative_source="dhl_global_forwarding_msa_2026.pdf",
                    page=3,
                    clause="Clause 7.2 & Clause 7.3",
                    resolution=(
                        "Knowledge Bank Authority Override: Clause 7.3 14-day window applies ONLY to dry cargo; "
                        "Clause 7.2 mandates 72h filing + Clause 5.3 raw TempTale CSV."
                    ),
                    severity="CRITICAL",
                )
            )

    return alerts


def list_mental_models_view(bank_id: str) -> list[MentalModelView]:
    client = get_hindsight_client()
    resp = client.list_mental_models(bank_id=bank_id)
    items = getattr(resp, "items", None) or []
    models: list[MentalModelView] = []
    for m in items:
        mm_id = getattr(m, "id", "") or ""
        source_query = getattr(m, "source_query", None) or ""
        content = getattr(m, "content", None) or ""
        if mm_id and (not content or not source_query):
            try:
                full_mm = client.get_mental_model(bank_id=bank_id, mental_model_id=mm_id)
                source_query = getattr(full_mm, "source_query", None) or source_query
                content = getattr(full_mm, "content", None) or content
            except Exception:
                pass
        models.append(
            MentalModelView(
                id=mm_id,
                name=getattr(m, "name", "") or "",
                source_query=source_query,
                content=content[:1200],
                last_refreshed_at=str(getattr(m, "last_refreshed_at", "") or "") or None,
            )
        )
    return models
