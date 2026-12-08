# Useful quantum algorithms handover, 6 December 2026

Resume with pilot design. Aplo reviewed the deployment and included it in §3.4 of the Pathfinder language note.
Commit `7b26e59` on `origin/main` contains the agreed scoring rule and compiled note. The survey is at the design stage.
Neither route has pilot scores.
[Deployment spec](../../notes/quantum-usefulness-use-case.tex) ·
[Compiled note](../../notes/pipeline-language.pdf)

## Agreed design

The levels are use case → problem → algorithm → primitive. A use case identifies a user's economic decision.
A problem specifies the input, output and accuracy needed. Amplitude estimation is a primitive with variants.
There is no algorithm-family level.

1. Extract located application claims from the four reviews and rank the nominated algorithms using that
   route's evidence.
2. Independently rank nominations from a dated agQSL vendor-app snapshot. Use the existing per-paper analysis,
   trace the application claim to the paper, and retain constructor and hardware assumptions.
3. Compare nominations by algorithm and by application. Resolve aliases, deduplicate shared primary evidence,
   then score the union afresh. Show the merged score distribution. The operator chooses *k* after inspecting it.
4. Optionally map shortlisted algorithms to Atlas v0.4. Count each primitive once per algorithm across its variants.
   Studying costs and substitutes on individual links is separately optional.
5. For each shortlisted algorithm and problem, assess how its output claim can be checked.
   Distinguish checking a witness from verifying optimality, an estimate, or faithful execution. Address NP
   membership where meaningful.
6. For each shortlisted use case, identify what must be kept private from the quantum server under the stated
   deployment assumptions.
   Steps 5 and 6 read the fixed shortlist even if step 4 is skipped.

## Usefulness rubric

Use the same 0 to 10 scale for both routes. Shor's algorithm anchors 10 through its industry-wide implications
for public-key cryptography.
Take published guarantees under their stated conditions and assume the required machine exists.
Count end-to-end costs and compare against a strong classical alternative at matched output quality.

The algorithm receives its highest supported application score. One high-value application takes precedence
over several modest gains.
Record what changes in the user's decision or its cost, the assumption connecting the output to that change,
and the valuation evidence.
Report breadth separately. Use **value unquantified** where the sources cannot support a valuation.
An absent nomination, an unquantified use, and a supported score of zero are distinct outcomes.

## Pilot to discuss next

The user proposed a small pilot to learn where the scoring agent struggles. The following sample design is a proposal.
The specific samples, anchors below 10, and tie rule are still open.

- **Vendor route.** Try six contrasting papers. Include a broad field claim such as “quantum chemistry,”
  a concrete decision with a classical baseline in the same field, and a modest improvement with good evidence.
  Ask which fact drove the score and what missing fact could change it. A second independent pass in shuffled
  order can test stability.
- **Review route.** Sample passages. Try amplitude estimation in Dalzell alongside derivative pricing in Laura,
  and a chemistry task discussed by both Dalzell and Bidart. Record whether a review endorses, reports, or
  questions the claim.
- **Cross-route check.** Include one application present in both pilots. Score the routes independently before
  comparing.
  Inspect whether any difference comes from additional evidence, duplicated evidence, or differences in presentation.

## Inputs

- The local papers are in `/Users/v/2310.03011v2/`. Dalzell v2 is PDF-only on arXiv.
  Under `companion-reviews/`, Babbush and Bidart each have a `main.tex`. Laura has a self-contained
  `quantum-algorithms-for-trading.tex` with the publisher XML and TIFF recoverable from the file.
  The spec lists the three versioned arXiv IDs and the Laura DOI.
- Vendor intake is in `/Users/v/Code_2026/agQSL/vendor-app/`. Its `algorithm_lookup.py` reads dossier analyses
  and distinguishes those records from keyword matches. Decide whether to refresh the corpus, then record the
  snapshot used.
- The verified Atlas corpus is in `qaf` (private) at commit `89f7b84` or later.
  Its `finance/campaign/P.jsonl` indexes 42 distinct v0.4 cards with full text in `finance/campaign/cards_text/`.
  Use the indexed card IDs for mapping. The separate local qap-atlas v0.3 catalogue belongs to an earlier revision.
