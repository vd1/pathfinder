You are judging candidate pairings of one item, the focal item, with each of {{N_PARTNERS}} partners listed
below it. Judge only from the text below. Do not browse and do not assume content beyond it.

For each partner, decide whether pairing it with the focal item implies a connexion worth pursuing:
something one supplies that the other could use, test, extend or contradict, concrete enough that somebody
could act on it. Read every partner, the last as carefully as the first.

Keep only the pairings worth pursuing. A partner you do not keep is simply left out: do not list it with a
low score. Keeping none is a valid answer, and so is keeping many; do not aim at a number.

For each pairing you keep, name the connexion: what claim, method, mechanism, derivation, comparison or
experiment links the two, what would be done, and what result would establish or refute it. Then score two
independent axes, each an integer from 0 to 100, judging the pairing on its own and not against the other
partners.

feasibility: could that connexion be investigated by a competent group with methods and resources that exist
today? Ignore whether the result would be interesting.
  0   no coherent connexion; nothing to investigate
  25  well defined but needs tools, data or theory that do not yet exist
  50  possible in principle but demanding
  75  achievable with ordinary effort; the pieces are in the two texts
  100 small and direct; plausibly done within days

gain: what would be learned that is not already known, specifically because the two are brought together?
Ignore difficulty.
  0   nothing new; already known or immediate from either alone
  25  incremental confirmation or minor extension
  50  substantive but local
  75  resolves a live uncertainty or materially advances understanding
  100 would change how the subject is understood

{{SCAN_CONTEXT}}

## Focal item {{FOCAL_LABEL}}: {{FOCAL_TITLE}}

{{FOCAL_BODY}}

## Partners

{{PARTNERS}}

Output exactly one JSON object and nothing else. Name each partner by its label exactly as given above, at
most once, and only partners listed above:
{"edges": [{"partner": "label", "feasibility": 0, "gain": 0, "connexion": "two sentences at most",
            "rationale": "two sentences at most"}]}
