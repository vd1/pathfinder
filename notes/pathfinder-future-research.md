# Pathfinder: future system and repository research

Working note, 12 December 2026. This records the current planning discussion
and questions for a directed audit. It is not an implementation specification.

## Aim and audience

Pathfinder should let a research group run a useful, bundled research workflow
by supplying its corpora, choosing a model route, setting limits, and naming an
output location. Researchers should also be able to inspect and adapt a
workflow. Quantum computing groups are a likely audience, but the underlying
model should support other fields and knowledge units besides papers.

The current repository is a source of working machinery, examples, and
experimental evidence. It mixes engine code, a reference campaign,
experiments, and operator records. A fresh public repository is a plausible
destination for a separated product; this is a planning direction, not a
decision to migrate anything yet.

## Scientific purpose and evidence

Pathfinder is a multi-stage, cost-aware filter over candidate combinations
of knowledge units. A candidate set may begin as a Cartesian product of
corpora, or as a sparse graph when a deployment has a reason to consider
only selected links. Cheap scans narrow it before more expensive research,
review, and possible experimentation. The aim is to spend detailed attention
on promising candidates rather than deeply investigate every combination.
Each filter can also discard a worthwhile candidate, so its coverage,
selection rule, and costs matter. The workflow states the selection rule;
policy settles its execution details. The run record retains the candidate
snapshot, applied decision, cost, and human intervention.

Model judgements of scientific promise are useful screening signals. They
are not mechanically reliable scientific validation. Human researchers
review the resulting claims and decide what warrants further work. A useful
output is a specific, testable hypothesis with its supporting argument,
assumptions, competing explanations, and a feasible way to try it. In
quantum computing, some such trials may be simulations and others may use
quantum hardware. An experimental result can support or challenge the
particular hypothesis under its stated conditions; its reliability depends
on methods, uncertainty, and independent checks. Scientific significance
is a further judgement, distinct from whether the predicted effect was
observed. This distinction is consistent with the National Academies'
account of reproducibility, replicability, and cumulative evidence
([Reproducibility and Replicability in Science](https://www.nationalacademies.org/read/25303/chapter/5)).

The future language should make the sequence visible: candidate generation,
increasingly costly filters, research, human gates, experimental proposals,
and, where a workflow supports it, recorded experimental results. It should
not turn a model's high score, reviewer consensus, or a successful dispatch
receipt into a claim that a scientific result has been established.

## Underlying model

The starting point is `notes/pipeline-language.tex` and its implementation
review in `notes/pipeline-language-review.md`. A description names corpora,
questions, a candidate graph, and a pipeline. It can express sparse and nested
graphs, selections, human decisions, corpus growth, and feedback. A policy
settles execution choices and authority. The runner records what happened.

A bundled workflow is one instance of this model. The first-run experience
should not require a researcher to author the language. The exact first
workflow and its output remain open. Before this becomes an onboarding plan,
choose one question, a bounded input example, the expected result artifact,
a review rubric, and an example of a successful run. The first bundled
workflow may be paper-only even if the language later supports other
knowledge units.

The language needs precise semantics before it can direct execution. In
particular, a description must make clear what gets assessed, what a score is
of, how outputs bind to later inputs, when an operation executes, and when a
human decides. Resume, replay, and a fresh run are different operations.
The implementation review proposes a tiny worked nested-qaf example as an
early test, followed by a growing-corpus example such as statarb.

## Execution and portability

The engine should be independent of a particular model provider or agent
harness. Researchers may use authenticated subscription CLIs, provider APIs,
or local models through a harness such as OpenCode. API access cannot be a
prerequisite. Capabilities may differ, so a workflow should declare what it
needs and a route should be checked against those needs before a run.

Model choice is part of the research design, not only an operational setting.
A workflow may assign different models to creative, evaluative, summarizing,
verification, and editorial roles because they have different strengths. It
may also ask two or more models to do the same assessment independently and
compare or adjudicate their results. A role, a model, a provider, and an
agent harness are separate concepts. The description should make the role
and the intended relationship between parallel assessments visible; policy
can bind each role to an available route. Independent assessments need
the same frozen inputs, enforced separate read and write scopes, distinct
outputs, and distinct receipts. They may still share model-family errors.
The workflow must state how their
results are combined, whether by a rule, another agent, or a human choice;
agreement alone should not silently become a scientific verdict.

Each agent dispatch needs controlled inputs, tools, and write scope. The
runner should retain evidence produced by the actual backend, including
failures and interrupted work. A routing decision or constructed receipt is
not evidence that a backend ran. Human choices, prompt and input revisions,
budgets, and outputs also need durable run records.

Corpus acquisition is an open boundary. A stable input format could permit
researchers to bring their own corpora, with optional acquisition adapters
for common sources. Collection and preparation may themselves be workflow
steps where the question and provenance matter. A supplied record's full-text
path needs an explicit containment rule and a content digest before it can be
treated as a portable, recorded input. The first workflow also needs a
decision about duplicate IDs, revised items, and the sources a result may
cite.

## Development method

Keep three concerns distinct:

1. The workflow language specifies research work.
2. The runner enforces context, authority, and execution rules.
3. The development method governs how Pathfinder is built and reviewed.

Shipshape is a possible development method, not a required part of a
researcher's workflow. `../agent-skills` and `../trading` offer another set
of practices: short repository handoffs, bounded subagent tasks, protected
correctness files, and independent fresh-context review tied to a tree.
Trading also uses reviewed milestone specifications, executable Lean
transitions, TLA+ models of failure schedules, and integration tests of real
boundaries. Those techniques should be applied in proportion to Pathfinder's
risks rather than copied as a complete process.

Practices common to Pathfinder, trading, ship, and later projects should
have one maintained source and explicit project installations. The shared
source can improve once, while each project adopts a reviewed version at
its own pace. Project-specific facts and authority, such as ship hardware
limits or Pathfinder provider and campaign policy, stay with the project.
Shipshape, `../agent-skills`, and PCE demonstrate different reusable layers:
a development method, portable development practices, and a document
composition capability. A project may use more than one layer, but their
commit, review, and outbound rules must have clear precedence.

One such shared practice should counter agents' tendency to preserve every
implemented behaviour. In an experimental project, existing code is not by
itself a compatibility promise. A development agent should identify actual
external users, deployed workflows, published interfaces, and valuable
stored data before treating a change as constrained. When none depends on an
old interface, improve the design, update its callers and tests, and remove
the old path. A compatibility shim needs a named consumer, purpose, and
removal condition; an obsolete test is not evidence that the old behaviour
must survive. Each project should state its current maturity and concrete
obligations in its local development brief. Trading and Pathfinder are at
early stages; ship has accumulated data worth keeping but few external users.
Preserving or migrating that data need not preserve ship's current APIs or
file layout. The compatibility policy should become stricter when real users,
durable formats, or deployments create obligations, and that transition
should be deliberate rather than inferred from the age of the code.

A candidate path is: work through tiny concrete language examples; define a
small typed execution core; model temporal runner behaviour where retries,
human gates, budgets, or concurrency matter; test provider and filesystem
boundaries with real evidence; and review semantic changes independently.
Lean is a candidate for the core or reference semantics. TLA+ is a candidate
for bounded runner models. Neither tool can establish the scientific merit of
a model's answer.

Development subagents should receive small tasks with explicit files,
allowed actions, and a definite question or check. Their fresh context
protects the supervisor's context. Their tasks should be short enough that
the context problem is not merely moved to a subagent. Research agents run
by Pathfinder require stricter, runtime-enforced context and file boundaries.

## Directed audit questions

- Which parts of the current engine already implement the language's graph,
  question, selection, research, and record semantics? Which are fixed to the
  present campaign shape?
- Which provider routes use subscription CLIs, APIs, or local harnesses? What
  capabilities and context boundaries does each actually enforce?
- How are models assigned by role and actor today? Which forms of parallel
  or independent assessment are explicit, and which are only repeated calls?
- What does the shared research ledger contribute to discovery, correction,
  evidence, and control? When should independent branches precede sharing?
- What are the current corpus input and acquisition boundaries? What is
  needed for an independent campaign and a model-free first run?
- Which outputs, receipts, and state transitions support resume, replay,
  comparison, and audit? Where does a test substitute constructed evidence
  for backend-produced evidence?
- What belongs in a public core, optional adapters, bundled workflows, and
  separate example or experiment repositories?
- Which guarantees warrant formal models or proofs, and which need
  integration tests or recorded human judgement?

Audit findings should distinguish observed behaviour from design intent,
name the files or commands supporting each claim, and identify reusable
components, gaps, and open decisions. No code changes are in scope for this
investigation.

## Directed audit, 12 December 2026

Three bounded, read-only subagent investigations examined workflow semantics,
provider boundaries, and the operator path. A separate read of run provenance
and its tests checked the record and replay claims. These are source and
documentation findings. No model call or verification suite was run. The
earlier CLI audit's locked Behave attempt stopped during dependency setup;
scenario verification remains unestablished by this note.

### Workflow semantics

- The scan enumerates a Q x P grid, unordered pairs within one corpus, or a
  declared sparse edge list. Pair scan history and context digests support
  targeted, resumable rescans. These are reusable pieces of the proposed
  graph and scan semantics, within one campaign
  ([scan.py](../pathfinder/scan.py#L182),
  [scan.py](../pathfinder/scan.py#L357),
  [scan.py](../pathfinder/scan.py#L383),
  [scan.py](../pathfinder/scan.py#L413)).
- The current campaign shape is `Q.jsonl` and `P.jsonl`, with pair prompts
  built from their records. Unary questions, set-valued sides, joins, and
  selected assessments as vertices of another graph remain language designs,
  rather than observed engine operations
  ([config.py](../pathfinder/config.py#L116),
  [scan.py](../pathfinder/scan.py#L287),
  [language sketch](pipeline-language.tex)).
- Current selection combines feasibility and gain, optional weights, and a
  greedy endpoint cap. A rebuilt shortlist can retain started threads outside
  the new cut. The proposed language's recorded `keep` result therefore needs
  its own meaning and identity, distinct from operational admission
  ([select.py](../pathfinder/select.py#L46),
  [select.py](../pathfinder/select.py#L61),
  [select.py](../pathfinder/select.py#L108)).
- Research already has selected-pair execution, stages, rounds, verifier
  decisions, and resume paths. The runner consumes one shortlist and drives a
  fixed sequence of research and later stages. It does not execute the
  language's cross-campaign operations or human cuts
  ([runner.py](../pathfinder/runner.py#L107),
  [runner.py](../pathfinder/runner.py#L128),
  [research.py](../pathfinder/research.py#L169)).

### Providers and agent boundaries

- Current routing covers Claude and Codex CLIs, a Codex-compatible API proxy,
  a deterministic stub, and a deployment transport extension. Receipts carry
  backend, model, and route. This establishes several routes, not a common
  provider capability or isolation contract
  ([transport.py](../pathfinder/transport.py#L166),
  [transport.py](../pathfinder/transport.py#L410),
  [transport.py](../pathfinder/transport.py#L741)).
- Codex dispatch uses sandbox settings. Claude dispatch uses CLI isolation and
  tool permissions, with configuration able to relax the defaults. PCE
  assembles role-scoped file content into tool-free prompts. These are
  materially different boundaries; no single filesystem-access guarantee
  follows from choosing a route
  ([transport.py](../pathfinder/transport.py#L174),
  [transport.py](../pathfinder/transport.py#L191),
  [pce.py](../pathfinder/pce.py#L351)).
- The transport journals raw CLI events and records provider-reported usage
  with an explicit completeness classification. A receipt shows the events
  observed by the runner, but does not attest every file read or external
  request made by an agent. A deployment transport extension supplies its
  own result, so its evidence quality depends on that extension
  ([provider_evidence.py](../pathfinder/provider_evidence.py#L48),
  [provider_evidence.py](../pathfinder/provider_evidence.py#L102),
  [transport.py](../pathfinder/transport.py#L487)).
- Model assignment already has a useful partial form: global defaults,
  `scan_model`, per-peer overrides, and stage or actor routes that bind a
  backend and model before dispatch. Receipts retain each call's stage,
  actor, backend, model, and route
  ([config.py](../pathfinder/config.py#L9),
  [routing.py](../pathfinder/routing.py#L40),
  [transport.py](../pathfinder/transport.py#L604),
  [transport.py](../pathfinder/transport.py#L410)).
- Named research peers can run concurrently on different models, but they
  share a ledger and workspace. They are collaborators, not independent
  blind assessors. Paper review supports one to three separately addressable
  reviewers with distinct verdicts and a unanimous acceptance rule. Their
  contexts omit earlier review decisions; model diversity requires explicit
  reviewer routes, because the default is the campaign model. This is a
  specific multiple-review operation, not a general fan-out and join
  operation for any workflow step
  ([research.py](../pathfinder/research.py#L46),
  [research.py](../pathfinder/research.py#L120),
  [paper.py](../pathfinder/paper.py#L300),
  [paper.py](../pathfinder/paper.py#L316),
  [runner.py](../pathfinder/runner.py#L402)).

### Researcher path and repository boundary

- The quick start runs from the current directory; the CLI defaults its root
  to `.`; and the repository root is a committed reference campaign. An
  independent campaign needs its own root and configuration before model
  work. The future public first run should make that boundary explicit
  ([README.md](../README.md#L50),
  [cli.py](../pathfinder/cli.py#L14),
  [config.py](../pathfinder/config.py#L44)).
- Acquisition is a separable entry path: `fetch` fills Q and P JSONL from
  arXiv, while a researcher can supply records with `id`, `title`, and
  `abstract`, plus an optional full-text path. `sources` enriches records
  through a source cache. The current visible acquisition example is arXiv.
  Snapshot validation checks required fields, but `body` currently reads
  the optional `text` path without checking that it stays within the
  campaign. A public bring-your-own-corpus path needs containment and
  resolved-content checks before reading full text
  ([corpus.py](../pathfinder/corpus.py#L87),
  [corpus.py](../pathfinder/corpus.py#L118),
  [corpus.py](../pathfinder/corpus.py#L128),
  [README.md](../README.md#L1328)).
- The model-free stub is a useful first-run mechanism, but the example
  campaign defaults to Claude and the reader must select the stub manually.
  Outputs and run records live under the campaign root. A bundled workflow
  should offer an explicit setup check before live provider dispatch. Stub
  results validate wiring and artifacts, not the scientific result. The
  onboarding example then needs a separate, bounded live run with a stated
  route and resource limit
  ([campaign.example.json](../campaign.example.json),
  [README.md](../README.md#L1192),
  [config.py](../pathfinder/config.py#L31)).
- The wheel carries the runtime package and built-in prompts, while the
  release gate checks pinned sibling deployments. The future product split
  must decide how to retain compatibility tests without requiring private
  sibling checkouts in a standalone public clone
  ([pyproject.toml](../pyproject.toml#L24),
  [deployments.toml](../deployments.toml),
  [README.md](../README.md#L1195)).

### Shared research ledger

Two further bounded, read-only audits examined the ledger as a mechanism and
as a research practice. The current ledger is an attributed, append-only JSONL
conversation with numbered ideas, findings, objections, corrections,
intentions, readiness reports, and reviews. The helper serializes cooperating
appends with a file lock. A later substantive entry makes earlier readiness
stale; a reviewer entry can do so when the runner supplies a review barrier
([ledger.py](../pathfinder/ledger.py#L6),
[ledger.py](../pathfinder/ledger.py#L14),
[ledger.py](../pathfinder/ledger.py#L29),
[ledger.py](../pathfinder/ledger.py#L40)). Readiness is an agent's reported
reading position, not proof of understanding or agreement. If time or calls
run out, a nonempty ledger can still advance with disagreements visible
([research.py](../pathfinder/research.py#L66),
[research.py](../pathfinder/research.py#L206),
[engine note](pathfinder-engine.tex#L1008)).

The prompts make good use of this mechanism: peers are asked to share early,
challenge one another, cite sources and derivations, and preserve unresolved
objections. Consolidation attributes claims to ledger entries, and a verifier
checks the note against the ledger and source material
([peer prompt](../prompts/peer.md),
[consolidate prompt](../prompts/consolidate.md),
[verify prompt](../prompts/verify.md)). The recorded Q1P6 ledger illustrates
the benefit: peers challenged the initial scan connexion and developed a
narrower question rather than merely elaborating its premise
([Q1P6 ledger](../threads/Q1P6/ledger.jsonl)). This is evidence of the
workflow's use, not evidence that its scientific conclusion is correct.

The shared ledger supports cooperative discovery and cross-checking. It does
not make two peers independent corroborators: both see the evolving record
and can anchor on the same early idea. Current composable mode offers
separate branch thread directories, frozen evidence bundles, and a later
joint thread that treats branch results as claims to assess. Branches share
the campaign root and source cache, so these are separate output lanes,
not enforced blind assessments. Scientific corroboration by independent
branches would need frozen common inputs, scoped reads, and separate
writable state until the joint review
([README.md](../README.md#L496),
[composable.py](../pathfinder/composable.py#L10),
[transport.py](../pathfinder/transport.py#L197)). A future workflow should
choose deliberately between early sharing and independent work followed by
comparison. It may use both in sequence. This distinction is consistent with
published multi-model debate work that reports echo-chamber effects; the
study does not establish their frequency in Pathfinder
([NeurIPS 2024 paper](https://proceedings.neurips.cc/paper_files/paper/2024/file/32e07a110c6c6acf1afbf2bf82b614ad-Paper-Conference.pdf)).

The ledger helper checks kind and sequence, not source references, actor
authority, or whether an agent really read the entries it names. Agents are
instructed not to edit the file directly, but this instruction is not itself
a filesystem boundary. A later implementation should decide whether the
ledger remains a lightweight collaboration log, with separately validated
evidence, or becomes a stronger audit object. The first option preserves its
speed and openness; either option needs runtime enforcement of actor identity
and write scope when those guarantees are claimed
([ledger.py](../pathfinder/ledger.py#L20),
[ledger.py](../pathfinder/ledger.py#L29),
[peer prompt](../prompts/peer.md)). Full ledgers remain the review record
when working prompts use projected summaries or references to manage context
([README.md](../README.md#L778)).

The ledger is a candidate first formal slice. A Lean core could define
typed entries, append, read-since, snapshot identity, and readiness as
executable transitions, with proofs that sequence numbers advance, entries
are never changed by an append, reads return a prefix-consistent view, and
readiness becomes stale after the relevant new entry. TLA+ could model two
or more peers interleaving reads, appends, and ready reports with a verifier
review, interruptions, and resume. It should distinguish closure when every
peer has acknowledged the current ledger from allowance-exhausted
advancement with incomplete readiness. It should check that a closure
reported as fully ready has no stale acknowledgements, that committed
entries survive the modeled crash, and that a retried append is handled
according to its declared identity. The model must state whether a retry has
an idempotency key and what counts as a committed append; current JSONL
behaviour should not silently answer those design questions.

If Lean implements the actual ledger core, its pure transition rules can
also be the semantics being proved. File locking, durable writes, process
crashes, and access control remain outside a pure Lean proof and need an
explicit adapter contract plus fault-injection tests. The choice between a
Lean runtime ledger and a reference semantics for another runtime remains
open. Neither route should make free-form scientific text pretend to have
been mechanically verified.

### Shared practices across projects

A bounded, read-only inspection of `../ship` and `../pce` adds two useful
comparisons. Pathfinder and ship already use a separately maintained
Shipshape procedure with thin local entry points and project-specific
`RIGGING.md` values. The generic `../agent-skills` package contains
cross-tool handoffs, bounded delegation, independent review, and protected
correctness files. Trading has adopted these practices with local financial
and formal-verification rules
([ship AGENTS](../../ship/AGENTS.md),
[agent-skills README](../../agent-skills/README.md),
[trading AGENTS](../../trading/AGENTS.md)).

These packages cannot simply be overlaid. The generic handoff permits a
failing WIP commit and directs a push on session exit; Shipshape assigns
local commit custody to Boatswain and outbound decisions to Captain. The
generic review procedure may also duplicate Shipshape's QM and Boatswain
checks. A shared practice should state its goal and a composable interface;
the installed development method should decide custody and approval. We
should choose the method for a future Pathfinder repository rather than
inherit two conflicting complete workflows
([session handoff](../../agent-skills/skills/session-handoff/SKILL.md),
[independent review](../../agent-skills/skills/independent-review/SKILL.md),
[Shipshape](../.agents/skills/shipshape/SKILL.md)).

PCE shows another packaging pattern: canonical role contracts in
`skills-core`, with generated adapters for Claude and OpenCode. Its reusable
contract includes read and write scopes, handoffs, ordered gates, review
independence, contamination checks, and provenance. Its drafts, claim lists,
fact checks, and editorial decisions are document-composition content.
Pathfinder's TeX build, research-ledger inputs, allowances, and continuation
grants are host-specific. Copying a PCE skill's prose without its scoped
dispatch and artifact checks would not reproduce the contract
([PCE README](../../pce/README.md),
[PCE overview](../../pce/skills-core/overview.md),
[PCE adapter generator](../../pce/packaging/sync-adapters.py),
[Pathfinder PCE integration](../pathfinder/pce.py)). The audit also flagged
a possible difference between Pathfinder's configurable critic pass score
and canonical PCE's advisory score. This needs a focused contract comparison
before claiming equivalence
([Pathfinder README](../README.md#L536),
[PCE critic](../../pce/skills-core/critic.md)).

`../agent-skills/install.sh` currently copies skills and records a source
revision in each installation. That supports one maintained source and
explicit adoption; it does not update every project automatically. This is
a useful separation for procedures that can change approval or review
behaviour. The plan should catalogue duplicated practices, choose each
practice's source, and define a small compatibility check for installed
versions before migrating any project
([installer](../../agent-skills/install.sh)). Domain-specific policy,
acceptance cases, prompts, formal statements, and hardware limits stay local.

Shipshape also shows a useful presentation choice: roles have names, voice,
and a little lore. PCE and Pathfinder use role identities in their own ways.
This can make a role's purpose and handoffs easier for a person and an agent
to remember, and gives a shared practice some character. It should be a
small, portable layer on a precise role contract: purpose, authority,
inputs, outputs, and handoff first; voice and lore to make those duties
salient. For Pathfinder, distinct character can cue a speculative researcher,
a sceptical verifier, or a meticulous archivist without making every role
sound the same. Role play does not replace permissions, checks, or independent
review. Evidence that persona prompts improve task accuracy in general is
mixed, so any claimed effect on Pathfinder's work should be evaluated on
its own tasks rather than assumed
([EMNLP 2024](https://aclanthology.org/2024.findings-emnlp.888/),
[EMNLP 2025](https://aclanthology.org/2025.emnlp-main.1364/)).

Role identity also serves the human operator. A memorable character may help
them track who is doing what, but a personal name alone can require them to
memorize a cast. The stable label in a workflow, monitor, receipt, and
handoff should therefore state the job and its current assignment, such as
`Research peer 1: test the proposed connexion`, with a character name as an
optional secondary cue. Model and backend are separate, changeable fields;
neither should be confused with the role's identity. A title and short job
description may supply most of the orientation even where a project chooses
little lore. This is a human-interface design choice to test with users of
the bundled workflows, alongside any effect of persona on agent behaviour.

### Run records and replay

The existing run record hashes the loaded engine, declared deployment
files and extensions, configuration, prompts, styles, Q/P JSONL snapshots,
declared edge lists, and ranking weights. It refuses an unaccepted change
on resume and links each receipt to a run ID. The transport retains raw event
evidence and hashes its journal
([provenance.py](../pathfinder/provenance.py#L110),
[provenance.py](../pathfinder/provenance.py#L172),
[transport.py](../pathfinder/transport.py#L394),
[provider_evidence.py](../pathfinder/provider_evidence.py#L102)). This is a
useful foundation for tracing declared campaign inputs. It does not hash
the bytes of full-text files referenced by `text` paths in JSONL rows, so
changing one of those files can leave the execution identity unchanged
([corpus.py](../pathfinder/corpus.py#L128),
[provenance.py](../pathfinder/provenance.py#L118)). It does not yet define
the language-level identity of a selected assessment, a recorded human
choice, or a cross-campaign replay. Some deployment tests use `replay` for
read-only loading and inspection of recorded outcomes, which is a useful
compatibility check but a narrower promise than replaying a workflow's
effects and decisions
([test_deployments.py](../tests/test_deployments.py#L85),
[test_deployments.py](../tests/test_deployments.py#L422)).

### Planning consequences

1. Work one tiny nested-qaf case through the language: exact selected
   assessment identity, frozen text passed to the next scan, named join
   evidence, recorded human cut, and resume immediately after that cut.
   Define the cut's candidate snapshot, choices, decision authority, record,
   and resumed behaviour.
2. State a provider capability contract separately from routing. Decide
   which context and filesystem guarantees the runner can enforce across
   subscription CLIs, API calls, and local harnesses. Keep cooperative peers
   distinct from independent duplicate assessments, and define how the
   latter are compared and resolved. For the first workflow, list each
   stage's needs for tools, scoped files, context size, structured output,
   and usage counters, then show which routes satisfy them or degrade.
3. Define the first bundled workflow's question, paper or other unit scope,
   output artifact, review rubric, and success example. Offer a model-free
   setup check in a separate campaign directory, then a bounded live run.
   Keep both supplied JSONL and optional acquisition in view; decide which
   leads onboarding. Contain and hash referenced full-text inputs.
4. Define the portable run record across workflow steps, including the
   distinction between resume, replay, and a fresh run. Reuse current
   provenance and event-journal ideas where they meet those semantics.
   State which sources, backend events, and decisions an exported result
   can substantiate, and which scientific claims remain judgements.
5. Design the public repository boundary around core semantics, runner,
   adapters, bundled workflows, and examples. Keep current experiment and
   operator records as historical evidence rather than assuming they ship
   in that repository.
6. Treat a shared ledger as an explicit workflow choice. Preserve attributed
   objections and corrections, and distinguish cooperative agreement from
   independent corroboration. Specify each branch's read and write scopes,
   when branches join, and what evidence each claim brings to joint review.
7. Use ledger interaction as an early Lean and TLA+ design trial. Define
   append and read semantics, acknowledgement and review barriers,
   interruption, retry, and durability before selecting the storage format.
8. Catalogue cross-project practices before adopting a development method
   for the new repository. Maintain reusable procedures once, install
   versioned copies deliberately, and keep project authority and domain
   contracts local. Include an explicit maturity and compatibility policy:
   name real consumers and valuable data, default to replacing obsolete
   interfaces during early development, and require a purpose and removal
   condition for any shim.
