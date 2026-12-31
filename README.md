# Cutline | Did the forecast come true?

**260 robots shipped. Were 100 actually sorting parcels at noon?**

Not enough information. Even a second report that 52 were running at Jetty and 64–72 in the North does not get us there. Jetty is *inside* the North.

Cutline is a small, offline Knolo Knowledge Pack for agents that have to judge a numerical claim against changing evidence. It answers a narrower question than fact-checking: **given the reports available at a particular time, what counts are still possible?** It returns concrete examples for both ends of the range or flags a contradiction.

## Try it

Python 3.11+; no models, keys or network needed.

~~~sh
python3 cutline.py
python3 test_cutline.py
~~~

One fictional network, one instant, four evidence cutoffs. The [input](case.json) is synthetic. All times on 2 April 2032, UTC.

| Evidence available by | What's new | Feasible at noon | Verdict |
|---|---|---|---|
| 12:04 | North includes Jetty; South has capacity 50 but no count. | 64–122 | OPEN |
| 12:20 | South reports 36–40. Even 64 + 36 meets the target. | 100–112 | YES |
| 12:30 | A network audit puts the total at 95–98. Both accounts cannot hold. | Empty | CONFLICT |
| 12:40 | South corrects its earlier count to 24–26. The audit now fits. | 95–98 | NO |

At 12:04, both **52 + 12 + 0** and **52 + 20 + 50** fit every admissible report (Jetty + Quay + South). One misses and one clears the threshold. An agent can show why it is abstaining instead of inventing a probability. Replaying 12:20 never uses the 12:40 correction.

## Verify what the agent read

Install only the locked tools with Node 22+ and npm. Installation requires access to npm or a populated cache. After that the replay is local.

~~~sh
npm ci --ignore-scripts --no-fund --no-audit
python3 receipts.py
~~~

This mounts the pinned V5 image with the read-only Knolo MCP server over stdio. Five real searches must each find the intended rule **and its exact text**. It exports new caller-redacted receipts, verifies and cites the fresh and saved sets, checks each object ID, rebuilds the image from the five Markdown files in an isolated home and compares its bytes. It also compares the saved decision trace to a fresh run. A mismatch stops the replay. No personal knowledge folders are used.

[Pin](proof/pin.json) · [Full CLI verify and cite output](proof/outputs.json) · [Decision trace and rule citations](proof/replay.json)

| Rule | MCP search | Portable receipt |
|---|---|---|
| [Clock](skills/clock/SKILL.md) | observation publication | [clock](proof/clock.receipt.json) |
| [Revision](skills/revision/SKILL.md) | corrected versions | [revision](proof/revision.receipt.json) |
| [Scope](skills/scope/SKILL.md) | shipments active deployments | [scope](proof/scope.receipt.json) |
| [Overlap](skills/overlap/SKILL.md) | nested totals | [overlap](proof/overlap.receipt.json) |
| [Decision](skills/decision/SKILL.md) | threshold verdict | [decision](proof/decision.receipt.json) |

To replay a single receipt after installation:

~~~sh
node node_modules/@knolo/cli/bin/knolo.mjs receipt verify proof/scope.receipt.json --pack proof/skills.v5
node node_modules/@knolo/cli/bin/knolo.mjs receipt cite proof/scope.receipt.json --pack proof/skills.v5
~~~

The receipts verify **the rule retrieval**, not the truth of the reports, the implementation or the verdict. The Python evaluator implements the policy independently; it does not ask a model to interpret it.

## Adapt it

Use a new JSON document shaped like [case.json](case.json). Keep the distributed case unchanged to reproduce the original replay.

~~~python
import json
from cutline import replay
with open("my-case.json") as f:
    case = json.load(f)
print(replay(case, case["replays"][-1]))
~~~

- Freeze an inclusive integer threshold, a measure and a target instant. The partition must be exhaustive: each unit belongs to exactly one leaf at the target. Leaf numbers are trusted maximum capacities, not reported counts. Use globally unique node names. This model does not handle arbitrary overlapping sets, unknown populations or cumulative totals.
- Use independent source IDs for independent observations. Revisions within a source replace the previous **whole** report. A withdrawal needs only source, rev, published and kind set to withdrawn. Use timestamps with explicit offsets. Publication at the cutoff counts. The highest visible revision wins, even if it withdraws a report or changes its scope.
- Reports are hard constraints, not noisy estimates. Only the specified measure observed exactly at the target and published at or after it can constrain the snapshot. Every interval is inclusive. Supply trusted, schema-conforming data. The program cannot authenticate inputs or tell whether a site was mislabelled.

**Why the bounds are sharp.** A leaf initially admits every integer from zero to capacity. Independent integer intervals sum to an unbroken integer interval. Intersecting that sum with reports at the parent preserves this property or reveals a contradiction. Induct up the tree. To construct a witness, start every child at its minimum and distribute the remaining count up to its maximum, recursing down to leaves. The test oracle enumerates all 27 leaf allocations of a small network separately, checking 6⁵ report combinations at 8 thresholds (62,208 decisions), including attainable extremes. These are synthetic checks, not a field accuracy claim.

## Provenance

Original synthetic scenario, rules, evaluator, tests and documentation produced and tested with an OpenAI AI agent for the Knolo Open-Source Challenge, Lane 3. No live forecasts, private records or third-party datasets. The format follows the Knolo [pack](https://github.com/HiveForensics-AI/knolo-core/blob/main/docs/guides/pack-share-mount.md) and [receipt](https://github.com/HiveForensics-AI/knolo-core/blob/main/docs/guides/receipt-bundle.md) guides. Tool versions: Box 0.1.2, MCP 0.2.4, CLI 6.2.11. See [LICENSE](LICENSE) (Apache-2.0). npm dependencies are not bundled and keep their own licences.
