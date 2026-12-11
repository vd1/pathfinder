# What is new for deployments: engine-v1.25.0 to engine-v1.29.0

Written 11 December 2026 for the operators of deployments. Five versions came out in one day, all asked
for by one deployment (statarb) and all usable by any other. Each item says whether it applies by itself
when you move your pin or only when you switch it on. The README has the full description of each.

## Applies by itself when you move to v1.27.0 or later

**Claude calls run without the operator's own configuration (v1.27.0).** Each `claude -p` used to load the
user's hooks, plugins, skills, memory and instruction files. An agent of the campaign received text the
campaign had not written, and the cached head of a prompt was not shared between calls. The command now
passes `--safe-mode --strict-mcp-config --disable-slash-commands` and keeps the login.

- Measured on one deployment with its usual model: the price of a scan call was about halved.
- Check on your side: a stage that relied on something the user's configuration supplied (an MCP server, a
  skill, a `CLAUDE.md` in the workspace) no longer sees it. `"claude": {"user_config": true}` in
  `campaign.json` restores the former command.

**Calls that ended without a total are counted (v1.25.0).**

- A receipt whose call timed out or failed gains an `estimate` read from what the stream reported (input
  and cache tokens; output stays unknown). Estimates are summed apart and enter no budget total.
- A call killed with its engine becomes a receipt with outcome `interrupted` the next time a runner takes
  the campaign, or on `pathfinder reconcile --retire-orphans`.

## Only when you switch it on

**Your own fields in a verifier's reply (v1.25.0).** `"reply_fields": {"verify": {...}, "build_verify":
{...}}` in `campaign.json`, each a map of field name to JSON Schema. The verifier returns them in an
`extra` object; the verdict stores it; no transition reads it. Classic research scheme only. First real
run: seven verdicts, all filled at the first reply.

**Reopening an accepted build (v1.26.0).** `pathfinder build <pair> --reopen --rounds N --reason "..."` (or
`--reason-file FILE`) withdraws an acceptance, or a verifier's pause, and gives the builder a correction
found outside the stage. It changes the state only; `build <pair>` then runs the stage. `--grant` is
unchanged.

**A scan whose pairs share a cached head (v1.28.0).** `"scan": {"shared_head": true}`, for a scan by pair
on the Claude backend. The provider's cache reads a prefix only up to the end of the system prompt or the
end of the whole message, so pairs whose prompts begin alike share nothing. With the setting, the
instructions, the Q paper and the common state of play go in the system text, and only the P paper and the
pair's own entry in the message.

- Worth it when one Q paper is scanned against several P papers in a row, with one seat.
- One deployment compared 31 pairs both ways on its usual model: about 58 percent cheaper on a paper seen
  for the first time, scores pair by pair as close as two plain scans are to each other, mean score about
  10 percent lower (not conclusive on 31 pairs). Compare some of your own pairs before relying on it; rows
  judged this way carry `"shared_head": true`.

**An entry per Q paper in the state of play (v1.29.0).** `scan-context.json` may hold
`"papers": {"<paper id>": "..."}` beside the shared text and the entries per pair, keyed by the paper's
`id` in `Q.jsonl`. Every pair of that paper reads it; under `shared_head` it sits in the cached system
text. A changed entry makes that paper's pairs stale and no others.

## Without a new version

**The lifetime of what a call writes to the cache.** On a subscription the Claude CLI keeps written entries
one hour, billed at twice a plain input token. `CLAUDE_CODE_PROMPT_CACHE_TTL=5m` in the environment of a
command makes it five minutes, billed at 1.25 times. Suited to a scan, whose calls follow each other
within seconds. Not suited to research or build calls, where a gap of more than five minutes between two
requests would write the whole context again.

## How these were tested

All on the stub backend in the engine's suite. The Claude isolation, the shared head and the cache
lifetime were also measured with real calls on the cheapest model, and by one deployment on its usual
model. The build reopening, the interrupted receipts and the entries per paper have not run with a real
model in the engine's own checks.
