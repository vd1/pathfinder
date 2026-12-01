# Pathfinder's deployment language: implementation review for Vincent

Review of [A description language for Pathfinder deployments](pipeline-language.tex), 1 December 2026.

The notation succeeds at its first job: a reader can see why qaf is nested, why proofTree is sparse, and why statarb has feedback. The obstacle to implementing it is not primarily the lack of a grammar. Two careful readers can infer different work from the same description: they can run a scan twice instead of once, join different papers to the same use case, or rank papers where the author meant to rank pairs.

I would keep the short reader's notation. **If a choice changes what gets assessed, what a score is a score of, or where a person decides, make it visible in the description.** Policy can settle how an operation is performed. The run record can say what actually happened.

## Where implementations would diverge

1. **Declarations versus actions.** In [nested qaf](pipeline-language.tex#L545), `Sel1` comes `from cut(scan(G1, Fit))`; later the pipeline says `scan(G1, Fit); cut by hand`. Is the first expression a description of the second, a request to execute it, or a reusable computation? The same issue recurs with `Notes`. Give each operation that performs work one home. Declare the type and reading of `Sel1` with the corpora; bind `Sel1` exactly once in the pipeline. A second scan or a second human decision should require a second instruction.

2. **What constitutes an edge.** In [the second and third qaf scans](pipeline-language.tex#L554), `G2 = join(Sel1, F) on use case` is intelligible, but `F` is a corpus of papers, not paper–use-case associations. `table(U, F)` may produce exactly those associations, but it has no named output. `G3` similarly needs a primitive–Zoo association. Name the relation that warrants each join. If one finance paper bears on two use cases, keep one paper and two associations. Also say whether an edge used as a vertex identifies its endpoints or *that particular assessment* of its endpoints. Its `read as` includes the connexion, so rescoring the same pair can change the downstream input.

3. **The unit of assessment.** The [pair, row and context discussion](pipeline-language.tex#L717) describes three modes of one scan. But pair returns a score per edge; row returns only edges worth reporting; context returns a score per **paper** and names no card. Put the subject and coverage of the assessment in the text; leave batching to policy. “Score each paper using the cards as context” and “select cards for each paper” are different instructions. For row scans, distinguish an unreported edge from a low score and from a failed assessment. Otherwise thresholds, rankings and coverage reports have no common meaning.

4. **Names, types and scope.** Questions use `(Q, P)` as though the sides are named corpora, `(paper)` as though they are item types, and `(item)` where the declared type is `news item`. [Canon](pipeline-language.tex#L330) imports a graph and refers to `Q` and `P` without local declarations. The [opening model](pipeline-language.tex#L86) says two corpora and a graph, although [qsens](pipeline-language.tex#L618) needs neither a second side nor a graph. Distinguish a corpus, its item type, and the role an item plays in a question. Say what an import brings into scope. Give unary assessment first-class status. For `pairs(Z)`, say whether the question must be symmetric or how two papers acquire distinct roles.

5. **Growth and time.** A corpus is [frozen without `grows by`](pipeline-language.tex#L127), yet the [10×10 pilot](pipeline-language.tex#L355) does `P += accepted papers` and the [first qaf pilot](pipeline-language.tex#L518) does `A += gaps`. Say whether `grows by` permits an update or performs it, and when updates become visible. Distinguish extending a run from forking an experiment. In [statarb](pipeline-language.tex#L405), a new card makes scores stale: does `top(Queue, 5)` compare stale scores with fresh ones, and can yesterday's winner win again? The [engine already tracks context and rescan history](../pathfinder/scan.py#L8); it cannot infer the deployment's eligibility rule. A loop budget limits cost but does not say whether to stop on no new nominations, wait for tomorrow, or reconsider the same six pairs.

6. **Selections, verdicts and counts.** In [10×10](pipeline-language.tex#L365), `cut above 1,500 -> 14; research(14, web search)` mixes a rule, an observed count and the next step's input. Elsewhere `->` means possible verdicts, a next action, or an output binding. Bind the selected **set** and pass it to research. A rerun selecting 13 should research 13 without editing the description. Put historical counts in a run annotation. Name the score or rubric a cut uses; keep tie-breaking in policy. Research could have a common result envelope (subject, question actually answered, note, scheme-specific verdict) without pretending that `WIN`, `DRAFT` and a blind rating share a scale.

7. **A cut is not the engine's admission shortlist.** The [current selector](../pathfinder/select.py#L46) applies a greedy cap to both endpoints. That is neither `top k per U` nor the maximum-total-score rule described by `cut matching`. The engine can also retain an already-started thread when rebuilding a shortlist. Suppose a pair falls below threshold after rescoring but its investigation is underway: does it become a vertex of `G2`? I would define `Sel1` as the recorded result of the stated cut. Continuing an admitted investigation is a separate campaign decision. Otherwise identical scores and identical cut decisions can yield different downstream graphs merely because one campaign started research earlier.

## What “the same work” should mean

**Resume** continues unfinished work without repeating completed effects. **Replay** follows recorded inputs and decisions, including human cuts. A **fresh run** applies the same design again and may produce different model answers or human choices. All three are useful; they are different promises.

The [engine note](pathfinder-engine.tex#L1319) already distinguishes resuming a thread from making another independent attempt. It also [points out](pathfinder-engine.tex#L1329) that a digest cannot recover an overwritten artifact. The deployment language needs to extend those ideas across campaigns and human steps. A manual cut should identify the candidate snapshot the person saw and the members selected. Applying that decision to a changed pool is a new choice, not replay.

## If agents will write it

- **Give agents a small executable core and an explicit way to call extensions.** `collect`, `table`, `verify` and `release` can stay readable verbs. An executable use should resolve to an operation with named inputs, output type and effects. A stated output format does not settle what sources an agent may consult or whether it may publish. A sketch can contain an unresolved verb; an executable deployment should report it before doing work.
- **Separate an author's proposal from an operator's authority.** The [goal](pipeline-language.tex#L76) says agents cannot remove gates or budgets, yet the [proposed file](pipeline-language.tex#L809) contains both pipeline and policy. The issue is who controls each part, not how many files there are. An agent can request a smaller budget or an extra review; the runner should obtain ceilings, required approvals and permitted destinations from operator-controlled policy. Privacy should follow selection and context as well as copied text: qaf's observation that even the *choice of public papers* can reveal a private shortlist is an excellent test case.
- **Let authors check meaning before execution.** More useful than “valid syntax” would be a plan that says: “924 first-stage assessments; one human decision; second-stage size unknown until paper–use-case associations exist; downstream outputs private.” A diagnostic such as “`G3` needs a primitive–Zoo relation; none is declared” lets an agent repair the plan without guessing or spending a model call.

## If humans will read and write it

Keep `pairs(Z)`, `cut top 20`, `cut by hand`, and named one-line questions. Spend extra words where they save readers from reconstructing dataflow. For example, this **illustrative** fragment makes one interpretation of qaf explicit:

```text
score G1 under Fit -> Fits
cut Fits by hand -> Sel1
collect papers for the use cases in Sel1 -> F
table which papers in F bear on which use cases -> Evidence
join Sel1 to F through Evidence -> G2
```

`Evidence` is the important addition, not the spelling of `join`. A domain reader can now disagree productively: *does collection already establish which paper bears on which use case, or is that a separate judgment made during tabulation?* The fragment exposes the decision without asking the reader to inspect a schema.

Label examples **sketch**, **runnable plan**, or **observed run**. Historical facts such as “14 survived” and “5 accepted” are valuable; they should remain visible without looking like operands or promises. Likewise, a proposed triage, a completed external triage, and an instruction to run triage now deserve visibly different treatment.

## Best next test

Before designing a full grammar, write one tiny, fully worked nested-qaf example. Use two use cases, one paper relevant to both, one rejected fit, and one recorded human cut. Show the members of `Sel1` and `G2`, the text the next scan reads, and what happens when the run resumes immediately after the cut. Two independent implementers should derive the same candidates, inputs and number of human decisions: no second scan of `G1`, no repeated request for the unchanged cut. Then try statarb with one new card arriving between days. That tests the separate, harder question of what changes over time.
