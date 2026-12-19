# CargoMem

**A $112,000 shipment. Twelve hours to file. What should the warehouse send?**

A screenshot shows a temperature spike. The contract requires the raw logger CSV. On this route, a previous claim failed because the timestamps lacked a UTC offset. CargoMem retrieves that denial from Hindsight and adds one line to the warehouse email.

> Request a timestamp export with the UTC offset.

[Run locally](#run-locally) · [Try the case](#try-the-case) · [4/4 live memory trials](data/memory_fresh.json) · [19/20 offline policy checks](data/benchmark_results.json) · [Engineering story](article.md)

## One shipment. Three histories.

[Open Flight test locally](http://127.0.0.1:8174/#flight) after startup. Ask a reviewer to shuffle the histories and predict which warehouse should receive **no extra request**.

![Flight test with three histories for one Frankfurt to Hyderabad shipment](flight.png)

The test checks three fresh lanes, saves two different synthetic denials and repeats the original queries without a denial reason. One lane should ask for a UTC offset, another for the logger serial, and the untouched lane should return zero facts. Inspect the source IDs or download the full audit. Live mode writes two records to Hindsight per run. Rehearsal stays local.

[Recorded Hindsight run](data/flight.json) · All three checks passed in this one synthetic experiment. Run `python frontend/flight_smoke.py` after building to test the failure case. It inserts a false match on the untouched lane and checks that the score drops to two.

![CargoMem claims desk with shipment, evidence request and memory inspector](claims-desk.png)

## Try the case

Start with **Cold-chain excursion**. Shipments and agreements are fictional. The dollar amount represents exposure. Filing and carrier outcomes are simulated.

1. **Read the request.** [Clause 5.3](data/contracts/dhl_global_forwarding_msa_2026.pdf#page=2) requires the CSV. [Clause 7.2](data/contracts/dhl_global_forwarding_msa_2026.pdf#page=3) gives 72 hours to file. Sixty have elapsed.
2. **Change only the history.** Select **Record prior denial**. Choose a missing UTC offset or serial number, then **Save and recheck shipment**. Watch which line appears.
3. **Challenge the result.** Open **View recalled evidence**. Inspect the fact and document ID. **Test another lane** should add nothing. Export the unsent email draft and audit JSON.
4. **Check the file.** Choose **Attach CSV**. Try the missing-field example, then **Use valid sample**. The 41 readings peak at 14.8°C and imply about 90 minutes outside 2–8°C. Confirm trip coverage and device identity before signing.

![The validator estimates 90 minutes outside the specified range from 41 sample readings](trace.png)

[Memory replay](replay.png) · [Claims console](console.png) · [Benchmark](benchmark.png) · [Cloud trace](cloud-result.png)

## Run locally

Use Python 3.11+ and Node.js 22+. Run from the repository root.

```sh
python -m pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
python demo.py
```

Open [CargoMem on port 8174](http://127.0.0.1:8174). The release ZIP includes a built frontend, so skip both npm commands there. Band Desktop was used during development. The app runs independently through FastAPI and React.

| Mode | Setup |
| --- | --- |
| Local rehearsal | Leave keys unset. Replay uses process memory that clears on restart. |
| Live Hindsight | Copy [.env.example](.env.example) to `.env` and set `HINDSIGHT_API_KEY`. Check the source in the memory trace. |
| Optional Groq | Add `GROQ_API_KEY` for model-assisted extraction and drafting on supported cases. Replay works independently. |

Provision a fresh dedicated account once with `python -m backend.memory.seed_hindsight --smoke-test`. Restart after configuration changes. **New lane** isolates an experiment. **Reset demo session** clears local state and preserves cloud records.

## What passed, what failed

### Hindsight memory

The [trial runner](backend/eval/memory_trial.py) checks an empty lane, records one denial, reads immediately, repeats with a new HTTP client in the same process, then checks another lane. Both positive reads require the expected action and a fact ID tied to the written document. Both controls must return no evidence. Service errors count as unavailable.

| Live run | Passed | Finding |
| --- | --- | --- |
| [First attempt](data/memory_trial.json) | 0/4 | Some denials went unmatched. Some correct requests lacked the original document ID. |
| [Read-only recheck](data/memory_recheck.json) | 4/4 | The revised reader followed observations to source facts and preserved denial details after date annotations. This tested later availability. |
| [Fresh writes](data/memory_fresh.json) | 4/4 | New lanes passed all five checks for seal visibility, logger offset, pallet footprint and waiver evidence. |

These are four integration tests with one denial per shipment. Accuracy on unseen claims remains unmeasured.

### Offline filing rules

The [scorer](backend/eval/run_benchmark.py) withholds expected labels during prediction. Filing everything matched **10/20** synthetic labels, evidence checks **17/20**, and evidence plus deadlines **19/20**. These results involve no model calls. The JSON fields `recovered_usd` and `total_recovered_usd` count the face value of correctly approved synthetic claims. No carrier paid these amounts. The legacy field `repeat_mistake_rate_pct` counts false approvals as a share of all cases.

**BM-18 remains disputed.** The [sample tariff](data/contracts/fedex_freight_ltl_tariff_2026.pdf#page=3) requires five business days of packaging retention. That leaves the filing deadline unresolved.

## Reproduce the checks

```sh
python -m pytest backend/tests -q
python -m backend.eval.memory_trial
python -m backend.eval.run_benchmark
```

Leave keys unset for offline testing. With Chrome and Python Playwright installed, run `python frontend/smoke.py` after building the frontend.

- `python -m backend.eval.memory_trial --live --scenario-id scenario-2-dhl-coldchain` writes one synthetic denial to Hindsight.
- `python -m backend.eval.run_benchmark --live` requires both keys and evaluates 60 classifier predictions. Either policy benchmark replaces the local report. Cloud calls may incur charges.

## Where the decision comes from

- [Replay](backend/memory/replay.py) retains a denial in `claims-day30`. Strict lane tags scope recall. A single recognized evidence gap selects a reviewed request. Ambiguous evidence adds nothing.
- [Claim review](backend/agents/workflow.py) searches `carrier-contracts-kb`, recalls experience and requests structured reflection. Local checks can block filing. The stateless comparison outcome is scripted. `claims-day1` is reserved for cold starts.
- [CSV parsing](backend/agents/logger_csv.py) checks timestamps, serial consistency and 15-minute spacing. The final reading contributes to the peak alone.
- **Review & sign** checks packet identity, eligibility and duplicate signatures. No carrier receives a claim.

[Research notes](RESEARCH.md) connect [Hindsight’s architecture](https://arxiv.org/abs/2512.12818) and [LongMemEval’s abstention tests](https://arxiv.org/abs/2410.10813) to the evidence trace and empty-lane control.

Use synthetic data on loopback only. Cloud services receive selected text. The app lacks authentication, tenant isolation and device verification. A shadow pilot should track repeat warehouse contacts, time to complete evidence and unnecessary holds.
