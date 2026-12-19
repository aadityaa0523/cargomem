# Can one denial improve the next warehouse request?

Keep [shipment B](data/scenarios/scenario-2-dhl-coldchain.json) fixed. The operator has a temperature screenshot and twelve hours left on the sample filing clock. The useful outcome is a better first request to the warehouse. An extra line in that request is easy for a reviewer to inspect and dispute.

## 1. Show exactly what changed

The [Hindsight paper](https://arxiv.org/abs/2512.12818) distinguishes experience, facts and beliefs. Carry that distinction into the review. Keep three lines together.

| Source | What the reviewer can check |
| --- | --- |
| Contract | [Clause 5.3, page 2](data/contracts/dhl_global_forwarding_msa_2026.pdf#page=2) requires the raw logger CSV. [Clause 7.2, page 3](data/contracts/dhl_global_forwarding_msa_2026.pdf#page=3) sets the 72-hour window. |
| Prior denial | Display the returned fact for the same lane, including its source identifier when available. |
| Proposed action | Highlight the added request for the UTC offset or logger serial number. Label it as advice from experience. |

The sample contract stays fixed. Let a judge pick the earlier failure. Retain the failure alone so the subsequent review must determine the action. Keep the selected reason out of the review request.

## 2. Give memory a chance to be wrong

[LongMemEval](https://arxiv.org/abs/2410.10813) evaluates updates and abstention alongside recall. [LongMemEval-V2](https://arxiv.org/abs/2605.12493) tests whether a system can gather useful evidence from earlier work, including recurring failure modes. These ideas suggest four checks for the [replay endpoint](backend/main.py).

| Test | Expected behavior |
| --- | --- |
| New lane, no prior denial | Request the CSV alone. |
| Same lane after a denial | Add exactly the request justified by the fact. |
| Different lane after that write | Keep the prior lane’s request out. |
| Corrected reason or contradictory evidence | Use a clearly established correction. Flag unresolved conflicts for review. |

Record the returned fact and the resulting action separately. Count a timeout as unavailable, never as a successful empty lookup. Report cloud and local runs separately. The [offline filing benchmark](backend/eval/run_benchmark.py) measures agreement with synthetic labels. It cannot establish a benefit from Hindsight.

## 3. Make verification cheap

In [five maze studies](https://arxiv.org/abs/2212.06823), explanation difficulty affected whether people followed incorrect AI advice. A [separate study of 199 participants](https://arxiv.org/abs/2102.09692) found that requiring more deliberation reduced overreliance, with a cost to users’ ratings. For CargoMem, link directly to the relevant page and put the time calculation next to the decision. Keep deliberate confirmation for signing.

These are design hypotheses. Test them with claims reviewers by tracking second warehouse contacts, unnecessary holds and time to a complete packet. The fictional claim value measures exposure only.
