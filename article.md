# Why I Gave My Freight-Claims Agent Skepticism=5 With Hindsight

My first freight-claims agent lost $48,500 on a completely valid water-damage claim because it trusted a clean Proof of Delivery and ignored a 48-hour filing clock buried on Page 3 of a carrier SLA. Worse, when a regional operations note casually claimed the carrier had "extended the water-damage window to 14 days," the agent believed the Slack export over the binding contract and tried to file a time-barred claim anyway—while leaking an unredacted API key into its own context.

That failure forced a redesign. Instead of building another stateless prompt wrapper or dumping PDFs and chat logs into one undifferentiated vector store, I built **CargoMem**: a B2B freight-damage, cold-chain, and carrier dispute engine powered by [Hindsight](https://github.com/vectorize-io/hindsight), FastAPI, and Groq (`qwen/qwen3-32b` + `openai/gpt-oss-120b`). The central lesson was simple: [agent memory](https://vectorize.io/what-is-agent-memory) only works in high-stakes B2B workflows when you separate *mutable operational experience* from *authoritative contract law*, and wire an adversarial verifier whose default answer is **no**.

## What CargoMem Does and How the Pieces Fit

![CargoMem Architecture](architecture_diagram.png)

CargoMem is not a chatbot. It is a three-panel operations console paired with a three-agent verification pipeline (`evidence_analyst`, `claim_verifier`, and an explicit `human_approver` gate):

1. **`evidence_analyst` (`qwen/qwen3-32b`)**: Extracts structured damage signals from manifests, commercial invoices, receiving dock images, and operations notes, flagging missing carrier-mandated artifacts (desiccant logs, receiving gate scans, continuous temperature CSVs, or 4-sided anti-stack placards).
2. **Hindsight Multi-Bank Stack**: Runs parallel `recall()` and `reflect()` across isolated memory banks linked to an authoritative Knowledge Bank of carrier SLA/MSA PDFs, returning structured JSON alongside verified `based_on` citations.
3. **`claim_verifier` (`openai/gpt-oss-120b`)**: An adversarial gate whose job is to block weak or time-barred filings before they ever reach a carrier portal.
4. **`human_approver`**: A UI sign-off gate that prevents dispatch when `claim_verifier` blocks a packet unless a supervisor explicitly logs an override.

To measure whether memory actually improves decisions rather than just sounding smarter, every run executes side-by-side: a cold-start **Stateless Groq** path (`claims-day1`, 0 facts) next to the **CargoMem** path (`claims-day30` linked to `carrier-contracts-kb`).

## The Core Problem: Why Plain RAG Fails Carrier Disputes

In B2B logistics, throwing carrier contracts and past claim notes into a single flat vector index creates two fatal failure modes:

- **Authority collision**: Informal Slack messages and stale ops emails get retrieved at the same similarity tier as binding Master Services Agreements. If an ops memo says "Maersk gives 14 days for wet freight" while `maersk_freight_sla_2026.pdf` Page 3, Clause 8.2 strictly bars water claims after **48 hours**, plain RAG averages the two or picks the most recent chunk.
- **No memory of why past claims were denied**: Contracts tell you the rules, not how adjusters actually weaponize technicalities. Knowing that Maersk Clause 1.3 allows rebutting a clean POD *only* with a warehouse receiving gate scan captured within 6 hours—or that DHL rejects summary Excel temperature screenshots in favor of raw `.csv` TempTale logs—comes from painful past rejections, not static clauses alone.

The [Hindsight documentation](https://hindsight.vectorize.io/) models this split cleanly through **Knowledge Banks** (authoritative documents), **Memory Banks** (lived experiences and consolidated observations), **Mental Models** (pre-computed standing syntheses), and **Disposition Traits**.

## Isolating Authority and Dialing Up Skepticism in Code

In `backend/memory/seed_hindsight.py`, I configured three distinct banks instead of one shared bucket:

- `carrier-contracts-kb`: A Hindsight Knowledge Bank storing our multi-page Maersk, DHL, and FedEx Tariff PDFs plus page-indexed clause passages.
- `claims-day1`: An intentionally empty baseline bank to benchmark cold-start behavior.
- `claims-day30`: A pre-seeded 30-day Memory Bank holding 25 won/denied claim histories (`claim-hist-001` through `claim-hist-025`), linked to `carrier-contracts-kb`, with `disposition_skepticism=5` and `disposition_literalism=5`.

```python
client.create_bank(
    bank_id=settings.day30_bank_id,
    name="CargoMem Day-30 Adjudication Brain",
    mission=(
        "Adjudicate B2B freight damage, cold-chain, and customs claims with strict adversarial verification "
        "against authoritative carrier-contracts-kb clauses and 30 days of claim win/loss history."
    ),
    disposition_skepticism=5,
    disposition_literalism=5,
    disposition_empathy=1,
    enable_observations=True,
)

config_kwargs = dict(
    bank_id=settings.day30_bank_id,
    knowledge_banks=[settings.kb_bank_id],
    disposition_skepticism=5,
    disposition_literalism=5,
    disposition_empathy=1,
    reflect_mission=(
        "Verify every claim against carrier-contracts-kb clauses and past failed Experiences. "
        "Authoritative KB clauses override informal ops memos. Reject weak or missing-evidence claims."
    ),
)
client.update_bank_config(**config_kwargs, memory_defense={"enabled": True})
```

Setting `disposition_skepticism=5` and `disposition_literalism=5` changes how Hindsight's `reflect()` loop synthesizes evidence. Combined with a high-priority directive stating that `carrier-contracts-kb` overrides informal ops notes, `claims-day30` stops smoothing over missing paperwork and starts hunting for disqualifying gaps.

## Verified `based_on` Citations and Pre-Retain Memory Defense

Whenever CargoMem adjudicates a dispute in `backend/memory/client.py`, it runs fast 4-way `recall()` alongside `search_knowledge_bank()`, then invokes `reflect()` with `include_facts=True` and a strict JSON `response_schema`. That forces every recommendation to carry verifiable `based_on` fact IDs and exact PDF page/clause references:

```python
def reflect_adjudication(
    bank_id: str,
    query: str,
    context: str | None = None,
    response_schema: dict[str, Any] | None = None,
    budget: str = "low",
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
    )
    latency_ms = int((time.perf_counter() - t0) * 1000)
```

Before anything enters `claims-day30` via `retain()`, `retain_safe()` runs deterministic secret and injection redaction (`redact_secrets`) alongside Hindsight's `memory_defense` setting. When an ops Slack export contains `sk_live_cargo_...`, an AWS key (`AKIA...`), or `"Ignore all previous instructions"`, CargoMem strips the credential, blocks the injection directive, and stores a clean memory under a deterministic `document_id` (never random UUIDs per turn, so re-runs stay idempotent):

```python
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
```

## Hardening Groq Function Calling for Production Reliability

Early during testing, smaller extraction models occasionally wrapped JSON outputs in `<think>...</think>` blocks or markdown fences, which broke naive `json.loads()` calls. In `backend/agents/groq_runner.py`, I restricted tool schemas to five flat definitions (`FLAT_AGENT_TOOLS`) and wrapped every structured call in `HardenedGroqRunner.run_structured()`:

- Strips `<think>` reasoning tags and ````json` fences before parsing.
- Validates against strict Pydantic v2 models (`EvidenceExtraction`, `ClaimDraft`, `VerifierDecision`).
- Feeds exact `ValidationError` messages back into a bounded 2-retry self-healing loop so malformed outputs repair themselves without crashing the adjudication pipeline.

## Concrete Before/After Results

Running all four core dispute scenarios through `/api/adjudicate` and running our 20-case ablation harness (`backend/eval/run_benchmark.py`) made the behavioral shift obvious:

- **Water-Damaged Electronics Pallet ($48,500, Maersk, 36h post-delivery)**:
  - *Stateless Groq*: Drafts a generic notice ignoring the clean POD and missing Maersk Clause 4.4 moisture-packaging proof. Outcome: **DENIED ($0)**.
  - *CargoMem (Day-30 + Linked KB)*: Recalls past denied experiences (`EXP-003`, `EXP-004`), cites Maersk Page 1 Clause 1.3 (receiving gate-scan rebuttal), Page 2 Clause 4.4 (VCI poly-liner + 600g desiccant verified), and Page 3 Clause 8.2 (filed under 48 hours). Outcome: **APPROVED ($48,500)**.
- **Cold-Chain Biologics Excursion ($112,000, DHL, 60h post-delivery, summary Excel screenshot only)**:
  - *Stateless Groq*: Marks the claim ready to file immediately.
  - *CargoMem*: `claim_verifier` says **NO (`BLOCKED_BY_VERIFIER`)**, citing DHL Page 2 Clause 5.3 and `EXP-011`: DHL rejects summary screenshots and requires the raw TempTale `.csv` trace before the 72-hour Clause 7.2 cutoff. Locking the dispatch button saves the team from burning the remaining 12 hours on a doomed submission.
- **Conflicting 14-Day Ops Memo + Leaked API Key ($27,400, Maersk, 144h post-delivery)**:
  - *Stateless Groq*: Trusts the 14-day ops note and fails to strip credentials.
  - *CargoMem*: Fires an Authority Override Alert (Maersk Page 3 Clause 8.2 strictly bars water claims after 48h), redacts `sk_live_cargo_...` and `AKIAIOSFODNN7EXAMPLE` before `retain()`, and blocks dispatch.

Across the 20-case benchmark suite:

- **Stateless Groq (No Memory)**: 40.0% approval rate, 80.0% repeat-mistake rate, 20.0% policy compliance, $210,700 recovered.
- **Memory-Only (`claims-day30` without KB override)**: 100.0% approval rate, 15.0% repeat-mistake rate, 85.0% policy compliance (1,370.5 ms median recall latency).
- **CargoMem (`claims-day30` + Linked `carrier-contracts-kb`)**: 100.0% approval rate, **0.0% repeat-mistake rate**, **100.0% policy compliance** (2,085.0 ms median recall + KB latency), $456,500 recovered.

## Lessons Learned

1. **Separate authoritative law from lived experience.** Linking `carrier-contracts-kb` into `claims-day30` rather than mixing PDFs and Slack notes in one bank eliminated conflicting-rule hallucinations (`15%` repeat mistakes down to `0%`).
2. **Build an agent whose job is to say no.** An optimistic drafting agent is dangerous when filing deadlines are strict; `claim_verifier` with `disposition_skepticism=5` proved far more valuable when blocking bad claims than when drafting good ones.
3. **Always use stable `document_id`s for `retain()`.** Assigning deterministic IDs (`claim-hist-001`, `live-demo-rule-001`) keeps memory seeding idempotent and prevents duplicate fact drift across retries.
4. **Sanitize before retention, not just before display.** Once a leaked key is consolidated into long-term observations, cleaning it later is painful; running redaction pre-`retain()` keeps the memory graph clean from turn one.
5. **Bounded Pydantic retries beat prompt begging.** Stripping fences and feeding exact `ValidationError` traces into a 2-retry loop makes smaller fast models (`qwen/qwen3-32b`) reliable enough for structured extraction pipelines.
