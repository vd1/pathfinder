# Pathfinder

Pathfinder takes two corpora of papers, Q and P, and looks for pairs (q, p) that
have something to say to each other. It runs in two phases:

1. **Scan.** A strong model scores every pair of the grid from titles and
   abstracts, on two axes (feasibility, gain). The top cut of the ranking is
   frozen as the shortlist.
2. **Research.** For each shortlisted pair, two peer agents with the full
   sources and a shared append-only ledger look for a publishable connexion.
   The first peer consolidates the ledger into a LaTeX note, an independent
   verifier returns DRAFT, REVISE, ITERATE or PAUSE; REVISE sends the note
   back to the consolidating peer for one repair without new research, and
   ITERATE loops back to the peers up to a cap.

Every thread ends with a ledger, a note named after the pair (for example
`Q2P3.tex`), a verdict history and a terminal status: `DRAFT`, `PAUSE`,
`PAUSE-ON-ITERATE` or `PAUSE-ON-REVISE`. The whole pipeline as a state
machine, with every transition's agent, prompt, visibility and budget, is
in `notes/pathfinder-engine.pdf`.

3. **Paper.** On a DRAFT thread, an author agent writes a short paper with
   BibTeX references, searching for prior work and verifying every
   reference; the pipeline builds it and checks the citations; an
   independent reviewer answers ACCEPT or AMEND, and AMEND sends it back to
   the author, up to a round cap. ACCEPT may carry minor findings, the kind
   an author applies while formatting; AMEND is for a finding that changes
   a claim, its scope, its attribution or its correctness. The paper ends
   ACCEPTED, or PAUSE-ON-AMEND when the cap is reached with amendments still
   asked for, the same shape as the thread's PAUSE-ON-ITERATE. A paper the
   owner has edited by hand gets one reviewer round without an author call
   through `pathfinder paper PAIR --review`; it counts as the next round and
   is not budgeted. Findings made outside the stage, such as a prior-art
   check run after acceptance, reopen an ACCEPTED or PAUSE-ON-AMEND paper
   through `pathfinder paper PAIR --amend FINDINGS.json`: they go to the
   author as the previous round's review, then a reviewer round follows,
   whatever `paper_rounds` says.

On every terminal thread an editor also rewrites the consolidated note as
a short readable paper with references, for a reader without the ledger
(`pathfinder edit`, or automatically from the runner).

## Requirements

- Python 3.12 and [uv](https://docs.astral.sh/uv/).
- One of the two agent CLIs, logged in: `claude` (Claude Code) or `codex`.
- `latexpand` (ships with TeX Live) to flatten arXiv sources, and `pdftotext`
  for the rare PDF-only e-print.

## Quick start

```bash
uv sync
uv run pathfinder fetch --q "mechanism design" --p "agentic cooperation" --n 5
uv run pathfinder sources
uv run pathfinder scan
uv run pathfinder select --cut 12
uv run pathfinder serve      # in a second terminal: http://localhost:8790/
uv run pathfinder research
uv run pathfinder status
uv run pathfinder paper         # for every DRAFT thread
uv run pathfinder paper Q1P6 --review   # one reviewer round on a paper you edited by hand
uv run pathfinder paper Q1P6 --amend findings.json   # an author round on outside findings, then a reviewer round
uv run pathfinder present Q1P6          # the presentation pass on an accepted paper; ends CLEARED
uv run pathfinder release Q1P6          # a CLEARED paper as a clean article in paper/release/; ends RELEASED
uv run pathfinder edit Q1P6 --recheck   # the edited note's reference checks again, no model call
uv run pathfinder export report --zip   # a self-contained snapshot of the page and every document
```

Every command takes `--root DIR`; the default is the current directory, which
is the campaign directory. The repository root is itself a campaign, the
reference run described in `plans/`.

## Open-ended mode

Instead of a fixed grid and a percentage cut, a campaign can grow: page the
same arXiv queries backwards in time, scan only the new pairs, and admit a
pair to the shortlist when its score crosses a threshold.

```bash
uv run pathfinder fetch --q "..." --p "..." --n 5      # the first page, as above
uv run pathfinder explore --min-score 1500 --page 5 --passes 3
uv run pathfinder research                             # in another terminal, admits as the shortlist grows
```

Each pass appends the next `--page` older papers per side (never reordering
what is there, so pair ids stay valid), flattens them, scans the new pairs
and rewrites `shortlist.json` with every pair at or above `--min-score`.
`--passes 0` runs until `pathfinder stop`. `fetch --more N` and
`select --min-score T` are the two steps on their own. In the pilot, scores
of 1925 and above gave the threads that ran and 600 was the next; the scan
costs about three cents a pair.

## Choosing the cut on the operator view

`pathfinder view` (http://127.0.0.1:8791/) shows the scan from its first call. While it runs: pairs done of
total, the pace over the last quarter hour, the time to finish while a runner works, failed calls, and the
scan's tokens against the budget. Before research starts the scan is the whole page; afterwards it sits above
the research desk and can be hidden.

- **Ranked pairs**, best first: both titles (linked to arXiv) with their numbers, the scan's connexion in full,
  feasibility, gain and score, and the rationale on expanding the row. Search covers titles, connexions and
  ids; a paper's number lists every pair it is in.
- **Preview a cut**: the top k pairs, the top percent, or every pair at or above a score, with an optional cap
  per paper. The score histogram marks where the cut falls (and where the shortlist's lowest score is, once
  `select` has run), and the page writes the `pathfinder select` command that freezes the same cut.
- **Topics**, when the campaign supplies them: `topics.json` maps a paper's number (its `n`, or its line
  number) to a list of families, `{"17": ["Search"], "265": {"topics": ["Hamiltonian simulation"]}}`, the
  same map for both sides unless it has its own `"Q"` and `"P"` keys. A pair's topic is the unordered pair of
  its papers' families (`A × B`, or `A (within)`); a pair whose papers have several families counts under each.
  The page shows pairs per topic in the previewed cut against all pairs, filters by a topic or a family, and
  has a grouped layout with the best pairs of each topic.

`select --per-paper K` keeps any paper out of more than K pairs; the next best pairs take the places, so a
diversified shortlist is frozen exactly as previewed.

A campaign can weigh its pairs before the cut. `"rank_weights": "rank-weights.json"` in `campaign.json` names
a file inside the campaign, `{"revision": "...", "weights": {"Q080-P422": 0.6}}`, with every weight a number
from 0 to 1; a pair the file does not list weighs 1. The ranking then orders pairs by scan score times weight,
and `--min-score` applies to that weighted score. `shortlist.json` gives each pair its `score`, `weight` and
`weighted` score and names the file's revision and sha256; `select`, `status` and the operator view show both
scores. The digest is part of the run record, so new weights are a change the next run refuses until
`--accept-change`. How the weights were made (nobel derives them from co-citation counts) is the deployment's
business. A named file that is missing or malformed is refused, never read as no weights; without the setting
the ranking is the scan score alone.

## Declared edges and scans by row

By default the scan scores every pair of the two corpora, with a separate
call for each pair.
Two settings under `"scan"` change that. With neither, the scan is unchanged.

**A declared edge list** replaces the full product as the candidate pairs:

```json
"scan": {"edges": "scan-edges.json"}
```

The file, inside the campaign, holds exactly one of two forms:

```json
{"pairs": ["Q001-P002", "Q001-P004", "Q003-P001"]}
{"partners": {"1": [2, 4], "3": [1]}}
```

- Every row of `Q.jsonl` and `P.jsonl` must carry a permanent number `"n"`,
  unique in its file and never reused. Pair ids are then `Q001-P002`.
- The list is checked against the corpora before any call: an unknown item,
  a pair named twice, a malformed id or an empty list is refused.
- Under `same_corpus` an edge is one unordered pair, whichever end names it;
  an item paired with itself is refused.
- `pathfinder scan` scores the declared pairs not yet in `scan.jsonl`, so a
  pair added to the list is the only one scored next. `pathfinder select`
  takes the scan as complete when every declared pair is scored.
- The file's hash is part of the run record's `corpus` component: after a
  change, the next `pathfinder research` needs `--accept-change`.

**A scan by row** makes one call per focal item with its candidate partners
in view, and keeps only the pairs worth pursuing:

```json
"scan": {"mode": "row", "row_max": 40, "edges": "scan-edges.json"}
```

- A row is one Q item and its partners: the P items it has a declared edge
  to, or the whole of P with no edge list. Put the focal corpus on the Q side.
- Under `same_corpus` every item is a focal item in turn, so each pair is
  seen from both ends and is kept when either end keeps it.
- Partners come in corpus order. A row with more than `row_max` partners
  (default 40), or too long for the scan's prompt budget, is cut into
  consecutive chunks, each one call (`Q001#1`, `Q001#2`).
- A kept pair is an ordinary row of `scan.jsonl` with `"mode": "row"` and the
  `"row"` it came from. A pair the judge did not keep has no row: it was not
  judged on its own, so it has no score.
- `scan-rows.jsonl` has one record per call: the focal item, the partners
  shown in order, the chunk, the kept pairs, cost and error. `sha256` on each
  item and `row_digest` are reserved and null.
- Resume is by row record. A row is done when a record without error exists
  for the same focal item and the same partners in the same order, so a
  changed edge list asks again only the rows it changed. A failed row is
  asked again on the next `pathfinder scan`.
- The reply is refused when it names a partner that was not shown or names
  one twice. With a `scan_contract`, each kept pair carries the deployment's
  `extra` fields and its check runs pair by pair.
- The prompt is `scan-row.md`. A score by row is given with the other
  partners in view: do not compare it across rows or with a score by pair.
  To rank, score the kept pairs by pair in a second campaign whose edge list
  is the first one's kept pairs.
- `pathfinder select` is refused, without `--force`, until every row is
  done; its cut is a percentage of the kept pairs. `--rescan` of named pairs
  is not available by row. `"scan": {"row_seconds": 900}` is the call's
  allowance.

A call by pair has 600 seconds; `"scan": {"seconds": N}` changes that. A call
that times out is asked once more. A pair that fails twice gets a row with
its error and no score, and a later `pathfinder scan` leaves it alone;
`pathfinder scan --retry-failed` scores such pairs again. A failed row is
always asked again.

`pathfinder scan --retry-failed --note FILE` adds the operator's text to the
end of the prompt of each pair scored again, for a failure a sentence would
prevent (a field the judge keeps leaving out). A pair that was never tried
gets the plain prompt. The row records the note's digest as
`retry_note_sha256`, and the text is kept in `scan-notes/<digest>.md`. The
note counts against the scan's prompt budget.

**What the pairs of one paper share.** `"scan": {"shared_head": true}` sends
the scan prompt in two parts. The provider's cache reads a prefix only up to
the end of the system prompt or the end of the whole message, so pairs whose
single prompts begin alike share nothing. With the setting, what the pairs of
one Q paper share is appended to the system prompt, and only the rest is the
message. Off by default.

- In the system text: the instructions (the engine's prompt or the
  campaign's, with its appended text), the Q paper, the part of the state
  of play common to all pairs, and the Q paper's own entry. Where the template names the P paper
  it says that P comes in the message.
- In the message: the P paper, the pair's own entry of the state of play,
  and a retry note.
- The first scan of a Q paper writes the system text to the cache and the
  following ones read it. A change of Q paper writes it again, state of play
  included. Calls that start together do not share, so with several seats
  the first calls of a paper each write.
- The judge reads its task as system text, which may move scores. Each row
  carries `"shared_head": true`, so rows judged either way can be told
  apart; compare some pairs both ways before relying on it.
- The receipt carries `system_chars` and `system_sha256`; `prompt_chars`
  counts both parts, and the text is kept once in
  `transport-evidence/system/<digest>.md`.
- Only the Claude backend has the separate slot. Any other backend receives
  one prompt, the system text first. The setting is refused by row.

**A judge that searches the web.** `"scan": {"search": true}` makes the
by-pair judge a reader with web search: it may read files and search, and
has no tool to write or to run a command that changes anything. Under Claude
its tools are Read, Glob, Grep, WebSearch and WebFetch; under Codex it runs
in the read-only sandbox with `--search`. The setting is off by default, and
without it the judge has no tools, as before.

- The campaign must bring its own `prompts/scan.md`. The engine's prompt
  tells the judge to use the text alone, so the scan refuses to start
  without one.
- Each row carries `"search": true` and `tool_calls`, the number of tool
  uses the call reported. A row with `tool_calls` 0 was judged without a
  search. The searches themselves (queries, pages opened) are in the call's
  raw events under `transport-evidence/`.
- Sources the judge cites belong in the deployment's `scan_contract`, as a
  field of `extra` with its own check. The engine does not verify a link.
- The one repair turn after a refused reply has no tools.
- Raise `"scan": {"seconds": N}`: a searching call takes minutes, not
  seconds. The setting is refused by row and with a restricted collection.

## Conditional scans

By default each pair is scored once, against the two papers only. A campaign that learns as it goes (proofTree's
repl, where a link repeated a route the campaign already held) can give the judge its state of play, ask for
fields of its own, and score pairs again when that state moves. With none of the keys below, the scan is
unchanged.

- **State of play.** `scan-context.json` is `{"revision": "...", "text": "..."}`, written by the deployment.
  Its text fills `{{SCAN_CONTEXT}}` in the scan prompt, or follows the prompt when a replacement `scan.md`
  has no such slot. Every row records the `revision` and the `context_sha256` it was scored against, and
  each context used is kept unchanged in `scan-contexts/<sha256>.json`. The context is never shortened:
  if it does not fit the scan budget with the papers' digests, the call is refused as input too large.
- **Entries per Q paper.** `scan-context.json` may also hold `"papers": {"<paper id>": "..."}`, for what is
  known of one Q paper whatever it is paired with (earlier readings of it, its data, its authors). The key is
  the paper's `id` in `Q.jsonl`, and a key that names no Q paper stops the scan before any call. Every pair of
  that paper sees the shared text, then the paper's entry, then its own entry. Under `shared_head` the
  paper's entry is in the system text, which the paper's pairs share, and only the pair's own entry is in
  the message. A changed entry makes that paper's pairs stale, and no others; research starts from it as
  from a pair's entry. A scan by row refuses paper entries.
- **Entries per pair.** `scan-context.json` may also hold `"pairs": {"Q080-P422": "..."}`, for what is known
  of one pair (nobel's literature check: a verdict, the prior work with arXiv ids, the part still open). A
  pair's scan sees the shared text, then its own entry, last in the prompt, after the papers. How to use an entry is the deployment's policy, best written in the shared
  `text`, which only scans made with the context see (an overlay, `prompts/scan.append.md`, would change every
  scan). The engine adds one instruction after the entry: take it as given, judge the connexion and both scores
  against it, and where the state of play says how to state the connexion, follow that before the scan prompt's
  own instructions (one sentence, the strongest connexion you can construct), at whatever length it takes,
  rather than constructing a connexion from the papers alone. Each row's digest covers the shared text and its own entry only, so
  adding or changing one pair's entry makes only that pair stale. Research starts from the entry: when a pair's
  thread is first prepared, the entry its current score was judged against is frozen into
  `inputs/pair-context.md` (into every branch's inputs under the composable scheme), and every peer prompt
  shows it with the instruction to start from what it leaves open and build on the prior work it names. A
  thread already started keeps what it froze.
- **Scan contract.** `"scan_contract": {"name": "repl/1", "fields": {...}, "check": "module:function"}`
  adds the deployment's own fields, each a JSON Schema, to the reply in one required `extra` object; the
  engine's fields stay as they are. Rows keep `extra` and `contract` (the name and the schema's digest). The
  optional check is loaded like an extension (from `extensions.path`), called as
  `check(campaign, value, context)` with the current context, and rejects a reply by raising `ValueError`:
  one repair turn, then the row is a contract failure. The engine does not interpret `extra`.
  With `"scores": false` in the contract, the engine's two scores are not asked for: the reply's schema
  holds neither, a judged row has `"scores": false` and no error, and `select` and `research` are refused,
  since there is nothing to rank. It needs the campaign's own `prompts/scan.md` (the engine's prompt asks for
  the scores) and a scan by pair. Use it when the whole judgement is in the deployment's fields, in place of
  telling the judge to write zero twice.
- **Rescans.** `pathfinder scan --rescan PAIR ...` (`scan.rescan`) scores named pairs again against the
  current context and appends their rows; earlier rows are never rewritten. A pair already scored at this
  context is skipped, so a resumed rescan repeats no call, and a failed one is tried again. `scan.current`
  gives each pair's latest scored row (a failed rescan leaves the earlier score current), marked `stale`
  (scored against another context) or `unconditioned` (scored before there was one); `scan.history` gives
  every row of a pair. `select`, the monitor and the view use the current score; the view marks stale and
  unconditioned scores and shows a pair's score history.

Which pairs to rescan, and when, is the deployment's policy: the engine's `select` keeps its plain cut.

## Campaign directory

```
campaign.json      configuration (see below)
fetch.json         the two queries and how far each side has been paged
Q.jsonl  P.jsonl   one paper per line: id, title, abstract, authors, date, text
sources/           flattened e-prints, <id>.tex or <id>.txt (ignored by git)
scan.jsonl         one row per scored pair, appended as the scan runs; a rescan appends another
scan-context.json  optional: the state of play a conditional scan is judged against
scan-contexts/     every scan context used, by digest, never rewritten
shortlist.json     the frozen cut, with a digest of scan.jsonl
rank-weights.json  optional, when campaign.json names it: per-pair weights in [0, 1] for the ranking
topics.json        optional: topic families per paper number, for the operator view
receipts.jsonl     one line per attempted model call, failures included; the only
                   source of spend figures (see Receipts below)
stop.json          present while a stop is requested
health.json        first operational failure of the latest research run
runner.json        run identity, PID, scheduler heartbeat, last completed investigation
runner.lock        OS-held research-runner lock; file existence is not ownership
active-calls/      per-attempt identity, owner/child PIDs, start time and nominal deadline
failures.jsonl     append-only runner failure records, retained across restarts
threads/<pair>/    inputs/, ledger.jsonl, ada/, emmy/, <pair>.tex,
                   <pair>.verdict.json, status.json, lock
threads/<pair>/paper/   paper.tex, references.bib, paper.pdf, search.md,
                   review.json, paper.json (ACCEPTED, PAUSE-ON-AMEND, blocked)
threads/<pair>/edited/  note.tex, references.bib, note.pdf, edit.json
```

The repository root is the reference campaign (Q "mechanism design", P
"agentic cooperation"). `experiments/3peers/` is a second campaign
directory of the same shape: the eight explore pairs run again with three
peers, compared against two in the pilot report. Point any command at it
with `--root experiments/3peers`; its `sources` is a link to the root's.

## campaign.json

`campaign.example.json` in the repository root is a working starting point
with no path leaving the campaign directory: copy it to `campaign.json` in
your own campaign directory and edit the models and the budget.

- `backend`: `claude` or `codex`. Per-stage `routes` can send any stage to the other, and `refusal_fallback` retries a
  call a provider's safety filter refused (see below). Calls on either backend run without the operator's own
  configuration of the CLI, and keep its login: Codex with `--ignore-user-config`, Claude with `--safe-mode
  --strict-mcp-config --disable-slash-commands` (no user hooks, plugins, skills, memory, instruction files or MCP
  servers). A campaign's agent then reads only what the campaign wrote, and calls from different workspaces share
  the cached head of their prompt. `"claude": {"user_config": true}` restores the user's configuration on Claude.
- `model`: model for peers, consolidation and verification.
- `scan_model`: model for the scan; defaults to `model`.
- `peer_search`: whether peers may use web search.
- `seats`: how many threads run at once.
- `cut`: percentage of scored pairs that make the shortlist.
- `same_corpus`: `true` when Q and P are the same papers in the same order
  (a Zoo x Zoo campaign). The scan then takes each unordered pair once, the
  lower number (or earlier row) on the Q side, and never a paper with itself:
  N(N-1)/2 calls instead of N². Sides that differ are refused. `select` and the
  monitor count a complete scan as N(N-1)/2.
- The scan runs up to `seats` calls side by side (each still admitted and
  holding a seat of the `account`), so raise `seats` for a large scan.
- `rounds`: cap on verifier ITERATE loops per thread.
- `repairs`: cap on REVISE repair passes per thread (default 1).
- `reply_fields`: a deployment's own fields in a verifier's reply, as
  `{"verify": {name: JSON Schema}, "build_verify": {name: JSON Schema}}`. The
  verifier returns them in one `extra` object beside `decision`, `reason` and
  `action`, as the scan contract's `fields` are returned; the verdict stores
  that object, and nothing the engine does next reads it. The engine tells the
  verifier which fields are declared and their schema; what each one means is
  for the campaign's own prompt or overlay to say. A reply whose `extra` is
  missing or breaks its schema gets the usual repair turn; if it is still
  wrong, the verdict stands, `extra` is dropped, the verdict records
  `extra_error` and a `reply_extra_dropped` event is written. `verify` is read
  on the classic scheme only. Example: a consumer that wants each gate to
  state an estimate of the candidate declares
  `{"verify": {"estimate": {"type": "object", "properties": {...}}}}` and
  reads `extra.estimate` from `<pair>.verdict.json`.
- `consolidate`: `false` drops the consolidation stage, for a campaign with
  exactly one peer on the classic scheme. With one peer there is nothing to
  merge, and the account only restates the ledger. The thread is then:
  - the peer works on the ledger;
  - the verifier reads Q, P and the ledger and decides DRAFT, REVISE, ITERATE
    or PAUSE, under the same contract and with the same terminal statuses;
  - a REVISE (counted against `repairs`) or an ITERATE (counted against
    `rounds`) is added to the ledger and the peer takes another turn;
  - the editor writes the note from the ledger and the verdicts.

  No `<pair>.tex` account is written, and each verdict records
  `ledger_sha256` in place of `note_sha256`. The verifier and the editor use
  the prompts `verify-ledger` and `editor-ledger`; a campaign's overlays for
  `verify` and `editor` do not apply to them. A campaign that has one and
  nothing under the new name is refused when it loads: add
  `prompts/verify-ledger.md` (your own prompt) or
  `prompts/verify-ledger.append.md`, and likewise for the editor. Stage
  names, routes and budgets stay `verify` and `edit`. The novelty stage, PCE
  editing, the paper stage and `reopen` read the account and are refused.
- `paper_rounds`: cap on author and review rounds in the paper stage.
- `allowances`: `peer_seconds` (the round's clock time for the peers), `peer_calls`
  (per peer per round), `consolidate_seconds`, `verify_seconds`,
  `paper_seconds`, `review_seconds`, `edit_seconds`. Peers work side by side, so
  a round spends clock time: the slowest call of each batch (or, without a scheme, the
  peer that has used the most), not the sum. A call gets what is left, at most
  `peer_call_seconds` (default 1200 s, raise it for long single calls; the
  verifier's deadline is `verify_seconds` as it stands); when less than `peer_min_seconds` (default 120) is left, no further call
  is sent and the thread goes to its review, and a peer call that times out at such
  a shortened deadline ends the peers' turn the same way instead of failing.
- Calls are asked again in place before a pair stops. A call that never reached a model session
  (launch, no session, a rate limit before the session) is retried `unserved_retries` times (default 1) after
  `retry_backoff_seconds` (default 30). A call the provider failed after it started (a dropped stream or server
  error, a model at capacity) is retried after each wait in `transient_backoff_seconds` (default `[60, 300]`); a
  timeout at the full deadline is retried once, after the first wait. An operator's stop ends the wait.
- `budget`: the campaign's budget under subscription billing, in calls and
  tokens, any of `{"calls", "input_tokens", "output_tokens"}`. Every call that
  reached a model counts, interrupted ones (timed out, cancelled) included and
  also shown apart; a call that never reached a model does not. A call
  that ended without a total (timed out, failed, or interrupted when the
  engine died) has empty counters, and its receipt carries an `estimate`
  read from what the stream reported: on Claude the input, cache-write and
  cache-read tokens summed once per message, with output unknown, since a
  streamed message does not report its final output count; on Codex the last
  cumulative snapshot. The estimates are summed apart, under `estimated`,
  and enter no budget total. An estimate has a cost only when the model's
  entry in `prices` gives `input_per_m`, `cache_write_per_m` and
  `cached_input_per_m`. Admission
  projects the calls in flight at the mean usage so far. Receipts carry a
  `call_id` and are read once per call.
- `tool_call_budgets`: per role (`peer`, `consolidate`, `verify`, `editor`,
  `author`), the number of tool calls the agent is asked to plan for. An agent
  session resends everything it has read on every turn, so its input tokens grow
  with its turns far more than with its prompt; `pathfinder health` names a stage
  whose recent calls ran past 1.5 times its budget, and `pathfinder economy`
  shows the effect.
- `budget_usd` (optional): cap on known cost, plus `call_estimate_usd` for every
  call in flight and every call that opened a session and whose cost is unknown.
- `call_estimate_usd`: what one in-flight call is assumed to cost by the guard.
- `prices`: per-model prices, in USD, used when the CLI reports no cost. A
  model missing from the table has unknown cost, not zero: the guard then
  counts each of its calls at `call_estimate_usd`, so price the models you use.
  An entry may also give `cached_input_per_m`: Codex counts cached tokens
  inside its input total, and with that rate they are priced apart. In the
  recorded Astra experiments nine input tokens in ten were cached, and flat
  pricing overstated the cost 4.5 times. The shipped table prices
  `gpt-6-astra` at OpenAI's published standard rates of 16 September 2026: 10,
  1 and 50 USD per million uncached input, cached input and output tokens.
  Those rates double for a request above 272,000 input tokens. Nothing is
  done about that tier, for two reasons: a receipt sums the requests of a
  call, so its input total can pass the threshold without any single request
  doing so, and the Codex CLI's context window, 258,000 tokens at that date,
  keeps a single request below it.
- `scan.fulltext`: `null`, `"q"`, `"p"` or `"both"` to scan with flattened
  sources instead of abstracts on that side.
- `source_cache`: an explicit paper-pool directory. Otherwise use
  `PATHFINDER_SOURCE_CACHE`, or `~/.cache/pathfinder/papers` by default, shared
  across campaigns. Existing campaign `sources/` directories are also checked
  before downloading. `prefetch_limit`: papers fetched per thread beyond its
  two (default 60). See "Papers before research" below.
- `local_sources`: optional authority records keyed by exact canonical arXiv ID,
  including its version when supplied. Each record contains `path` (relative to
  the campaign or absolute), `sha256` (full lowercase digest of nonempty `.txt`
  or `.tex` bytes), and a nonempty `reason`. For example, an admitted PDF-text
  representation may be selected because its TeX exceeds a deployment limit.
  This explicit policy overrides pooled TeX for that exact ID without claiming
  that LaTeX is unavailable. Missing or changed selected files fail closed.
  Bibliography discovery reads only the selected bytes, ignoring unbound
  reference sidecars and never fetching that paper's source to discover references.
  The installed helper carries a hash-bound authority manifest and honors exact
  IDs, arXiv URLs, and aliases resolved to the same exact ID. It does not equate
  different versions or infer a version from an unversioned reference. Other
  papers retain the ordinary pool policy and `prefetch_limit`. Selected local
  files are not promoted to the shared cache. The policy cannot be combined
  with `restricted_collection`; that collection retains its own input contract.
- `package_cache`: the uv cache every agent with tools may write, set as
  `UV_CACHE_DIR` in each call. Otherwise use `PATHFINDER_PACKAGE_CACHE`, or
  `~/.cache/pathfinder/uv` by default, shared across campaigns, so agents
  reuse downloaded packages instead of keeping a cache in their own folders.
- `codex`: optional, for the Codex backend through a custom OpenAI-compatible
  provider such as a university proxy: `name`, `base_url`, `env_key` (the
  variable Codex reads the key from), `key_file` (a dotenv file holding
  `env_key=value`, read into the child environment only) and `wire_api`.
  Leave it out to use the ChatGPT login. `"search": "config"` passes web
  search as `web_search` configuration instead of the `--search` flag;
  `"search": "always"` lets a tool-less call search too. `"config"`: a list
  of further Codex settings, each passed with `-c`.
- `stage_attempts`: attempts for consolidation and verification (default 2);
  a value that is not a positive integer fails before any call.
- `strict_evidence`: `false` by default; only for composable schemes
  (`research_scheme`, `research_bundles`), whose review stages inline every
  file in the peers' directories and every file the ledger cites; a
  reviewer's own entries (kind `review`) name what to read or write and cite
  nothing. A cited path that leaves the thread, uses `..` or goes through a
  symlink always blocks the thread. Otherwise a missing file is named as missing and a
  binary or oversized file (`evidence_max_bytes`, default 300000) is listed
  with its size and digest; with `strict_evidence` both block the thread.
- `research_scheme`: absent for the classic single-engine EVA thread;
  `direct_eva` (formerly `eva_minus`, still read with a warning: the peers research, Vera reviews the
  ledger directly with read-only tools and issues requests, the engine recording her review; only
  requests the engine accepted can be disposed of; no synthesis; the thread ends HANDOFF);
  `eva` with `research_bundles` for a joint thread over frozen bundles; or
  `composable`: each pair runs as `branches` direct-EVA branches (default 3,
  in `threads/<pair>/branch-runs/<label>/`), each handoff is frozen read-only
  into `threads/<pair>/branches/<label>/` with a `bundle.json` inventory, and a
  joint EVA thread then researches over the bundles in the pair's directory,
  followed by the usual edit and paper. Optional `branch` and `joint` blocks
  override any campaign key (typically `rounds`, `ledger_reviews`) for the
  branches or the joint thread. `branches/metrics.json` records Vera's
  rejection rate and the divergence between branches.
- `routes`: optional per-stage model routing, e.g.
  `{"peer": {"backend": "codex", "model": "gpt-6-astra", "effort": "medium"},
  "edit/pce-critic": {"backend": "claude", "model": "claude-opus-5"}}`. A key
  is a stage (`scan`, `peer`, `consolidate`, `verify`, `ledger_review`, `edit`,
  `author`, `review`) or a stage and actor (`peer/ada`, `edit/pce-critic`);
  the stage-and-actor key wins. A route names any of `backend` (`codex`,
  `claude`, `elm`, `stub`), `model` and `effort` (`minimal` to `max`: Codex
  `model_reasoning_effort`, Claude `--effort`); what it leaves out stays as
  the stage chose it. Routing happens once, in `transport.execute`, so every
  stage is routed alike, and a routed call's receipt carries `route`.
  Checked at load, `branch` and `joint` overrides included.
- `edit_scheme`: `single` (default) or `pce`. Under `pce` the single editor's
  note is the baseline of a PCE round (`pathfinder/pce.py`, julien-2's role
  loop): the author revises it and lists its claims, the host archives the
  draft and the archivist writes the provenance note, the fact-checker checks
  every claim against the external sources only (the papers and the research
  supplement, the ledger and the verifier's reasons), the critic reviews as a
  reader without internal sources or earlier reviews, and the editor accepts
  or asks for a revision. The role contracts are engine prompts
  (`prompts/pce-<role>.md`, the brief in `pce-brief.md`), extended with append
  overlays; calls are tool-free, stage `edit`, actor `pce-<role>`. The round
  lives in `edited/pce/`; an accepted draft that builds becomes `note.tex`,
  otherwise the baseline stays, and `edit.json` records `editorial_status`
  (`accepted` or `review_required`). `pce`: `passes` (1 to 5, default 2),
  `fact_checks` (default `passes`), `critic` (`{"profile", "remit"}`, default
  profile `reader`), `supplement_chars` (default 300000); `pce_seconds` in
  `allowances` (default `edit_seconds`).
  `critic` may add `pass_score` (1 to 10): a critic review at that score or above passes the gate even when it
  asks for revisions, which then go to the editor as findings; without it the critic can ask for polish on every
  pass and the editor is never reached.
- `refusal_fallback`: optional route (`{"backend", "model", "effort"}`) for one more attempt when a provider's
  safety filter refuses a call (OpenAI's biological-risk filter refused julien-2's chemistry pairs), e.g.
  `{"backend": "claude", "model": "claude-opus-5-5"}`. A refusal on the fallback stands.
- `actionability`: `true` adds a last stage after editing: one tool-less assessor call reads the papers, the
  ledger and the edited note and answers `ACTIONABLE`, `NEEDS_INPUTS` or `NO_CASE` with the evidence, the
  missing inputs, the next experiment and what would falsify the case (`threads/<pair>/actionability.json`, on
  the operator page). The deployment's rubric is `prompts/actionability.append.md`; route it with the
  `actionability` stage.
- `paper_reviewers`: 1 (default) to 3 independent paper reviews per round, as a programme committee: the paper
  is accepted only when every reviewer accepts, the author answers all their findings, and each reviewer can be
  routed apart (`review/reviewer-1`, `review/reviewer-2`). `pathfinder paper` runs pairs side by side up to
  `seats`.
- `paper_review_search`: `true` gives the first paper reviewer web search (read-only tools, WebSearch and
  WebFetch) and the duty in `prompts/review-search.md`: look for closest prior work under neighbouring
  terminology and among the papers citing both Q and P, and decide AMEND on a missed closest work or an
  overclaim. Default `false`: reviewers then judge the related work from the author's `paper/search.md` alone.
- `presentation`: `true` sends every accepted paper through the presentation pass (below), in the runner and
  in `pathfinder paper`; `pathfinder present [PAIR] [--restart]` runs it by hand. `presentation_checkers`: 1
  (default) or 2 checkers, their findings united; `presentation_cycles`: 0 to 2 (default 2) correction cycles.
- `release`: `{"disclosure": "path", "author": "optional"}` for `pathfinder release`: the operator's AI-use
  acknowledgement, in plain language (a line starting with `#` is a note and dropped; `\cite{Q,P}` cites the
  two source papers). The export refuses while the file holds the placeholder `TO BE CHOSEN`.

### Papers before research

Every agent with tools or file access receives the same paper-pool rule (a call
with neither cannot open or fetch a paper, so it gets none): check locally first; on a miss,
download LaTeX source into the pool if available; only when LaTeX is unavailable,
download the PDF. The pool may convert that PDF with `pdftotext` once and retain
both the original and the text for later requests. Agents use the helper instead
of downloading separate copies into their own folders.

- When a thread opens, before any agent starts and outside every allowance,
  the engine fetches its two papers, the papers their bibliographies name (by
  arXiv id or DOI), and the papers citing both (`novelty_citers`), up to
  `prefetch_limit`, into the cache, copies the two into `inputs/` and lists
  the rest in `inputs/library.jsonl` (id, title, path, why). `pathfinder
  prefetch [PAIR ...]` does the same for the whole shortlist at once, before
  research, without opening threads.
- An available arXiv LaTeX source is flattened (latexpand, else a
  plain inlining of `\input` and `\include`); text from a PDF only for an
  e-print that holds no LaTeX. A DOI, a URL or a title is resolved to the
  paper's arXiv version first (Semantic Scholar; `SEMANTIC_SCHOLAR_API_KEY`
  when set); a paper not on arXiv is the text of one open PDF. Every paper is
  fetched under a process lock and its DOI, title and URL aliases are kept
  (`aliases.jsonl`, a reference not found asked again after a week). A temporary
  source-server error does not trigger PDF fallback. A failed LaTeX flattener
  falls back to source inlining, not PDF conversion. Cache lookup prefers LaTeX
  across all configured directories. PDF text carries a record that LaTeX was
  unavailable; an older extraction without that record triggers a source lookup
  and is left intact.
- Every role gets the reading rule. Agents with write tools also get the library and the thread's copy
  of the service, `.pathfinder/paper_source.py REF`, which answers a hit at
  once and fetches a miss once for everyone; such calls may write the cache
  directory (`--add-dir` for both CLIs, a write entry in a filesystem
  profile), and nothing else outside their workspace. Restricted reviewers keep
  their existing read scope and report missing sources instead of downloading.
- `health` and `playbook` name threads opened before this, which read
  abstracts or have no library; `pathfinder sources PAIR --into-inputs` adds
  the full texts and the library beside their files (recorded in
  `inputs/added.json`; the full text is then read first), refused while the
  thread is held.
- Collection removes the papers agents downloaded into their folders in
  finished threads (a PDF they did not build, the pdftotext text of one),
  never a file a ledger or note cites; from a frozen bundle the removal is
  recorded in `branches-pruned.json`, so the bundle still verifies.
- Tests run with `PATHFINDER_OFFLINE=1`: the cache answers, nothing is
  downloaded.

### The build stage

A deployment whose product is more than a note (statarb's is a trading rule)
can have the research agents build it, after edit, on the same thread. The
stage is off unless `campaign.json` has both of these:

```json
"build": {"product": ["rule.py", "feeds/*.json"], "rounds": 3,
          "description": "a paper-trading rule in the deployment's format"},
"extensions": {"path": "deploy", "build_check": "checks:run"}
```

It runs for a thread that ended DRAFT, once its note is edited:

1. **Brief.** The consolidating role reads the ledger and the peers' folders
   and writes `build/brief.md`: sources that worked and failed, parameters,
   reusable scripts by path, dead ends. The verifier reviews it once and may
   ask for one correction; a brief refused twice pauses the stage. The brief
   is then frozen.
2. **Rounds.** The proposer writes the product in `build/product/`. The
   engine then runs the deployment's check on it, once per round, and the
   verifier reads the product and the check's result and decides `ACCEPT`,
   `ITERATE` (one action) or `PAUSE`. The verifier cannot run the check.
3. **The gate.** The candidate is the set of files `product` declares, and its
   hash covers exactly those. Each check result is a line of
   `build/checks.jsonl` against that hash; the latest result for a hash
   counts. An `ACCEPT` stands only when that result passed. Otherwise it is
   recorded as overridden and taken as `ITERATE`, with the check's summary as
   the action.

The check is trusted deployment code, called as
`build_check(campaign, unit, product_dir)`. It returns `{"passed": bool,
"summary": str}` and optionally `"inputs"` (an object fixing what it ran
against), `"details"` (a file inside `build/`) and `"final"`. A failure
marked `final` pauses the stage without a verifier call: use it for a result
further rounds must not try to remove, such as a backtest that ran correctly
and lost. A pass is never final. A check that raises, returns anything else
or changes the candidate blocks the stage and uses no round.
Raise only when the check itself could not run, such as a source that is
down. An error that the candidate causes, such as a server refusing a
malformed request the rule makes, is the candidate's defect: return
`passed: false`, or the stage blocks on something only the builder can
repair. Files the builder writes beside the declared product files are
outside the candidate's hash, so an acceptance does not cover them.

`pathfinder build UNIT` opens a run like any dispatching command: a changed
`build` section, prompt or check extension since the last run is refused
without `--accept-change "reason"`, and the stage's receipts name the run.

`build/build.json` holds the status: `running`, `accepted`, `paused`,
`blocked` or `stopped`. `ITERATE` with no round left pauses the stage;
`pathfinder build UNIT --grant N --reason "..."` adds rounds.
`pathfinder build UNIT --reopen --rounds N --reason "..."` (or
`--reason-file FILE`) is a different command, for a correction that comes
from outside the stage after it finished, such as a deployment's own
acceptance test refusing an accepted product for a fault the builder can
fix. It applies to an accepted stage and to one the verifier paused; a pause
on exhausted rounds is a grant's case, and a final check result or a blocked
stage is not reopened. The acceptance is withdrawn, the builder gets the
reason as its task for N rounds, the verifier reads it with the rounds so
far, the brief is kept, and the check and the verdict run as in any round.
The stage's history keeps the reason and the digest of the product that had
been accepted, and a `build_reopened` event is written. The command only
changes the state; `pathfinder build UNIT` or the runner then runs the
stage. A grant sets no verdict aside; a reopening does, so whatever a
deployment did with the accepted product is its own to hold or undo, and a
deployment that reopens from its own reviewer bounds that loop itself.
`pathfinder build UNIT` resumes a stopped stage or retries a blocked one at
the step it reached, and the runner takes a stopped one up again by itself.
The stage cannot change the research status, the note, the edit record, the
frozen brief or its own record: each is restored after a model call that
changed it, and `build.json` lists what was restored. The `consumer`
extension runs after an acceptance, and not for a stage that ended otherwise.

The roles are `build` (proposer), `build_verify` and `build_brief`, with the
prompts `build.md`, `build_verify.md`, `build_brief.md` and
`build_brief_review.md`, which a deployment is expected to replace or extend.
Without routes of their own they follow `peer`, `verify` and `consolidate`.
Their prompts are built from the brief, the note, the stage's rounds and the
latest check, within `prompt_budgets`; the research ledger stays a file to
search. Allowances: `build_seconds`, `build_verify_seconds`,
`build_brief_seconds`.

### The presentation pass and the release

Reviewers accept a paper for its science; whether a reader can use it is a
separate state. Accepted papers reached release with unbound notation,
pipeline labels in the prose (Q, P, ledger), ledger comments in the source
and minor findings left open (nobel's pilot on two accepted papers, 18
October 2026). The paper's states are ACCEPTED (science), CLEARED
(presentation, tied to the sha256 of the manuscript cleared) and RELEASED
(export passed); an amend afterwards starts again from ACCEPTED.

The pass works in `paper/presentation/` and never changes the accepted
`paper/paper.tex`:

1. The editor (stage `present`, actor `editor`) reads the full text of both
   source papers (from the source cache; the abstract only when a paper has
   none), the minor findings the ACCEPT left open, the
   manuscript and its BibTeX, never the ledger. It binds notation, removes
   pipeline labels, calibrates background on the source papers, states the
   question and the result first, frames the paper faithfully, may propose a
   title, and applies or dismisses every open finding with a reason, marking
   "needs lookup" what needs a search and "out of scope", with its reason,
   what asks to change a pipeline file (search.md, the ledger). What needs a choice of meaning it
   escalates instead of guessing.
2. A lookup (stage `present_lookup`, web search) closes the "needs lookup"
   findings from the records it reads.
3. A fresh check (stage `present_check`, actors `checker`, or `checker-1`
   and `checker-2` with two) reads the manuscript, the change log and the
   open findings only; it tells an unclear sentence (kind `unclear`, a reword
   fixes it) from one whose meaning is wrong. In the pilot a second model family alone was too
   lenient on meaning and claims: route at least one checker to a strong
   model.
4. Meaning and claim findings and the escalations go to one targeted review
   call (stage `review`, actor `claims`) that reads the accepted paper too:
   confirmed (the accepted paper has the problem), introduced (only the edit
   has it), presentation (right but unclearly worded) or dismissed. A confirmed problem is amended automatically, once
   per paper: the findings go to `paper.amend` (an author round and a review
   round, logged in `paper.json` as `presentation_amends`), and the pass
   starts again on the new accepted paper. A second confirmed problem stops
   at RETURNED with `paper/presentation/amend-findings.json` ready for
   `pathfinder paper PAIR --amend`.
5. The remaining findings, with the unclear sentences and the introduced
   and presentation items, get up to `presentation_cycles` corrections
   (actor `corrector`): definitions and rewording only. A guard compares the
   corrected manuscript with the one before it sentence by sentence and
   discards the correction when an accepted sentence loses or changes words
   (unless it is restored to its accepted wording, or an unclear finding
   quotes it; the recheck then reads each such sentence before and after)
   or when inserted text
   cites, names an author of the bibliography, brings a new number, refers
   to a numbered theorem or section, or displays a formula.

The pass ends CLEARED, RETURNED, or PAUSE-ON-PRESENT (findings left at the
cycle limit, a refused correction, a problem the edit introduced, an open
finding not closed); `status`, `state` and `playbook` show it.

`pathfinder release PAIR` exports the cleared manuscript, while its sha256
is the one cleared, to `paper/release/` (paper.tex, references.bib,
paper.pdf): the standard article class without the pipeline's banner,
headers and status block; every comment removed without leaving a "%"; the
ledger pointers moved to `paper/provenance.json`, which is never published;
keys renamed to author initials and year; the acknowledgement as a section
of its own. A leak check reads the source and the PDF text for `pathfinder`,
ledger, verdict, pair ids, peer names, process words (DRAFT, ITERATE, round
n), "branch" in process phrases and Q or P used as a paper's name; the
acknowledgement is exempt so that it can name Pathfinder. A hit or an
undefined citation refuses the release and the paper stays CLEARED.
- `novelty_stage`: `true` adds a novelty check between consolidate and verify in an EVA thread (the joint
  thread of a composable campaign; branches are unchanged). One fresh call with web search and read-only tools
  reads the note, the titles and abstracts of Q and P and, with `novelty_citers` (a path inside the
  campaign with `{pair}`, such as `sources/citers/{pair}.md`), a list of papers citing both, registered as a
  source of its pair so a ledger entry citing it by that path resolves; never the ledger or
  the full papers. It returns a JSON report (per result `known`, `partly_known` or `new` with the closest work,
  `missing`, `overclaims`, `queries`), kept in `threads/<pair>/<pair>.novelty.json`, and verify reads it as
  evidence (`prompts/novelty-evidence.md`). Each missing work and overclaim is graded `essential` (it changes or
  limits the novelty or scope of a result the note presents as new) or `background`, conceded overclaims are left
  out and empty lists are a valid outcome; verify decides REVISE on essential items only, and background items
  go with a DRAFT to the paper stage, which checks the literature again. A check of a repaired note receives
  the previous report and returns `previous` (each earlier item, addressed or not), adding a new item only when
  it is essential. Each record keeps its `counts` (essential and background, for `missing` and `overclaims`),
  and the verdict that read the report carries the same `novelty_counts` beside its decision and action in
  `<pair>.verdict.json`. The check runs again only when the note has changed. A check that
  fails or cannot be read never blocks verify: the record and verify's prompt say there is no report. Allowance
  `novelty_seconds` (default 900), route `novelty`, overlay `prompts/novelty.append.md`.
- `paper PAIR --amend FINDINGS.json` takes a JSON list of findings in `review.json`'s schema (`id`, `severity`,
  `where`, `issue`, `fix`; `issue` required), or an object with `findings` and an optional `summary`. They are
  recorded in `review.json` as a round with `"source": "outside"`, the author answers them (with web search),
  and the reviewers check each was answered. An interrupted amend resumes with `pathfinder paper PAIR`.
- `prompt_budgets`: per stage (or `default`) character budgets for the prompt the context builder assembles;
  above it, ledgers are projected first (findings, corrections, objections and ideas in full; superseded rows
  point to the row that replaced them; ready markers, intentions and reviews shortened, each cut marked; about a
  quarter smaller on nobel's ledgers), then the largest sections become references (for an agent with tools) or
  digests. The `context_built` event records each projected section with its full size and sha256, and a
  review stays bound to the full ledger.
- `gc`: `false` turns off the clean-up each finished cycle does (LaTeX by-products, call working directories,
  prompt copies in retained responses; receipts keep commands with shortened outputs). Installs (peers'
  virtual environments, bytecode, package caches such as `uv-cache` or any folder with a `CACHEDIR.TAG`,
  `node_modules`) go as soon as research ends, also in a `--research-only` run; a frozen bundle keeps its caches. A `.log` or `.out` is a by-product only beside its `.tex`, so a script's run log stays, and a file
  a ledger or note in the thread cites is never removed. Each `garbage_collected` event names the paths it
  removed. `pathfinder gc [--dry-run]` applies it to finished threads (installs only where research has ended
  but editing has not) and older receipts.
- `parent`, `extensions`, `deployment`, `stub`: see "One engine, many
  deployments" below.

When a call meets a subscription's usage limit, every campaign's calls to that provider (codex or claude) wait
until the reset time the provider gave (an hour when it gives none), then go on; `pathfinder health` shows the
pause and `pathfinder pauses [--clear NAME]` lists or clears it. A limit on one model ("You've hit your Fable
limit") pauses the calls to that model only, under the name `claude@<model>`: calls to another model of the same
provider go on. For a Claude call the reset time is the one its stream reports, since the message gives an hour
without a date; the receipt keeps it in `provider_limit` and in the failure's `reset_at`. The campaign whose
call met the limit is stopped, as for any usage limit. A pause lasts until that time even if the limit is
lifted earlier (credits bought), so clear it by name in that case. A Claude call with a reply contract ends with
the schema and a JSON-only rule, since Claude's CLI does not enforce a schema.

A route may name substitutes for its model, and the campaign a rule for usage limits:

    "routes": {"peer": {"backend": "codex", "model": "gpt-6.3-astra", "effort": "high",
                        "substitutes": [{"backend": "claude", "model": "claude-fable-5-2", "effort": "high"}]}},
    "limits": {"switch_at": 0.9, "when_none": "end"}

- **Substitutes.** Each names its backend and model (effort optional); they are tried in order. Before each call
  the engine takes the first model of the route with no usage limit on record. A call that meets the limit is run
  again on the next model: its failed receipt stays, the unit does not fail, and no `stop.json` is written while
  another model of the route can serve. The choice is made between two calls, never inside one.
- **`switch_at`.** A share of the usage window, above 0 and at most 1. A model whose last call reported that share
  or more gives way to the next model that has not; when every model without a limit is past the level, the
  first of them is used until its limit. Claude reports the share in each call's stream; the receipt keeps it in
  `provider_usage` (`share`, `reset_at`, `type`). The share is that of the window the stream names for the call's
  model, and Claude names a model's own window only once it is about three quarters used. The Codex CLI's
  stream was not seen to report a share, so a Codex model gives way at its limit only.
- **Return.** A model's limit and share are forgotten once its reset time has passed, so the next call takes it
  again. `pathfinder pauses --clear NAME` does it earlier.
- **Record.** A receipt of a call run on a substitute has, in `route`, `substituted_for` (`backend`, `model`) and
  `substitution` (`reason`: `limit` or `share`; `share`; `reset_at`). A `model_substituted` event is written.
- **Independence.** Refused when the campaign is loaded: a substitute of `verify` (or `build_verify`) that is a
  model `peer` or `consolidate` (or `build`, `build_brief`) can run on, first or substitute, and a writer's
  substitute that is the verifier's own model.
- **A stage that must keep its model** declares no substitute: scan scores of two models are not on one scale.
- **`when_none`.** What a call does when no model of its route can serve it. `wait`, the default, is the
  behaviour described above: the call waits for the model that resets first, and a limit met with no substitute
  left stops the campaign. With `end` the call is refused at once and the unit is left stopped, not failed; no
  `stop.json` is written; a research run admits no further pair; and the command ends with exit status 75 and a
  line that gives the reset time. The same command, run after the reset, goes on by itself.

Declared substitutes are part of the campaign, so a change of model at a limit asks for no `--accept-change`.

## Stops, guard, failures, reconcile

- `pathfinder stop` writes `stop.json`. A running scan finishes its current
  call and exits; a running research loop stops admitting, lets calls in
  flight land, writes their checkpoints and exits. `stop --clear` removes the
  marker; the next `research` resumes every thread at its recorded stage.
- The budget guard runs before every admission: known cost, plus
  `call_estimate_usd` for each call in flight and each call that opened a
  session and whose cost is unknown, must stay under `budget_usd`, otherwise it writes the stop marker itself.
- A call that produces no session within 60 seconds, plus a second per
  5 KB of prompt, is a transport failure, and so is an agent CLI that cannot
  be launched: a receipt with no usage and no cost, the thread is marked stopped.
  Session-started timeouts also count as operational failures. The first failure
  observed by the research scheduler sets `health.json`, stops admissions, and
  drains active work before exiting nonzero. There are no automatic health probes.
  Editor failures propagate too; terminal research with unfinished editing stays
  pending. An explicit `research` invocation resumes it without repeating research.
  The previous failure remains in `failures.jsonl` and the new run's metadata.
- Threads are locked by a pid file. `pathfinder reconcile [pair]` names the
  one safe action for a thread (start, resume peers, run consolidate, run
  verify, or nothing) and `--apply` performs it. `--repair-only` makes only its state repair and calls
  no model, for a deployment that resumes through its own command.
  `pathfinder reconcile [pair] --retire-orphans` retires orphaned call records: a record in `active-calls/`
  whose runner and child are dead, as a runner that ends with its agent session leaves them (only a returning
  call removes its record). Each is removed and kept as a `call_abandoned` event with its attempt, run, child
  and whether a receipt counts its usage. Without a pair every such record is retired, with one only that
  pair's. It touches no thread, so it is safe while another runner holds the campaign; `--apply` and
  `--repair-only` retire them too before acting. A record with a live runner or child, or with no recorded pid,
  stays, and `pathfinder health` keeps warning about it.
  A dead call whose journal in `transport-evidence/` shows it reached a model is not only retired: it gets a
  receipt with outcome `interrupted`, its seconds up to the journal's last write and the estimate described
  under `budget`. This is done by the retirement above and also, without a command, whenever a runner takes
  the campaign, so a killed engine's calls are counted by the next run. A Codex peer is left to
  `recover-orphan`.
- `pathfinder reopen PAIR --grant repair|round|extend --reason TEXT [--note TEXT]` gives a finished EVA thread
  (the joint thread under the composable scheme) one more step. PAUSE-ON-REVISE takes `repair`: consolidate with
  the verifier's last corrections, then the novelty check, then verify. PAUSE-ON-ITERATE takes `round`: one more
  peer round from the verifier's last action. PAUSE takes `round` with a required `--note`, added to the ledger
  as an `operator` entry (any grant may carry one). DRAFT takes `extend`: one more peer round aimed at the target
  the required `--note` states, then consolidation, the novelty check and verify; its edit, actionability answer
  and paper (accepted or not) move to `reopened/<n>/` first and the thread keeps them as `prior_result`. A grant
  that does not fit the ending is refused, and so is a repair or round on a thread with a paper, or an extension
  while the paper is being written or reviewed. The verdict that follows ends the thread whatever it decides:
  one grant is one verdict. After an extension a DRAFT is edited afresh and may get a new paper; any other
  ending leaves the earlier DRAFT and its paper as the thread's result. The reopen is appended to
  `threads/<pair>/<pair>.reopen.json` (time, grant, reason, note, the ending it left, what it archived, the
  engine at that moment); verdicts, ledger and novelty reports are appended to; the earlier edit and
  actionability answer move to `reopened/<n>/`, so the new outcome is edited afresh. A pair missing from
  `shortlist.json` is listed again, marked `reopened`. The runner reaches the pair on its next pass (`research
  --pairs PAIR` runs it alone), under that run's own record of its engine. `status`, `state` and `playbook`
  show reopened threads, an open grant and, after an extension that did not end DRAFT, the earlier result kept.

### Cycles, recovery and failure reports

Every deployment's `AGENTS.md` gives its apex agent two local instructions, and the agent follows them rather
than writing its own scripts or controllers:

- **The cycle instruction**: the one command that runs a cycle (for proofTree, `prooftree run --cycles 1`; for a
  plain deployment, `pathfinder research` on its next pairs), launched detached (see "Launching long runs").
- **The recovery instruction**: how to bring a stopped or blocked run back, for this deployment: which
  `--root` `pathfinder reconcile` and `playbook` read to name the safe action, and the command that applies it.
  A deployment that wraps the engine's transport (proofTree's sandbox) runs `pathfinder reconcile <pair>
  --repair-only`, which makes the action's state repair (supersedes a request, strips a failed reply, lifts a
  block) and calls no model, then resumes through its own command; `reconcile --apply` would call models
  outside the wrapper.

When the recovery instruction brings the run back, the agent logs it locally (the deployment's operator log)
and goes on. When it does not, the agent writes the failure up for the engine's maintainer, as below, and waits
for the engine fix: it does not script around the failure. A run outside these two instructions is a steered run,
made only when the user names it, and recorded as steered.

### Failure reports for the maintainer

A failure the local recovery instruction cannot resolve goes into the deployment's failure packet for the
engine's maintainer, `operator-log/<campaign>/pathfinder-failures/`, written when it is diagnosed:

- `README.md`: an index table, one row per report, with its classification, impact and current handling.
- One file per distinct failure, `PF-NN-<slug>.md` for a confirmed engine defect and `OBS-NN-<slug>.md` for
  everything else (an agent's command mistake, a benign exit, a provider timeout, an external tool's warning).
  Repeated identical errors are one report with a count.
- Each report gives: what happened, when (UTC) and where (campaign, pair, branch, stage, actor); the
  classification and whether it is confirmed or suspected; the exact error text; the evidence (receipt and call
  ids, retained request paths, event indices); the engine code involved, when known; the local workaround, if
  any; the recommended correction; and a regression that would pin it.
- `evidence.json` holds the machine-readable evidence the reports cite.

Keep engine defects, agent mistakes and benign events apart, so that one bad night does not read as one
undifferentiated engine bug. Never edit the engine to work around a failure. The maintainer reads the packet,
fixes in a release, and the deployment resumes through its recovery instruction after upgrading. proofTree's
planar packet (October 2026) is the model.

### Launching long runs

Start a run that must outlive the shell or agent session launching it detached, in its own session and
process group, with its output in a log:

```sh
uv run python -m pathfinder.detach CAMPAIGN/logs/research.log -- uv run pathfinder --root CAMPAIGN research
```

It prints the run's pid. A runner started inside an agent's tool session (Codex, Claude Code) belongs to that
session's process group and goes with it, calls and all, without recording a failure: when the session ends or
times out, and also when the agent's daemon restarts, which a well-behaved agent turn does not control
(proofTree S21, 8 October 2026: a Codex daemon's graceful restart took the controller and its watcher).
The runner records how it was launched (`launch` in `runner.json`: parent, process group, session) and warns
when it shares an agent tool session's group. When a runner vanishes, `pathfinder health` says it ended
without recording a failure and, when it was launched in its parent's group, names the parent; the playbook
asks the apex agent to check for live children and reconcile.

### Five-minute supervising-agent audit

Run `uv run pathfinder --root CAMPAIGN health --json` at each audit, or omit
`--json` for a short human-readable view. This command is read-only. It exposes
the research runner's identity and heartbeat, active model calls with exact
pair/stage/actor and child PID, nominal deadlines, last successful call,
completed-investigation progress, unfinished editing, and recent errors with
paths to the evidence. Compare snapshots: a heartbeat or a completed model call
does not establish scientific progress. Repeated calls on the same stage can
still indicate a livelock. Old campaigns without instrumentation report unknown
runner liveness rather than healthy status.

The supervising Astra agent owns diagnosis, intervention, and the incident
ledger. The optional session-local timer below supplies its clock; nothing is
installed as a permanent service. At each
audit, inspect warnings and changes since the previous snapshot. A missing PID,
heartbeat older than five minutes, or overdue call is evidence for investigation,
not an instruction to kill a process. PID reuse, slow tools, and host suspension
can complicate interpretation. The deadline is the requested call allowance;
the existing transport's startup and cleanup can overrun it. The audit exposes
that overrun rather than promising a hard termination bound.

After a confirmed crash, inspect orphaned calls and any surviving child processes
before restarting. The research runner uses an exclusive OS lock, released on
process death, and refuses restart while recorded call owner or child PIDs remain
alive. Do not remove an active-call record to bypass this check. Descendants and
PID identity still require operator inspection before termination or restart.
Standalone `edit`, `paper`, and `reconcile --apply` commands retain their existing
coordination rules; do not run them concurrently with a research runner.

Record each intervention in the supervising agent's incident ledger: campaign
and run ID, detection time, evidence paths, observed versus suspected cause,
action taken, and the later evidence that progress resumed. `failures.jsonl`
records runtime errors, not the agent's diagnosis. Clear an operator stop with
`stop --clear` only when resumption is intended, then run `research` explicitly.
No five-minute audit schedule is enabled merely by adding this command.

### Campaign-scoped supervision session

From this checkout, launch the runner and its timer together:

```sh
uv run python -m pathfinder.supervise \
  --root /absolute/path/to/campaign \
  --scope 'Research and readable editing for the selected pairs' \
  --resume-command 'uv run pathfinder --root /absolute/path/to/campaign research' \
  -- uv run pathfinder --root /absolute/path/to/campaign research
```

The start command follows `--`. The resume command is parsed as arguments and
executed without a shell. For a campaign that includes author/reviewer stages,
supply its full pipeline launcher and resume command and name those stages in
`--scope`; research completion alone is not full pipeline completion. Preserve
a frozen experiment's launcher and engine rather than substituting this example.

The timer is a foreground process for this campaign session, not a desktop task,
cron job, or installed service. It launches GPT-6 Astra through
[Codex non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode)
at five-minute intervals, with an earlier audit when its original runner exits.
Each audit receives saved snapshots and process evidence; the incident ledger
carries context between audit invocations. Audits are serial, missed ticks are
skipped, and the timer ends when Astra reports completion or needs operator input.
It refuses a completion report that conflicts with a recorded live runner/call.

Keep the terminal session and Mac available. `--interval` defaults to 300 seconds,
`--audit-timeout` to 240 seconds, and `--hours` to a six-hour session ceiling.
These limits bound the timer's activity, not model billing. A timed-out or failed
audit ends supervision visibly; it does not kill the campaign runner. Ctrl-C
requests a campaign stop and ends the timer; active work may still be draining.
A killed timer or sleeping host does not provide an independent watchdog.

An audit also runs as soon as something needs attention, without waiting for
its tick: a stop, a failed call, a unit that blocks or stops, the run ending
(read from `events.jsonl`; the session records what woke it in `woken_by`).
The audit can run on its own credentials and model, independent of the
workers': `"supervisor": {"codex_home": "~/.codex-apex", "model": "...",
"codex": "/path/to/codex", "env": {...}}` in `campaign.json`.

### Local failure alerts and supervision handoff

Runner failures, blocked research, and supervision ending with `needs_operator`
write `alert.json` and append `alerts.jsonl`, print a terminal alert, and attempt
a macOS desktop notification without calling a model. Thus failed model
authentication does not prevent the timer from alerting. Desktop delivery is
best effort: macOS notification permissions and Focus settings may hide it.
`submitted` means the notification command succeeded, not that the user saw it.
Other platforms retain the terminal and file alerts. Disable desktop attempts
with `"notifications": {"desktop": false}` in `campaign.json`.

This is not an independent watchdog for a killed timer or a sleeping host.
Notification failures are recorded and do not mask the original pipeline error.
No email, network notification service, or background system service is installed.

Extend an active watch without relaunching research:

```sh
uv run python -m pathfinder.supervise --root CAMPAIGN --extend-hours 6
```

The request targets the current session only. Check `extension_id` and
`deadline_at` in `supervision/latest-session.json` to confirm it was applied.
The timer checks between audits and at most five seconds apart while waiting;
an ongoing audit must finish first. Request extensions before the deadline.
An expired or failed watch requires a new session, not an extension request.

If research is still running after its watch ends, inspect its recorded PID and
process identity, then attach a new watch without starting another runner:

```sh
uv run python -m pathfinder.supervise --root CAMPAIGN --attach-pid PID \
  --hours 6 --scope 'Research and editing for this campaign' \
  --resume-command 'uv run pathfinder --root CAMPAIGN research'
```

Attachment requires a PID matching campaign evidence and available process
identity information. It pins that identity while watching, refuses an active
timer or stop marker, and does not signal or launch the attached runner.
The explicit PID still needs operator inspection, especially for legacy records
or possible PID reuse before attachment. For an exited runner, use the normal
start/resume command instead. Include author/reviewer stages in scope and the
resume command when the campaign runs a full pipeline.

### Saved verdict repair

An explicitly authorized supervisor can use `--allow-verdict-repair`, or an
operator can run:

```sh
uv run pathfinder --root CAMPAIGN repair-verdict Q1P1
```

This repairs only illegal JSON string escapes in an existing completed PAUSE
or DRAFT verifier reply with a reason and null action. It matches the saved
reply to its receipt, preserves the raw reply and research note, records
before-state and hashes under `supervision/repairs/`, and logs the intervention.
It makes no model call, changes no judgment, and leaves editing/paper work for
the normal resume path. Live owners, active calls, stops, duplicate round
verdicts, ambiguous content and unsupported verdict transitions are refused.
Inspect descendants before repair. If interrupted between checkpoint writes,
use the preserved before-state for explicit reconciliation rather than bypassing
the duplicate-round guard.

The reference checks look up every arXiv identifier an entry names (an eprint field, an arxiv.org address or
an `arXiv:` tag, old-style ones included; a journal version merging two preprints may name both) and compare
titles. A title matches when most of its words are shared, or when all the words of one title, at least three,
are in the other (a shortened, subtitled or journal title); TeX macros are not words. A title that differs while
at least half the entry's authors are the arXiv record's authors is reported as a renamed paper and does not
fail an edit or a paper; a different title by other authors does, as a wrong identifier would. An edit blocked
by a check that now passes finishes with `pathfinder edit PAIR`, which accepts the existing note without an
editor call when it builds and its checks pass.

Accepted papers and completed edits may still carry unresolved reference checks.
These remain visible in `health --json` and its text warnings; acceptance does
not silently certify a failed external lookup.

### Shared engine used by statarb

The sibling statarb adapter, `arxiv_drip/research_protocol.py`, freezes this
repository's `pathfinder/` package and prompts into each new investigation by
default (or uses its configured `pathfinder_root`). No second maintained engine
needs copying. New jobs therefore inherit these fixes; existing frozen jobs do
not. Its paper-to-strategy dossier, subscription accounting, persisted sessions,
data contracts and trading controls remain statarb-specific. Merely inheriting
supervision commands does not enable an Astra timer in statarb's worker.

The local transport now distinguishes recoverable reconnect events from terminal
failure: a successfully completed turn and successful process exit can clear a
transient error, while raw events remain in the receipt. A terminal failure,
nonzero exit, timeout, or absent completion event still fails the call. This
adopts statarb's final-outcome discipline without importing trading behavior.

Evidence lives under `supervision/`: `latest-session.json`, a session directory
with runner logs and state, per-audit before/after snapshots, filtered process
evidence, agent event logs and structured results, and `incidents.jsonl` written
by Astra. A campaign-level timer lock prevents overlapping supervision sessions.
The audit stays sandboxed. If the timer cannot obtain process evidence, or the
audit lacks permission to perform a safe recovery, it must ask the operator.

The reusable audit instructions are in [prompts/supervisor.md](prompts/supervisor.md).
Assign the campaign directory and its documented resume command when creating
the task. The [scheduled-task documentation](https://learn.chatgpt.com/docs/automations?surface=app)
places task management in the desktop app or web, not the Codex CLI. A task
auditing local campaign files needs access to this checkout and those files.

For an isolated recovery drill, `tests/supervision_trial.py` accepts `prepare`,
`crash`, or `resume`, followed by an empty test directory for preparation or the
prepared directory thereafter. The drill runs the real research scheduler with
a deterministic editor double: `crash` exits the runner with code 23 during
editing, and `resume` finishes only that fixture stage. It produces no scientific
result or model calls. An agent audit can diagnose the failure and record an
incident before invoking resume. This proves neither recurring task delivery
nor recovery of an arbitrary infrastructure fault.

## One engine, many deployments

statarb, in-repository experiments and other campaigns run this engine
rather than editing copies of it (see
[the plan](plans/2026-09-27-1809-single-engine-deployments.md)). A deployment
adjusts it only through:

- settings in `campaign.json`;
- prompt overlays and a `styles/` directory, as above;
- extensions named in `campaign.json` and loaded from the deployment's own code:
  `"extensions": {"path": "deploy", "admission": "mypolicies:budget",
  "snapshot_extra": "mymonitor:extra", "transport": "mydispatch:execute"}`.
  A `transport` extension is a deployment's own dispatcher: the engine still
  admits each call, records it and writes the receipt. A `panels` extension,
  `panels(campaign)`, returns the deployment's own boxes for the operator
  page, drawn in the page's designs by `kind`: `"table"` (`columns`, `rows`),
  `"cards"` (`cards` of `status`, `badge`, `meta`, `title`, `summary`, `issue`,
  `actions`; `"grid": true` for a card grid), `"metrics"` (`items` of `label`,
  `value`, `small`) or `"pipeline"` (`stages` of `title` and `states` of `key`,
  `label`, `count`). Cells and actions are text, numbers, `{"text", "href"}`
  with an `https` link, or `{"text", "pdf"}` with a PDF's path (`{"text", "open"}` for an HTML page such as a dashboard), which the page
  opens in the operator's own viewer (as it does a unit's PDF). Every box on
  the page can be collapsed; the browser remembers which. `consumer` and `failure_rules` are
  described above, and `build_check` under "The build stage". Extension code is trusted; the engine validates what it
  returns. Each deployment's modules need unique names.

**Admission.** Every model call is admitted inside an engine-owned
reservation. Under one lock the engine checks the campaign's stop marker and
its parent's (`"parent": ".."` in a child campaign), asks the admission policy,
and reserves. A policy returns admit, defer or stop;
`pathfinder.admission:budget_per_call` is built in. A refused call gets a
receipt with outcome `refused` and no cost, and is a stop, never a failure.

**Bounded runs.** `pathfinder research --pairs Q1P1 Q2P3` runs exactly those
pairs. `runner.run_pair` takes one pair through research, edit and, for a
DRAFT, the paper, resuming where it stands. `pathfinder coordinate
schedule.json` runs a fixed schedule of (arm, pair) entries across child
campaigns one pair at a time; the schedule is recorded in
`coordination.json`, and a changed schedule needs `--accept-change`. A
`"batch"` block (`deadline`, `max_units`, `max_consecutive_failures`) bounds
it. With `"next_unit": "module:callable"` (and `"path"`, relative to the
schedule, put on `sys.path` with the same safeguards as extensions), the
coordinator asks the deployment for each unit after the fixed schedule:
`next_unit(arms, progress)` returns `{"arm", "pair"}` or `None`;
`progress["done"]` lists the units run or found finished in this run.

**Shared seats.** Campaigns on one subscription name it:
`"account": {"name": "codex-main", "seats": 6}`. A call then holds one seat
of the account, across every process, from admission to its end; the pool
lives in `$PATHFINDER_ACCOUNTS` (default `~/.pathfinder/accounts`), one
reservation file per call, reaped when its process is gone. One account has
one seat count: a campaign naming it with another count is refused. A call
waiting for a seat emits `admission_deferred`. The account is the campaign's
own backend's: a call routed to another backend takes a seat of
`"accounts": {"claude": {"name": ..., "seats": n}}` when that names one for
its backend, and otherwise of no account (only `seats` limits it).

**Sources that throttle agents.** Every receipt counts the rate-limit answers
the agents met in their own tool calls (`source_limits`, arXiv for now): a
call made to the source that came back with its limit answer, never a file the
agent read that merely quotes one;
`pathfinder health` warns about the last 50 calls and the playbook gives the
apex agent an action.

**Measures and imports.** `pathfinder economy [--json]` gives the input tokens
by stage and by pair and the share a prompt cache served. `pathfinder
probe-vera --pairs ... --out DIR` builds sound and planted-flaw copies of
finished pairs (one quantity multiplied by three in one finding), gives each one
direct-EVA review, and reports how often Vera asks for more on each and how
often she corrects the planted value; it makes one model call per copy.
`pathfinder import-eva2 EXPERIMENT --out DIR` turns a julien-2 eva2 experiment
into a canonical composable campaign (see `pathfinder/import_eva2.py`).

**Run records.** Every command that calls a model takes campaign ownership
and writes `run.json` (appended to `runs.jsonl`): engine commit and a digest
of the files it loaded, deployment files and lock, extension code, resolved
settings, composed prompts, styles, TeX, corpus and ranking weights. Receipts name the run.
When any of these changed since the previous run the command refuses until
rerun with `pathfinder --accept-change REASON ...`; code edited on disk after
the process loaded it requires a restart.

**Frozen copies.** `pathfinder freeze DIR --ref engine-vX.Y` writes the
engine's runtime files at that commit; `pathfinder verify-frozen DIR`
compares a copy with the commit's own tree and reports verified, modified
or unverifiable.

**Model-free runs.** `"backend": "stub"` drives every stage with
deterministic replies and real builds, for contract tests.

**Releases.** `deployments.toml` lists every live deployment, pinned, as
supported or not yet supported. `uv run python scripts/release_check.py`
runs the suite with `PATHFINDER_RELEASE=1` and fails on any failure, skip,
missing or mispinned supported deployment, or change to the candidate
during the run.

## Receipts

Every call the transport attempts appends one line to `receipts.jsonl`,
including a CLI that cannot be launched, a call that never opens a session
and a call killed at its deadline. A receipt holds `v` (2), `at`, `thread`,
`stage`, `actor`, `backend`, `model`, `seconds`, `outcome` (`completed`,
`error`, `timeout`, `no session`, `launch failed`), `error`, and:

- `usage`: the provider's usage counters exactly as it reported them, or
  null when none arrived. On a call that did not complete they may be
  partial. The two CLIs count differently (Codex's `input_tokens` includes
  its cached tokens, Claude's does not), which is why the raw object is kept.
- `input_tokens`, `output_tokens`, `cache_write`, `cache_read`,
  `prefix_read`: the same counters under common names for the monitor. A
  counter that was not reported is null, never zero.
- `cost` in USD and `cost_basis`: `reported` by the CLI, or `priced` from the
  reported counters with the campaign's table, in which case `rates` holds
  the rates applied. A priced amount is an approximation: it ignores cache
  writes and any long-context tier. When neither is possible both are null.

Nothing in a receipt is an estimate. The guard's caution about calls of
unknown cost lives in the guard, which does not charge a call that never
reached a session. The monitor shows known cost and, beside
it, how many calls have unknown cost. Receipts without `v` predate this
format; in them a zero may mean unknown.

## Prompts

The prompts in `prompts/` are the place to tune behaviour: `scan.md`
(the two-axis judge), `peer.md` (the creative brief), `consolidate.md`,
`verify.md`, `author.md`, `review.md`, `editor.md`, `supervisor.md`, and for
the presentation pass `present.md`, `present-lookup.md`, `present-check.md`,
`present-correct.md` and `present-claims.md`, and for the build stage
`build.md`, `build_verify.md`, `build_brief.md` and `build_brief_review.md`. An
installed engine carries them inside the package. A campaign adjusts them
one file at a time: for role R, the campaign's `prompts/R.md` replaces the
engine's prompt, `prompts/R.append.md` is appended to whichever prompt
applies, and placeholders such as `{{ACTOR}}` are filled in last. Roles
without a campaign file use the engine's prompt.

The paper's reader knows nothing of how it was produced: `author.md` has the
author refer to each source paper by its authors and a citation, never as Q
or P, with bibliography keys from the first author's surname and the year,
and keep pipeline words (pair, ledger, peer names, branch, verdict, round)
out of the prose; `review.md` makes such a label a minor finding.

## The thread's context

Every stage of a thread runs with file tools in the thread's directory.
The researchers get links: the paths of the two papers and the ledger,
which they read as much as they need. The consolidator and the verifier
get the two papers, the ledger and the current account inline, in that
order, with the instruction last, and are pointed at the peers'
directories and the files the ledger cites, which they read themselves.
The consolidator returns the account in its response. The two papers and
the ledger entries already present are the same bytes for both and from
one round to the next, so a prompt cache can serve that leading part;
nothing depends on a cache hit.

Two switches in `campaign.json`, both off by default, put material in
front of the researchers' calls, with their brief
after it: `inline_papers` for the two papers, `inline_ledger` for the
ledger as it stood when the call began (the read command then starts
from its last entry). They are separate so that either effect can be
tested alone. Off by default because a researcher given the whole of both papers
reads all of it and tends to audit the papers rather than work the pair,
and on a long tool-using session the head is re-read on every turn, which
a cache makes cheaper but not free. Receipts record `cache_write`,
`cache_read` and `prefix_read` (the first turn's cache hit) so the effect
can be measured rather than assumed.

## Styles

The three LaTeX documents each load one style from `pathfinder/styles/`:
`pathfinder-note` for the consolidated note, `pathfinder-readable` for the
readable note, `pathfinder-paper` for the paper. Each loads the maths,
hyperref and url packages, opens the document with the pair, the two
papers' titles linked to their arXiv abstracts, the date of production and
the thread's state (its ending or round, and how many ITERATE and REVISE
so far), prints a running header with the kind, the pair and the date, and
provides the theorem
environments the prompts allow; the note style also has `\ledger{12, 15}`
for citing ledger entries. The opening block comes from
`pathfinder-meta.tex`, which the pipeline writes beside each document
before the agent is called and again after every verdict, so no agent
types a title-block value; the style reads it if present. The pipeline
puts the styles directory on `TEXINPUTS` for its own builds and for the
agents' shells, so a document only needs `\usepackage{pathfinder-paper}`,
a `\title`, and no other package. A campaign's own `styles/` directory is
searched first, by every build (edit, paper, restyle, the monitor) and by the
agents, so a deployment can replace `pathfinder-common.sty` or add a kind.

`pathfinder restyle` rebuilds every note, readable note and paper PDF of a
campaign with the current styles. Documents written before the styles
existed are built from a restyled copy in the scratch directory: the
packages and theorem environments the style provides are dropped, the
author and date are left to the style, and the plain bibliography style
becomes plainurl. The sources themselves are never rewritten, because every
verdict and review records the digest of the text it judged. The metadata
file carries each document's own production date, taken from the last
verdict, the editor's status and the paper's status. The monitor builds
notes the same way on demand.

## Departures from the agQSL instance

- One package, standard library only, with a terminal runner, optional
  bounded supervision, and local failure notifications; no required service.
- Receipts are the only spend figure; there is no separate cost model.
- Stops are always drains; there is no forced kill short of a second Ctrl-C.
- ITERATE loops automatically up to `rounds`; nothing waits for a human.
- The monitor is a live page served from the campaign directory, not a
  static HTML rebuilt on a schedule; `export` writes the same page with
  the state inline and every thread's documents beside it, so a campaign
  can be handed over as one zip. A "decision queue" table at the top
  lists every thread or stage waiting on a person, with reason, age and
  the one safe action. It renders TeX mathematics in ledger
  entries and verdicts written with `\(...\)`, `\[...\]` or `$$...$$`
  through KaTeX from a CDN when online; plain text otherwise.

## Your own deployment

Clone this repository and, with an agent (the repository's `AGENTS.md` and `RIGGING.md` tell it how to work
here), build a deployment for your own application without editing the engine:

1. **A campaign directory** outside the engine, with `campaign.json` from `campaign.example.json`: your models
   and `routes`, `account` for a shared subscription, `seats`, budgets, and the stages you want
   (`research_scheme`, `edit_scheme`, `actionability`, `paper_reviewers`, `paper_review_search`, `novelty_stage`).
2. **Your corpora**: `pathfinder fetch` for arXiv queries, or your own `Q.jsonl` and `P.jsonl` (one record per
   paper: `id`, `title`, `abstract`, optionally `text` pointing at a full text in the campaign). `pathfinder
   scan` and `select` make the shortlist, or write `shortlist.json` yourself.
3. **Your domain** in prompt overlays: `prompts/<role>.append.md` adds to an engine role's prompt (peer,
   consolidate, verify, editor, actionability, pce-*); `prompts/<role>.md` replaces it. Inputs a pair needs
   beyond its two papers go in `threads/<pair>/inputs/`.
4. **Your own code**, when settings and overlays are not enough: extensions named in `campaign.json` (admission
   policy, transport, panels for the operator page, failure rules, a coordinator's `next_unit`), kept in your
   repository.
5. **A frozen engine**: `pathfinder freeze engine --ref engine-vX.Y.Z` in your campaign and run with
   `PYTHONPATH=engine python -m pathfinder --root CAMPAIGN ...`, so a running campaign never changes engine under it; moving to a new release is a
   re-freeze and a run started with `--accept-change`.
6. **A stub run first**: `"backend": "stub"` drives every stage without a model call, to check your setup.
7. **A cycle instruction and a recovery instruction** in your `AGENTS.md` (see "Cycles, recovery and failure
   reports"): your agent runs cycles and recovers through them, logs a recovery locally, and reports what the
   recovery instruction cannot resolve in `operator-log/<campaign>/pathfinder-failures/`, then waits for the fix.

statarb, proofTree, agQSL and julien-2 are such deployments; `deployments.toml` lists them, and each has a
contract test in `tests/test_deployments.py` that every engine release must pass. A deployment you want kept
working across releases gets the same: an entry and a contract test.

## Building your own

`BUILDER.md` holds a prompt a colleague can paste into Claude Code or Codex
to have an agent build a pipeline like this one in their own stack, with the
decisions that matter and what the pilot taught written in.

Licence: MIT.

## Built with Shipshape

This repository uses [Shipshape](https://github.com/dmytri/shipshape), a context-isolated spec-driven workflow for coding agents. Install with `npx skills add dmytri/shipshape --skill '*'`, or the experimental open-plugin build with `npx plugins add dmytri/shipshape`.

### Continuing PCE

`edit_scheme: pce` selects PCE after the ordinary editor supplies a baseline.
Changing this setting or raising `pce.passes` does not reopen a completed
round. Reconciliation now identifies unfinished terminal PCE and requires
an explicit continuation grant. For example:

```sh
pathfinder --root CAMPAIGN reconcile PAIR --pce-grant completion-1 --passes 3 --fact-checks 3 --reason 'Complete independent editorial gates' --repair-only
pathfinder --root CAMPAIGN --accept-change 'Upgrade engine and OpenAI editorial routes' reconcile PAIR --apply
```

The grant creates `edited/pce-rounds/completion-1`, leaving historical rounds
in place. It records the reason, bounded allowances, routes, previous edit
record, baseline and historical hashes. The latest retained draft is the
baseline unless the current note was accepted by its owner. A single-editor
note can enter PCE with the same explicit grant. Repeating the same grant ID
and parameters resumes it; it does not allocate another allowance. Every
new pass must have a fact check; both allowances are bounded by five.
Independent reviewers receive scientific ledger entries without previous
review decisions. The full record remains available to the author and in
historical evidence.

This recovery requires OpenAI routes for all its roles and no `refusal_fallback`. Resolve actor-specific overrides
as well as stage defaults before granting. They do not clear stop markers,
provider pauses or budget guards. A safety refusal stops the work. A changed
engine or configuration still needs the ordinary recorded `--accept-change`
reason. Recovery calls no consumer, research stage or paper author.

### Dated release artifacts

Every release captures one UTC timestamp. `release --timestamp
20261019T142530Z` can set it explicitly. The authoritative files are
`release/20261019T142530Z/paper-20261019T142530Z.tex` and the matching PDF,
with `references.bib` and `manifest.json` alongside. The document visibly
says `Released 2026-10-19 14:25:30 UTC`; it never uses a changing TeX date.
The manifest records input and artifact hashes, clearance, timestamp and
engine provenance. Canonical `release/paper.tex`, `paper.pdf` and
`references.bib` remain compatibility copies, refreshed after validation.

A failed build or leak check retains its timestamp for retry. A successful
retry validates the published hashes and returns the same artifacts without
recompiling. Changed release inputs or an explicit different timestamp make
a separate dated release. Timestamp collisions and modifications to dated
artifacts are refused. Recompiling the dated source retains its printed date,
but a locally rebuilt PDF is not covered by the published PDF hash; request
a new timestamp to publish another build. Historical dated releases are
never silently replaced. Internal provenance remains outside the exported
artifact directory.

After an active reconciliation process exits, `reconcile --apply` without a
pair processes the shortlist sequentially, including prepared PCE grants.
Inspect the shortlist first: this general command can also apply other
recovery actions. It does not create grants or bypass ownership, stop,
provider or budget controls. A failure can interrupt the loop; rerunning
resumes eligible pending work without repeating completed PCE calls.
