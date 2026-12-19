# CargoMem presenter kit

## Before judges arrive

Open **Claims desk → Cold-chain excursion**. Remove any previously attached CSV. Select **Memory replay → New lane** and return to the claim. Confirm the memory source is Hindsight and the first lookup found no earlier denial. Keep the sample contract, a downloaded example CSV and the saved cloud reports available offline. Use only synthetic data.

## The first 60 seconds

| Time | Action and spoken line |
| --- | --- |
| 0–10 s | Point to the screenshot and clock. “The warehouse has twelve hours left on a $112,000 shipment. A screenshot shows 14.8°C. How long was it out of range? We can’t tell.” |
| 10–20 s | Open the draft. “Our sample contract says to ask for the raw CSV. You can do that with a rule. What else should we ask for while someone still has the device?” |
| 20–32 s | Close the draft and click **Record prior denial**. “You pick what sank the last claim on this route. Missing time zone or missing serial number?” Select the judge’s choice and **Save and recheck shipment**. |
| 32–45 s | Read the added line aloud. “Same shipment, same contract. That one extra request comes from the earlier denial.” Open **View recalled evidence** and show the fact and original document ID. |
| 45–55 s | Close the trace. Click **Test another lane**. “An unrelated route should have no extra request.” Show the control result alongside the changed request. |
| 55–60 s | Click **Email draft**. “That is the first email I want our warehouse to receive. The claim stays on hold until evidence arrives.” |

If indexing takes longer, show the recorded document ID and wait for retrieval. Only describe a successful change after seeing the returned fact. Never describe local rehearsal as a live cloud call.

## Three-minute discussion

### Minute 1 · Can it catch the mistake?

Select **Attach CSV**. Test the missing offset or serial from the chosen denial. Point to the row error. Select **Use valid sample**. The sample has 41 readings, ten hours of coverage, a 14.8°C peak and six consecutive 15-minute intervals outside the sample 2–8°C range. That gives an estimated 90 minutes. The final point contributes no duration.

**Does a passing file prove liability?** No. The operator must verify device identity, full-trip coverage and original records. Show the changed verifier result, then the human sign-off. Dispatch is simulated. The $112,000 is the claim amount, never a measured recovery.

**Can I keep the evidence?** Open the request and download the .eml draft and audit JSON. The latter records the lookup, source references and control result. No email is sent.

### Minute 2 · How do we know memory mattered?

**Could a database do this?** A table can encode these eight responses. Hindsight extracts facts from descriptions of earlier failures and retrieves them for a specified route. Our application maps a recognized evidence gap to a reviewed request. The subsequent lookup receives the shipment and lane without the selected answer. Ambiguous evidence should leave the request unchanged.

**What broke?** The first four live trials each missed at least one check. Some facts had lost their source document IDs in consolidation. Our parser also discarded details after annotations. We followed the underlying facts and preserved evidence-bearing text. Four original lanes passed a read-only recheck, then four fresh cloud trials passed. Each fresh trial tested an empty lane, a write, recall, another client reading the same lane and an unrelated control. This covers one reason per shipment and a new HTTP client in the same process. It does not establish general accuracy.

**Can memory override a deadline?** Open the conflicting memo case. The sample 48-hour limit wins over a 14-day internal claim. A remembered incident can add an evidence request. It has no authority to grant an extension.

### Minute 3 · Will it matter at work?

**What does 19/20 mean?** The offline filing rules matched 19 synthetic labels. BM-18 expects a filing block after 160 hours. The agreement specifies five business days of packaging retention. The team needs a separate filing clause to justify that label. Keep this disagreement visible. These results cannot establish model accuracy or revenue recovered.

**How would you pilot it?** Run in shadow mode alongside a claims supervisor. Compare second warehouse contacts per claim, minutes to a complete packet and unnecessary holds. Track which extra requests reviewers reject. Require reviewer approval for every dispatch.

**What if the connection fails?** Show the recorded cloud trial and replay the synthetic case locally. Identify both modes. Report Groq only when the review actually used it.

## LinkedIn draft

A temperature log arrived without a time zone.
What if the next warehouse email asked for it upfront?

I tested that idea with CargoMem and Hindsight agent memory.

1. Keep the shipment and contract fixed.
2. Record why an earlier claim failed.
3. Watch one new line appear in the email draft.
4. Try a fresh lane. The extra line should disappear.

Our first cloud tests exposed a source-tracing bug. We fixed it and checked four fresh cases. Now a reviewer can inspect the fact behind the request.

What detail do you always end up requesting twice?

https://github.com/aadityaa0523/cargomem

#Hindsight #AgentMemory #AIAgents

## Submission checklist

- [ ] Confirm each participant has downloaded and used [Band AI Desktop](https://www.band.ai/) as required in the problem statement. Describe the actual task completed. A workflow inspired by Band alone does not demonstrate desktop use.
- [ ] Verify Hindsight live access. Prepare a live judge demo, documented GitHub repository and clear explanation of retain, recall and reflection. Check the published repository and assets while signed out.
- [ ] Each member publishes their own English article and LinkedIn post. This kit contains one author’s draft. Keep event references and the forbidden event term out of both, including hashtags. Tag Code.in when publishing both.
- [ ] Preserve the article visuals and the three required links to [Hindsight GitHub](https://github.com/vectorize-io/hindsight), [Hindsight documentation](https://hindsight.vectorize.io/) and [Vectorize agent memory](https://vectorize.io/what-is-agent-memory).
- [ ] Include the project GitHub URL in each main social post. Add the public article URL and https://github.com/vectorize-io/hindsight in the first comment. Share the article as a Reddit link post in one permitted community from the guide, subject to its rules.
- [ ] Upload one public 2–5 minute team video on YouTube with a thumbnail. Use at least 1080p screen recording with English voiceover, a brief introduction, the initial problem, a live retain/recall interaction and a takeaway. A talking head is optional.
- [ ] Collect public URLs for the repository, video and every member’s article, LinkedIn post and Reddit link. Verify the organizer’s submission form, including any additional instructions.
