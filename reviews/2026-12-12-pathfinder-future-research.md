# Review of Pathfinder future research note

## Scope

- Commit: `66aa255df16396e2541778d28592f91634e507a4`
- Tree: `c25036675b9532a92e6da374782c8ce8fc9dc416`
- Document: `notes/pathfinder-future-research.md`
- Review mode: three independent, read-only, fresh-context reviews.
- Each reviewer may inspect cited source files to check material claims.
- No code or verification run is in scope. The note is a planning document.
- Correction commit: `c55231b57053dc91dde1bcf01f7d3e39add9617c`.
- Corrected tree: `35b467962ab61908bcf6021a2358a25f9ba570f9`.
- Delta review of `66aa255..c55231b` is recorded below.

## Research software engineering prompt

> Review commit `66aa255` and tree `c25036675b9532a92e6da374782c8ce8fc9dc416` in `/Users/ww/src/pathfinder` from a research software engineering perspective. Read `AGENTS.md` and `notes/pathfinder-future-research.md`; inspect only cited files needed to check a claim. You are fresh-context and read-only: do not edit, commit, or run model/network calls. Find consequential errors, missing architectural boundaries, impractical sequencing, and claims about reuse or formal verification that the evidence does not support. Distinguish observation, inference, and proposal. For each finding give note line, supporting source path:line, severity, and a concrete correction. Prioritize at most five findings; say what the note gets right. Return under 650 words and a verdict: sound for continued planning, or revise before relying on it.

## Researcher-user prompt

> Review commit `66aa255` and tree `c25036675b9532a92e6da374782c8ce8fc9dc416` in `/Users/ww/src/pathfinder` as a scientist in a new research group considering Pathfinder. Read `AGENTS.md` and `notes/pathfinder-future-research.md`; inspect only directly relevant README or language-sketch sections. You are fresh-context and read-only: do not edit, commit, or run model/network calls. Test whether the intended first run, bundled workflows, corpora, model/subscription choices, human decisions, outputs, and trust claims are understandable and useful. Identify missing decisions or misleading expectations a researcher would encounter. For each finding give note line, evidence path:line where available, severity, and a concrete correction or question. Prioritize at most five findings; say what is promising. Return under 650 words and a verdict: sound for continued planning, or revise before relying on it.

## Adversarial prompt

> Review commit `66aa255` and tree `c25036675b9532a92e6da374782c8ce8fc9dc416` in `/Users/ww/src/pathfinder` adversarially. Read `AGENTS.md` and `notes/pathfinder-future-research.md`; inspect only cited source files needed to substantiate an attack or contradiction. You are fresh-context and read-only: do not edit, commit, or run model/network calls. Try to break the proposed authority, context isolation, provenance, replay, multi-model independence, ledger, and shared-practice claims. Look for ways a plausible implementation could satisfy the words while defeating the researcher's goal. Do not demand evidence the system cannot obtain; identify the actual boundary or residual risk. For each finding give note line, supporting source path:line, severity, and a concrete correction. Prioritize at most five findings; include strengths. Return under 650 words and a verdict: sound for continued planning, or revise before relying on it.

## Reports and dispositions

### Research software engineering report

> **Verdict: revise before relying on it.** Commit `66aa255` has the requested tree. Findings are based on read-only inspection; no model, network, or test calls were made.
>
> 1. **High — branch independence is overstated.** The note presents composable branches as an option for independent work (`notes/pathfinder-future-research.md:284`). Branches have separate thread directories but share a campaign root (`pathfinder/composable.py:10`); Codex dispatch grants workspace read access and adds shared caches (`pathfinder/transport.py:197`). Separate outputs do not establish blind assessment. Describe the present branches as separate output lanes; require enforced branch read scopes and an isolation test before claiming independence.
> 2. **High — proposed readiness invariant contradicts execution.** The note asks a TLA+ model to check that the runner never closes a round on stale readiness (`notes/pathfinder-future-research.md:315`). The note acknowledges advancement when calls run out (`:265`), and research proceeds to consolidation while recording that peers did not all declare ready (`pathfinder/research.py:213`). Model allowance exhaustion as an explicit incomplete-readiness transition. Reserve the invariant for rounds reported as fully ready.
> 3. **Medium — bring-your-own corpus planning omits path containment.** The note proposes supplied corpora and optional full-text paths (`notes/pathfinder-future-research.md:232`). Snapshot validation checks required text fields, while full-text loading accepts a record's `text` path without a campaign-root containment check (`pathfinder/corpus.py:118,128`). Absolute paths or `..` can read outside the campaign when full text is enabled. Specify and test canonical path containment before public onboarding.
>
> The note correctly separates observed engine behaviour from proposed language semantics (`:146`), states the limits of provider receipts (`:195`), and limits what a pure Lean proof would establish (`:323`).

### Researcher-user report

> **Verdict: sound for continued planning.** The note distinguishes intended behaviour from observed machinery, especially around provider isolation, shared-ledger independence, and replay. It should not be used yet as an onboarding or product promise.
>
> 1. **High — first workflow and scientific deliverable are undefined.** Note `notes/pathfinder-future-research.md:28-30,439-441` leaves both open. Current README quick start goes from scan to research, paper and release (`README.md:50-67`), which implies a large paper pipeline. Choose one small bundled research question, expected output artifact, review rubric, and a success example before promising a useful first run.
> 2. **Medium — model-free first run risks implying scientific validation.** Note `:239-245` proposes a dry run; README states stub gives deterministic replies and real builds for contract tests (`README.md:1192-1193`) while example campaign defaults to Claude per note. Label the stub result as setup validation, show exact separate-campaign command/config, and specify the first live run and its resource limit. Repository-root quick start targets reference campaign (`README.md:70-72`).
> 3. **Medium — broad corpus promise exceeds stated input path.** Note `:8-12,65-68,232-238` invites fields and knowledge units beyond papers, while current supplied input is Q/P JSONL paper records with id, title, abstract and optional text (`README.md:1325-1330`). Decide whether the first bundled workflow is paper-only; if broader, define unit schema, text provenance, duplicate/version handling, and sample corpora before researchers prepare inputs.
> 4. **Medium — subscription and local model choices lack a usable capability contract.** Note `:41-57,180-202,434-438` correctly says routes differ, but does not name which bundled workflow functions require tool access, file isolation, long context, structured output, or usage counters. Supply a per-route compatibility table and a preflight result that explains degraded or unsupported stages. This matters to a group that has CLI subscriptions but no API budget.
> 5. **Medium — human decision and trust surface is underspecified.** Note `:32-35,59-63,410-427` calls for recorded choices and distinguishes receipts from proof. For the first workflow, state each human gate's input, possible choices, authority, output record, and resume behaviour. State what the exported result can substantiate so an operator does not mistake consensus or a receipt for scientific verification.
>
> Promising: explicit campaign boundary (`:223-245`), candid ledger caveat (`:254-309`), and a small nested-qaf semantics trial (`:429-444`) make this a credible planning basis.

### Adversarial report

> **Verdict: revise before relying on it for independence, provenance, or formal-invariant planning.** Commit `66aa255` has the requested tree `c25036675b9532a92e6da374782c8ce8fc9dc416`.
>
> 1. **High — run identity misses material inputs.** Note `notes/pathfinder-future-research.md:412-420` calls the provenance record a strong foundation for tracing a campaign. It hashes Q/P JSONL, but `pathfinder/corpus.py:128` reads full text from paths named inside those records, while `pathfinder/provenance.py:118` hashes only the JSONL bytes. Changing a full-text file can leave the execution identity unchanged. Inventory and hash every resolved input actually read, or explicitly limit the identity claim to declared snapshots and record an input-coverage gap.
> 2. **Medium — independent branches share a writable evidence pool.** Note `:284-292` treats composable branches as the available independent path. Their thread directories differ, but `pathfinder/composable.py:12` says they share the campaign root, and `pathfinder/transport.py:208` grants agents the shared source cache. `pathfinder/library.py:8` makes newly fetched sources available to everyone. Branch findings are separated; source discovery can still influence another branch before joining. Specify independence by axis. For blind corroboration, freeze a common input bundle and isolate writable caches until branch handoff.
> 3. **Medium — proposed readiness invariant conflicts with deliberate exhaustion behaviour.** Note `:317-321` proposes checking that the runner never closes a round on stale readiness. The note itself says exhausted rounds can advance with disagreement visible (`:265-269`); `pathfinder/research.py:206,215` explicitly handles peers who did not declare ready. Model two outcomes: acknowledged closure and allowance-exhausted advancement, with the latter visibly qualified.
> 4. **Low — blind reviews do not imply model diversity.** Note `:211-220` calls paper reviewers separately routed. `pathfinder/paper.py:343` gives each the same paper without prior verdicts, but `:347` starts each on `campaign.model`; distinct routes are optional under `pathfinder/routing.py:64`. State that reviewer context is separate while model diversity requires explicit route validation.
>
> Strengths: the note distinguishes observed code from proposed semantics, acknowledges that receipts cannot prove every agent action, and does not mistake shared-ledger agreement for independent corroboration.

### Dispositions

| Finding | Disposition |
| --- | --- |
| RSE 1 / adversarial 2: branch independence | Fixed in the note: current branches are described as separate output lanes with shared campaign and cache. Blind corroboration is conditional on enforced scopes and frozen inputs. |
| RSE 2 / adversarial 3: readiness | Fixed in the note: the proposed model distinguishes all-ready closure from allowance-exhausted advancement. |
| RSE 3: corpus path containment | Fixed in the note as a required input rule and onboarding check. Implementation remains future work. |
| Researcher 1: first workflow | The note now names the question, bounded example, artifact, rubric, and success example as decisions required before onboarding. The actual choice remains open for this planning discussion. |
| Researcher 2: stub semantics | Fixed in the note: stub is a setup check, followed by a separately bounded live run. Exact commands await the first bundled workflow. |
| Researcher 3: corpus scope | The note now allows a paper-only first workflow and names duplicate/version/source rules as open design work. |
| Researcher 4: route capabilities | Accepted as a next design artifact: a per-route capability table and preflight for the chosen workflow. Add to the note before treating it as a product plan. |
| Researcher 5: human gates and trust | Accepted as a next design artifact: gate contract and exported-result evidence statement for the chosen workflow. Add to the note before treating it as a product plan. |
| Adversarial 1: referenced full text outside run identity | Fixed in the note: scope of current hashes is stated, and referenced file bytes are named as an input-coverage gap. |
| Adversarial 4: reviewer model diversity | Fixed in the note: per-reviewer model routes are optional; distinct models require explicit routing. |

No finding was rejected. The corrected note remains a planning document and
does not claim these future checks or implementations already exist.

## Delta review

Each original reviewer inspected `66aa255..c55231b` against corrected tree
`35b467962ab61908bcf6021a2358a25f9ba570f9`. The brief asked whether
their findings were addressed and whether the delta introduced a new
consequential claim. They remained read-only and ran no model or network call.

### Delta prompts

> **Research software engineering:** Read-only delta review. Compare `66aa255..c55231b` for `notes/pathfinder-future-research.md` (new tree `35b467962ab61908bcf6021a2358a25f9ba570f9`). Check your three findings: branch isolation, allowance-exhausted readiness, and full-text path containment. Are the note's corrections accurate and sufficient for a planning document? Flag any new consequential claim introduced by the delta. Do not edit or run model/network calls. Return <=250 words with verdict.

> **Researcher-user:** Read-only delta review. Compare `66aa255..c55231b` for `notes/pathfinder-future-research.md` (new tree `35b467962ab61908bcf6021a2358a25f9ba570f9`). Check disposition of your five planning findings: first workflow, stub, corpus scope, route compatibility, human gates/trust. Are open decisions honestly marked and now clear enough for continued planning? Flag any new consequential claim introduced by the delta. Do not edit or run model/network calls. Return <=250 words with verdict.

> **Adversarial:** Read-only delta review. Compare `66aa255..c55231b` for `notes/pathfinder-future-research.md` (new tree `35b467962ab61908bcf6021a2358a25f9ba570f9`). Check your four findings: referenced full-text provenance, branch independence, readiness semantics, and reviewer model diversity. Are the corrections accurate and sufficient for a planning document? Flag any new consequential weakness introduced by the delta. Do not edit or run model/network calls. Return <=250 words with verdict.

### Research software engineering delta report

> **Verdict: sound for continued planning.** The revision addresses all three findings: it labels composable branches as separate output lanes pending enforced read scopes, distinguishes fully ready closure from allowance exhausted advancement, and identifies both full-text path containment and missing content digests.
>
> The new claims about paper review and run records are supported by the cited code. One nuance remains: paper-review prompts omit earlier decisions, but reviewer tools may still read shared workspace files. The note does not claim enforced reviewer blindness, so this is not a blocking finding.

### Researcher-user delta report

> **Verdict: sound for continued planning.** The revision clearly marks all five researcher concerns as open decisions and gives each a concrete next step. Its new claims about full-text paths, run identity, shared branches, and reviewer routing match the cited code. No new blocking claim found.

### Adversarial delta report

> **Verdict: sound for continued planning.** Commit `c55231b` has the requested tree. The delta addresses all four findings accurately: it names the missing full-text digest, limits the branch independence claim, separates ready closure from allowance-exhausted advancement, and distinguishes blind reviewer contexts from optional model diversity.
>
> No new consequential weakness appears. One useful clarification for the later design: “same frozen inputs” can mean a common starting bundle while permitting recorded, branch-private source discovery before the join.

## Final disposition

The reviewed note version is commit `c55231b57053dc91dde1bcf01f7d3e39add9617c`,
tree `35b467962ab61908bcf6021a2358a25f9ba570f9`. All three delta
reviewers judged it sound for continued planning. The first bundled workflow,
route capability contract, human gates, and export evidence statement remain
open design decisions. The reviews did not verify software behaviour or a
scientific result.

## Scientific-purpose addendum

The user clarified the research goal after the three-perspective review:
Pathfinder progressively filters combinations of corpus items toward
falsifiable, triable hypotheses; human researchers check the outputs; some
quantum-computing hypotheses may later be tested in simulation or on
hardware. The note gained `## Scientific purpose and evidence` in commit
`79d8929e8635523c5058be8a0a10e4c099c1e0ab`, tree
`ba300a9f00ef45a45b6b564f932473cf937fa3f9`.

### Focused review prompt

> Read-only focused review of the currently uncommitted new `## Scientific purpose and evidence` section in `/Users/ww/src/pathfinder/notes/pathfinder-future-research.md` (inspect `git diff` or lines near top). User frames Pathfinder as progressively costly filtering of corpus combinations toward falsifiable, triable hypotheses, with human checks and possible simulation/hardware experiments; distinguishes scientific validity from significance. Check that the new section faithfully captures that intent, avoids overstating what one experiment proves, and fits the language sketch. Do not edit, commit, or run model/network calls. Return <=200 words with any concrete correction and verdict. Follow AGENTS.md/Shipshape opening as applicable; planning-only review.

### Focused review report and disposition

> Captain review verdict: The new section faithfully captures progressive, cost-aware narrowing from corpus combinations (including sparse graphs) toward specific triable hypotheses, human review, and possible simulation or hardware trials. It correctly treats a single experimental result as conditional support or challenge, and separates observed effect from scientific significance. One concrete correction: “selection rule ... belong in the run record” blurs the sketch’s description/policy/run-record split. Put the selection rule in the description (or policy for execution details); record the candidate snapshot, applied decision, cost, and intervention in the run record. No other science-framing blocker. Read-only review; no edits or model/network calls.

The note now assigns the selection rule to the workflow, execution details
to policy, and observed candidates, decision, cost, and intervention to the
run record. The reviewer inspected the correction and replied:

> Captain review: Confirmed in the file. This resolves my sole finding: the workflow owns the selection rule, policy its execution details, and the run record the observed decision and evidence.

The new section has one focused review. The original three-perspective
review applies to commit `c55231b`; its findings and dispositions remain
recorded above. No code or scientific result was tested by this addendum.
