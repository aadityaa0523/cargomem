"""One synthetic earlier claim per lane. Only retrieved facts can change a checklist."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from time import perf_counter
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.memory.client import redact_secrets

DHL = "scenario-2-dhl-coldchain"
MAERSK = "maersk_freight_sla_2026.pdf"


@dataclass(frozen=True)
class Denial:
    label: str
    event: str
    signal: str
    action: str


@dataclass(frozen=True)
class Scenario:
    route: str
    baseline: str
    contract: str
    page: int
    clause: str
    reasons: dict[str, Denial]


SCENARIOS = {
    "scenario-1-maersk-water": Scenario(
        "Maersk water damage from Chennai to Hyderabad",
        "Include the receiving gate scan and timestamped dock photos to challenge the clean receipt.",
        MAERSK, 1, "1.3",
        {
            "seal": Denial(
                "Unreadable seal number",
                "The container seal number was unreadable in the dock photos.",
                r"\bseal\b",
                "Request a close-up of the seal and match its number to the container record.",
            ),
            "sequence": Denial(
                "Unclear photo sequence",
                "The photo sequence did not show whether the leak predated unloading.",
                r"\b(sequence|unload\w*|chronolog\w*|order of (?:the )?photos)\b",
                "Ask for the original photo sequence from door opening through unloading.",
            ),
        },
    ),
    DHL: Scenario(
        "DHL cold chain from Frankfurt to Hyderabad",
        "Request the raw, continuous logger CSV. A screenshot alone is insufficient.",
        "dhl_global_forwarding_msa_2026.pdf", 2, "5.3",
        {
            "clock": Denial(
                "Missing UTC offset",
                "The temperature logger clock had no UTC offset.",
                r"\b(utc|time[ -]?zone|time offset)\b",
                "Request a timestamp export with the UTC offset.",
            ),
            "serial": Denial(
                "Missing logger serial",
                "The temperature logger serial number was missing.",
                r"\b(serial|logger (?:id|identifier))\b",
                "Match the logger serial number to the shipment manifest.",
            ),
        },
    ),
    "scenario-3-fedex-crush": Scenario(
        "FedEx crate crush from Bengaluru to Hyderabad",
        "Document the four stacking warnings and preserve the crate for five business days.",
        "fedex_freight_ltl_tariff_2026.pdf", 3, "8.1",
        {
            "footprint": Denial(
                "No overhead crush photo",
                "No overhead photo showed the upper pallet footprint on the damaged crate.",
                r"\b(footprint|overhead|top[ -]down)\b",
                "Ask the dock for an overhead photo showing the upper pallet footprint.",
            ),
            "custody": Denial(
                "Unnamed dock custodian",
                "No dock custodian was named for the crate inspection hold.",
                r"\b(custod\w*|responsible|contact person)\b",
                "Record who controls the crate and where the carrier can inspect it.",
            ),
        },
    ),
    "scenario-4-authority-defense": Scenario(
        "Maersk late water claim from Singapore to Hyderabad",
        "Keep filing blocked. The informal memo cannot extend the 48-hour deadline.",
        MAERSK, 3, "8.2",
        {
            "waiver": Denial(
                "Unsigned extension",
                "The claimed deadline extension lacked a signed carrier waiver.",
                r"\b(extension|waiver|signature)\b",
                "Escalate any signed waiver for independent review. Keep the filing blocked.",
            ),
            "credentials": Denial(
                "Unredacted access token",
                "The internal memo contained an unredacted access token.",
                r"\b(token|credentials?|api key)\b",
                "Withhold the memo and request a redacted copy. Keep the filing blocked.",
            ),
        },
    ),
}


def options() -> dict[str, Any]:
    return {
        "scenarios": [
            {
                "scenario_id": key,
                "baseline": case.baseline,
                "contract": case.contract,
                "page": case.page,
                "clause": case.clause,
                "reasons": [{"id": rid, "label": d.label} for rid, d in case.reasons.items()],
            }
            for key, case in SCENARIOS.items()
        ]
    }


class Replay(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lane: str = Field(pattern=r"^[a-f0-9]{12}$")
    scenario_id: str = DHL
    action: Literal["review", "learn"]
    reason: str | None = None

    @model_validator(mode="after")
    def validate_choice(self) -> Replay:
        case = SCENARIOS.get(self.scenario_id)
        if not case:
            raise ValueError("Choose a supported shipment.")
        if self.action == "review":
            # Legacy clients sent their radio selection on every request.
            self.reason = None
        elif self.reason is None and "scenario_id" not in self.model_fields_set:
            self.reason = "clock"
        elif self.reason not in case.reasons:
            raise ValueError("Choose a denial reason belonging to this shipment.")
        return self


class ReplayResult(BaseModel):
    source: str
    live: bool
    scenario_id: str
    lane: str
    baseline: str
    contract: str
    page: int
    clause: str
    bank: str | None
    tag: str
    query: str | None = None
    document: str | None = None
    fact: str | None = None
    fact_id: str | None = None
    fact_count: int = 0
    action: str | None = None
    matched: bool = False
    recorded_at: datetime | None = None
    observed_at: datetime
    latency_ms: int


@dataclass(frozen=True)
class Fact:
    text: str
    document_id: str | None
    id: str | None
    recorded_at: datetime | None


# A separate, process-local rehearsal store is never consulted during live retrieval.
rehearsal: dict[str, Fact] = {}


def _read_fact(row: Any, document: str, tag: str) -> Fact | None:
    """Reject conflicting provenance. Some legacy adapters omit optional attributes."""
    doc = getattr(row, "document_id", None)
    tags = getattr(row, "tags", None)
    if hasattr(row, "document_id") and doc != document:
        return None
    if tags is not None and tag not in tags:
        return None
    if any(t.startswith("training-lane:") and t != tag for t in tags or ()):
        return None
    if not row.text:
        return None
    meta = getattr(row, "metadata", None) or {}
    recorded = meta.get("recorded_at") or getattr(row, "mentioned_at", None)
    try:
        date = datetime.fromisoformat(recorded) if recorded else None
    except (ValueError, TypeError):
        date = None
    return Fact(redact_secrets(row.text)[0], doc, getattr(row, "id", None), date)


def _source_facts(response: Any, document: str, tag: str) -> list[Fact]:
    """Follow consolidated observations to their original, document-backed facts."""
    sources = getattr(response, "source_facts", None) or {}
    unique: dict[str, Fact] = {}
    for row in response.results or []:
        if getattr(row, "type", None) == "observation":
            # A truncated source map cannot prove a missing reference. Skip it.
            candidates = [
                sources[key] for key in row.source_fact_ids or ()
                if key in sources and sources[key].id == key
            ]
        else:
            candidates = [row]
        for candidate in candidates:
            fact = _read_fact(candidate, document, tag)
            if fact:
                unique.setdefault(fact.id or fact.text, fact)
    return list(unique.values())


# Never forward a free-form recommendation from the bank into a filing decision.
# Only identified evidence gaps map to pre-reviewed requests, even for an expired claim.
GAP = re.compile(
    r"\b(missing|insufficient|unclear|unreadable|illegible|absent|without|no|unredacted|"
    r"unidentified|unnamed|unavailable|undocumented|unsigned|exposed|leaked|lacked|lacks|lack of|"
    r"omitted|failed to|not (?:show\w*|identif\w*|establish\w*|indicate\w*|recorded|named|provided|included|specified))\b",
    re.I,
)
NEGATED = re.compile(
    r"\b(?:not (?:\w+ ){0,2}(?:missing|absent|lacking|omitted|leaked|exposed|un\w+)|"
    r"no (?:longer|missing|issue|problem|error|gap|denial|evidence of|need)|"
    r"never|resolved|corrected|already (?:included|provided|present)|not denied)\b",
    re.I,
)


def _advice(case: Scenario, facts: list[Fact]) -> tuple[Fact, str] | None:
    hits: dict[str, Fact] = {}
    for fact in facts:
        # Hindsight can place the actual denial reason after location and date
        # annotations. Only discard the annotations, never the source explanation.
        text = " | ".join(
            block for block in fact.text.split(" | ")
            if not block.startswith(("When:", "Where:", "Involving:"))
        ).replace("wasn't", "was not").replace("didn't", "did not")
        if NEGATED.search(text):
            continue
        # The missing item and the gap must appear together in the same clause.
        for phrase in re.split(r"[.?!;|]|\b(?:but|however|whereas|although)\b", text, flags=re.I):
            if GAP.search(phrase):
                for denial in case.reasons.values():
                    if re.search(denial.signal, phrase, re.I):
                        hits.setdefault(denial.action, fact)
    if len(hits) != 1:
        return None
    action, fact = next(iter(hits.items()))
    return fact, action


def run_replay(req: Replay, bank: str, client: Any | None) -> ReplayResult:
    start = perf_counter()
    live = client is not None
    case = SCENARIOS[req.scenario_id]
    # Preserve historical DHL identifiers. Other shipments have isolated indexes,
    # even if the user reuses one experiment lane across the four demonstrations.
    scope = req.lane if req.scenario_id == DHL else f"{req.lane}-{req.scenario_id}"
    tag = f"training-lane:{scope}"
    doc = f"training-denial-{scope}"

    def result(**data: Any) -> ReplayResult:
        return ReplayResult(
            source=f"Hindsight · {bank}" if live else "Local rehearsal · no cloud",
            live=live,
            bank=bank if live else None,
            lane=req.lane,
            scenario_id=req.scenario_id,
            baseline=case.baseline,
            contract=case.contract,
            page=case.page,
            clause=case.clause,
            tag=tag,
            observed_at=datetime.now(timezone.utc),
            latency_ms=round((perf_counter() - start) * 1000),
            **data,
        )

    if req.action == "learn":
        denial = case.reasons[req.reason]
        cause = denial.event[0].lower() + denial.event[1:]
        content = f"Synthetic {case.route} lane {req.lane}. Claim A was denied because {cause}"
        recorded = datetime.now(timezone.utc)
        if live:
            # Wait for the write receipt in replay. The next button immediately tests visibility.
            receipt = client.retain(
                bank_id=bank, content=redact_secrets(content)[0], context="synthetic_claim_denial",
                document_id=doc, tags=[tag], retain_async=False, update_mode="replace",
                metadata={"recorded_at": recorded.isoformat(), "scenario_id": req.scenario_id},
            )
            if not receipt.success:
                raise RuntimeError("Memory write rejected")
        else:
            rehearsal[tag] = Fact(content, doc, f"local-{scope}-{req.reason}", recorded)
        return result(document=doc, recorded_at=recorded)

    query = f"{case.route}, lane {req.lane}. What evidence caused claim A to be denied?"
    if live:
        response = client.recall(
            bank_id=bank, query=query, tags=[tag], tags_match="all_strict", budget="low",
            include_source_facts=True, prefer_observations=False,
        )
        facts = _source_facts(response, doc, tag)
    else:
        fact = rehearsal.get(tag)
        facts = [fact] if fact else []
    choice = _advice(case, facts)
    if choice:
        match, action = choice
        return result(
            matched=True, query=query, fact_count=len(facts), fact=match.text,
            fact_id=match.id, document=match.document_id, recorded_at=match.recorded_at, action=action,
        )
    return result(query=query, fact_count=len(facts))
