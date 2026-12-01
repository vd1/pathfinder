# Design: a build stage after edit, gated by a deployment's executed check

**Status.** Design agreed, implementation in progress. Requested by statarb as OBS-02 on 1 December 2026
(`statarb/operator-log/arxiv_drip/pathfinder-failures/OBS-02-implementation-phase.md`, statarb `d1258a5`).
The owner agreed on the same day to the decisions marked "decided" below. No point is left open.

**Goal.** A deployment can have the research agents turn an accepted, edited note into the deployment's own
product (for statarb, a trading rule) over a bounded number of rounds. An acceptance counts only when the
deployment's check has executed that exact product and passed.

## What exists and is reused

- The consumer slot (`pathfinder/consumer.py`): a deployment's step after edit, run once per edited note,
  unable to change the research or edit status. It stays as it is.
- Rounds between a proposer and a verifier, with a limit from the campaign's settings and a grant that
  extends it (`pathfinder/research.py`, `pathfinder/pce.py`, `pathfinder/pce_recovery.py`).
- Prompts per role that a deployment replaces or extends (`pathfinder/resources.py`).
- The budgeted context builder (`pathfinder/context.py`).
- Trusted deployment extensions named in `campaign.json` (`pathfinder/extensions.py`).

## The stage

**Name.** `build`, with two roles: `build` (proposer) and `build_verify` (verifier). Both prompts ship with
neutral defaults and are meant to be replaced by the deployment.

**Entry.** Opt-in: the stage runs only when `campaign.json` has a `"build"` section and names a `build_check`
extension. It is entered after edit ends `done`, for a thread whose research status is DRAFT. A campaign
without the section behaves exactly as today.

**Relation to the consumer (decided).** The stage sits beside the consumer and does not replace it. Order:
edit, build, consumer. The consumer then sees the accepted product and carries out what follows acceptance
(for statarb: slots, activation, the paper step). A thread whose build stage did not end accepted does not
reach the consumer.

**Records.** Everything the stage writes lives in `threads/<unit>/build/`: `build.json` (status, round,
reason), `verdicts.json`, `checks.jsonl`, `brief.md` and the product files. The research status file, the note
and the edit record are guarded as the consumer guards them today: restored if changed, and the record says so.

**Statuses.** `ready`, `running`, `accepted`, `paused` (with a reason: final check result, verifier's pause,
rounds exhausted), `blocked` (operational failure), `stopped`.

## The candidate and its hash (decided)

The deployment declares the product's files in `campaign.json`, as paths or patterns relative to the stage's
product folder. The candidate's hash is the SHA-256 of the sorted list of (relative path, file SHA-256) over
exactly those files. A candidate with a declared file missing has no hash and cannot be checked or accepted.

A check result is recorded as one line in `checks.jsonl`:

- `candidate_sha256`, `round`, `at`
- `passed` (boolean), `final` (boolean, optional), `summary` (text shown to the agents)
- `inputs` (an object the check returns: whatever fixes what it ran against, such as a data window or the
  revision of the check's own code)
- `details` (optional path, inside the stage folder, to the check's full output)

A check against live data can give different results for the same hash at different times. The rule: the
**latest** recorded result for a hash is the one that counts.

## Who runs the check (decided)

The engine runs the check, once per round, after the proposer's turn and before the verifier's. The verifier
receives the result in its prompt and cannot run the check itself. Consequences:

- The cost of the check is bounded by the round limit.
- A flaky check cannot be retried by an agent until it passes.
- The check runs as trusted deployment code in the engine's process, outside the agent sandbox, like every
  other extension. It is called as `build_check(campaign, unit, product_dir)` and returns the fields above.
- A check that raises is an operational failure: the stage is `blocked` with the error, no round is consumed,
  and a restart runs the check again on the same candidate.

## A round

1. The proposer (`build`, with tools, working in the product folder) writes or revises the product from the
   brief, the note and the previous rounds' check results and verdicts.
2. The engine hashes the candidate and runs the check. The result is recorded.
3. If the result has `final: true` and did not pass, the stage ends `paused` with the check's summary. No
   verifier call is made. This is for a result that further rounds must not try to remove, such as a backtest
   that ran correctly and lost.
4. Otherwise the verifier (`build_verify`, with tools, read-only) reads the product, the check result and the
   brief, and decides `ACCEPT`, `ITERATE` with one action, or `PAUSE`.
5. The gate. On `ACCEPT` the engine hashes the candidate again and looks up the latest result for that hash.
   If there is none, or it failed, the acceptance is recorded as overridden and treated as `ITERATE` with the
   check's summary as the action. Since the verifier is read-only, a hash that differs from step 2 means the
   product changed outside the proposer's turn; the stage then ends `blocked`.
6. `ITERATE` returns to step 1 while rounds remain. With none left the stage ends `paused` (rounds exhausted).
   An operator grant adds rounds, with a recorded reason.

Round limit: `"build": {"rounds": N}`, default 3.

## The builder's brief (decided)

The brief is a separate entry written after the research verdict is DRAFT, not a section every peer writes
before the verdict. Reasons: threads that never reach DRAFT spend nothing on it, and the research prompts do
not change, so existing research records do not go stale in a deployment that turns the stage on.

- Role `build_brief`: one call, with tools, in the thread directory, by the route of the consolidating
  role (the owner's choice, confirmed by statarb on 1 December 2026). It reads the ledger and the peers'
  folders and writes `build/brief.md`: what was tried and what worked (endpoints, data sources), parameter
  values settled on and why, dead ends, and anything the note leaves out that a builder needs.
- The brief names, by path, the scripts and data files it relied on. statarb's evidence: in a thread accepted
  that day the endpoints, parameters and working code were in a peer's scripts, not in the ledger's text.
- The proposer has read access to the peers' folders, so it can reuse working code and not only a
  description of it. It writes only in the product folder.
- The verifier checks the brief once before round 1 (`build_verify` with a brief-review task): accept, or one
  correction returned to the author of the brief. One correction at most; a brief still refused ends the stage
  `paused`.
- The brief is written once per edited note and is frozen once the rounds start.

## Bounded context

Prompts in the stage are built from the brief, the edited note, the latest check result, the verdict history
of the stage and the product's files as references. The research ledger is not pasted: it stays in the thread
directory as a file the agents can search. The stage has its own budgets under `prompt_budgets` (`build`,
`build_verify`, `build_brief`). The stage's own history is shortened by the context builder's existing
projection when it outgrows the budget: older rounds keep their verdict and check summary, and lose the rest.

## What the engine records and reports

- Receipts and events carry the stage and role names. New events: `build_check` (hash, passed, final) and
  `build_accept_overridden`.
- The protocol section lists `build` and `build_brief` among the proposers and `build_verify` among the
  verifiers, and says that acceptance was gated by an executed check, with the count of checks run.
- `playbook`, `reconcile`, the state document and the operator page report the stage's status per unit.
- A restart resumes inside the stage: a paid reply is kept before its repair turn as in research, and a check
  result already recorded for the current hash in the current round is not run again.
- Provenance: the `build` section of `campaign.json`, the three prompts and the check extension's source hash
  are components. A change to any of them between runs needs `--accept-change`.

## What stays in the deployment

The check itself, the product's format and schema, the prompts, and everything after acceptance. The engine
does not interpret the product. Whether the deployment keeps an independent review after the stage's
acceptance is its own decision; the stage's `accepted` is not required to be the last word.

## Points closed on 1 December 2026

- A `final` result never ends the stage as accepted: a pass always goes to the verifier. statarb has no case
  for a final pass. Its check's bar is low, and the defects that matter after a pass (look-ahead in
  timestamps, periods inflated by overlapping windows, costs declared but not applied) are ones only a reader
  finds. `final` therefore has meaning only on a result that did not pass.
- The names stand: stage `build`, roles `build`, `build_verify` and `build_brief`.

## How statarb will map its check (agreed with the maintainer)

- An outage that survives its retries raises: the stage blocks and no round is used.
- A defect in the rule returns `passed: false`, with every feed failure listed in `details`.
- A correct backtest that lost returns `passed: false` with `final: true`.
- The declared product files include the feed declaration as well as the code.

## State of the work on 1 December 2026

Done, with tests (`tests/test_build_check.py`, `tests/test_build_stage.py`, `tests/test_build_reports.py`):
candidate hashing, the `build_check` extension point and `checks.jsonl`; the brief and its review; the round
loop with the gate, the final result, statuses, stop and resume; routes that follow the research roles;
budgeted prompts; restoring what the stage must not change; the consumer after acceptance; grants; the state
document, `reconcile`, `playbook` and the `pathfinder build` command; the README section. Provenance needed no
code: the `build` section, the prompts and the extension's files are already among the compared components.

Departures from the design above:

- The protocol section is left as it is. It ends the edited note and the paper, and the note is finished
  before the stage starts; adding to it afterwards would change a note the consumer identifies by its hash.
  The stage's record is `build.json`, `verdicts.json` and `checks.jsonl`.
- A verifier's paid reply is not kept across a stop before its repair turn. A stop at that point pays for
  the verdict again.
- A product lacking a declared file uses its round without a check, and the proposer is told what is missing.

Not done: the stage on the operator page, a feature file in `features/`, and statarb's contract test, which
waits for statarb's check and prompts.
