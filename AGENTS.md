# CargoMem — Project Rules & Architecture Spec

## Goal
Build **CargoMem**, a Multimodal B2B Freight-Damage, Customs & Carrier Dispute Engine for HackwithHyderabad 4.0.
Optimize explicitly for the judging rubric: Innovation (30%), Hindsight Memory (25%), Technical Implementation (20%), UX (15%), Real-World Impact (10%).

## Non-Negotiable Architecture Rules
1. **No generic chatbot UI.** Build a 3-panel Operations Console (Scenario Trigger | Stateless vs. Day-30 Hindsight Split Verdict | Live Hindsight Memory Inspector) plus a Benchmark Tab.
2. **Hindsight Multi-Bank Stack (never treat Hindsight as plain RAG):**
   - `carrier-contracts-kb`: Authoritative Multimodal Knowledge Bank holding carrier SLA/MSA PDFs and packaging specs (exact page/clause citations).
   - `claims-day1`: Empty cold-start memory bank for baseline comparison.
   - `claims-day30`: Pre-seeded 30-day Memory Bank linked to `carrier-contracts-kb`, with `skepticism` and `literalism` disposition traits, custom mission/directives, standing Mental Models, and Memory Defense enabled.
   - Use `recall()` for fast retrieval, `reflect()` with structured `response_schema` + verified `based_on` citations for adjudication, and async `retain()` with stable `document_id`s (never random UUIDs per turn).
3. **Adversarial Multi-Agent Workflow (Band AI Pattern):**
   - `evidence_analyst`: Extracts structured damage/manifest/invoice signals from uploaded photos + JSON/text.
   - `claim_verifier`: Adversarial agent whose job is to SAY NO — checks the draft against `carrier-contracts-kb` and past failed Experiences in `claims-day30`, blocking weak or policy-violating claims.
   - `human_approver`: Explicit UI approval gate before final dispute packet dispatch.
4. **Groq Function-Calling Hardening:**
   - Use Groq (`openai/gpt-oss-120b` for adjudication/drafting, `qwen/qwen3-32b` for fast extraction).
   - Keep tool schemas flat (max 5 tools). Wrap every LLM structured/tool call in strict Pydantic validation with a bounded 2-retry self-healing loop and markdown JSON-fence stripping.
5. **Demo Safety & Reproducibility:**
   - Include an idempotent `backend/memory/seed_hindsight.py` and a 1-click `Reset Demo State` endpoint.
   - Include `backend/eval/run_benchmark.py` running 20–25 realistic claim cases across Stateless Groq, Memory-Only, and Linked Knowledge Bank + Memory, saving real JSON results rendered in the UI Benchmark tab.

## Tech Stack
- Backend: Python 3.11+, FastAPI, Pydantic v2, `hindsight-client`, `groq`, `httpx`
- Frontend: React, TypeScript, Vite, Tailwind CSS, Recharts, Lucide icons
- Never hardcode API keys; always read from `.env`.
