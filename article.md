# How Hindsight changed one line in a freight claim

A warehouse sends a temperature log with 41 readings and a peak of 14.8°C. You open the file, look at the timestamps and realize you need to call the warehouse again.

Which time zone did the logger use?

That second call became my test for [agent memory](https://vectorize.io/what-is-agent-memory). If a claim failed last month because nobody could line up temperature readings with the custody record, I want the next person on the desk to ask for the UTC offset in the first email.

I built CargoMem around that moment. It’s a freight claims console with a small experiment inside it. I can keep a shipment fixed, change what the system knows about an earlier denial and inspect exactly what changed in the request to the warehouse.

## Twelve hours left on the clock

In one of our synthetic cases, a shipment of refrigerated goods has arrived in Hyderabad from Frankfurt. The operator has a commercial invoice, a note about condensation on the thermal blanket and a screenshot showing a temperature spike. The claim is valued at $112,000. Sixty hours have passed since delivery.

The fictional agreement gives the operator 72 hours to file. Clause 5.3 on page two requires the original, continuous logger CSV. The screenshot helps explain why the operator is worried. It leaves open how long the shipment was outside the target range and which handoff was closest to the spike.

![CargoMem reviewing the cold-chain shipment](console.png)

I could write a rule to ask for the CSV. In fact, we did. That makes the next question much easier to answer. What does remembering an earlier claim actually contribute?

## A test you can run by reading an email

Start with a fresh lane. The request asks for the raw CSV. Now record an earlier denial for a missing UTC offset, then review the same shipment again. The request should gain one line.

> Request a timestamp export with the UTC offset.

Choose a different reason on a second lane. If the earlier shipment failed because the device serial number was missing, I expect a request to match the logger to the manifest. A time-zone reminder would be a mistake in that experiment.

The operator can download the draft as an unsent `.eml` file. That turned out to be a useful design constraint. I had to decide exactly which words someone would be willing to put in front of a colleague. A paragraph about the system’s confidence would be easy to generate and awkward to email.

## Keep the answer out of the read request

The React client submits a denial reason when the operator records the earlier claim. On review it supplies a shipment identifier, a lane identifier and the operation. The FastAPI service discards any reason a legacy client includes on a read.

Each experiment gets a stable document ID within its lane. The current implementation writes a description of what went wrong to [Hindsight](https://github.com/vectorize-io/hindsight). The suggested next step stays in application code.

There are two sources of authority in the wider console. We keep the sample agreements in `carrier-contracts-kb` and the operational history in `claims-day30`. When a reviewer opens an evidence request, they can follow the contract link to the relevant PDF page. The separate history lookup answers a narrower question. What caused a previous claim on this lane to fail?

```python
receipt = client.retain(
    bank_id=bank, content=redact_secrets(content)[0], context="synthetic_claim_denial",
    document_id=doc, tags=[tag], retain_async=False, update_mode="replace",
    metadata={"recorded_at": recorded.isoformat(), "scenario_id": req.scenario_id},
)
```

We wait for the write receipt here because the operator can immediately repeat the review. A receipt tells me the write succeeded. I still need a separate read to establish that the right fact is available.

In an earlier cloud run, the first lookup returned no matching lesson. We saved the denial under `training-denial-7ea0b4a55eb5`. The next lookup returned a fact about the missing UTC offset, and the additional request appeared.

![Recorded output from the Hindsight cloud test](cloud-result.png)

That example is one observed interaction. It left me with a harder question. Would I trust the same advice if the system couldn’t show which document it came from?

## A plausible answer can lose its source

The [Hindsight paper](https://arxiv.org/abs/2512.12818) distinguishes observed facts and experiences from information synthesized across them. That distinction matters when a reviewer asks to see the original record. A summary can convey the right idea while leaving out the identifier needed to trace it back to a specific denial.

The [Hindsight documentation](https://hindsight.vectorize.io/) helped me think about the retrieval boundary. Here is the read in the replay service.

```python
response = client.recall(
    bank_id=bank, query=query, tags=[tag], tags_match="all_strict", budget="low",
    include_source_facts=True, prefer_observations=False,
)
facts = _source_facts(response, doc, tag)
```

If recall returns a consolidated observation, we follow its source references. The service checks the document and lane information on the underlying facts. The evaluator requires a fact ID and a document ID matching the original write. It permits different fact IDs on successive calls. Two extractions from the same document can both support the same request.

The next step is deliberately narrow. We look for a missing item and a relevant term in the same clause. A mention of a serial number by itself is insufficient. We filter common negations and add advice only when the evidence maps to exactly one supported action.

This is still a language heuristic. An unfamiliar paraphrase can leave a useful lesson undiscovered. We expose the returned evidence and the request together so the operator can inspect that mapping.

## What should happen when memory is empty?

[LongMemEval](https://arxiv.org/abs/2410.10813) treats abstention as a distinct ability. I borrowed that idea for a negative control. Immediately after retrieving the denial, ask the same question on a fresh lane. The extra line should disappear. The contractual CSV requirement should survive.

Our trial script tests that sequence through the HTTP endpoint. It also repeats the original read with a new client in the same process. A service failure gets its own status. Treating a timeout as an empty lookup would let an outage pass the isolation check.

To reproduce the logic locally, run `python -m backend.eval.memory_trial --scenario-id scenario-2-dhl-coldchain`. The default uses process memory. Adding `--live` with a configured Hindsight key writes one synthetic denial to the bank. The JSON report keeps the query, document ID, fact ID, suggested action and elapsed time together. I can revisit a saved lane later without recording another denial.

We use the same pattern for a water-damaged pallet, a crushed inverter crate and a late filing with a disputed extension. In the last case, an earlier denial might prompt a supervisor to look for a signed waiver. The informal extension still cannot unlock the blocked packet.

## When the file arrives

I wanted to close the loop on the original email. The operator can upload a CSV to the cold-chain case. The parser checks for explicit time offsets, finite temperatures, consistent device identity and readings exactly fifteen minutes apart. A file with the offset stripped from a timestamp fails with a row number.

There’s a subtle detail in the duration estimate.

```python
intervals = sum(temperature < 2 or temperature > 8 for _, temperature in samples[:-1])
```

We carry each reading forward to the next sample. Forty-one readings give us forty intervals. The last reading counts toward the peak, but assigning it another fifteen minutes would invent time beyond the export. A reviewer still needs to establish that the device belongs to the shipment and that the file covers the trip.

## What I would measure next

Our offline rules matched 19 of 20 synthetic filing labels. The disagreement is worth keeping visible. A requirement to preserve a damaged crate for five business days says how long to keep the evidence. Deriving a 120-hour filing cutoff from it would answer an entirely different question.

That exercise measures agreement with a small set of labels. The console simulates dispatch, and the dollar figure represents the face value of the claim. To measure the value of memory, I would sit with a claims desk and count second requests to the warehouse, time to a complete packet and unnecessary holds.

I’d start by opening yesterday’s sent mail. Which follow-up question could we have asked the first time?
