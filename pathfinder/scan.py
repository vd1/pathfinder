"""Phase A: score every pair, row by row, one tool-less call each. Resumable.

Optional, for conditional scans (repl, 11 October 2026):
- campaign.json "scan_contract": {"name": ..., "fields": {JSON Schema properties}, "check": "module:function"}
  adds the deployment's own fields to the reply, in one "extra" object; each row keeps it with the contract's
  name and schema digest. The check, loaded like an extension, is called as check(campaign, value, context)
  and rejects a reply by raising ValueError (one repair turn, then a contract failure).
- scan-context.json {"revision": ..., "text": ..., "pairs": {pair id: text}} is the campaign's state of play,
  with an optional entry per pair (nobel's literature verdicts) and per Q paper ("papers": {paper id: text}). It fills {{SCAN_CONTEXT}} in the scan prompt
  (or follows the prompt when the prompt has no such slot): the shared text, then the pair's own entry. Every
  row records the revision and the digest of exactly what its pair saw, so a new entry for one pair leaves
  the others current; each context used is kept in scan-contexts/<digest>.json, and research starts from a
  pair's entry (thread.prepare freezes it into inputs/pair-context.md).
- rescan() scores named pairs again against the current context. Rows are only ever appended: current() is
  the latest scored row per pair, history() every row.

Optional, for a scan that is not the full product of the two corpora (2 December 2026):
- "scan": {"edges": "scan-edges.json"} names a declared edge list inside the campaign: {"pairs": [pair ids]} or
  {"partners": {Q number: [P numbers]}}. Only those pairs are candidates. It needs a permanent number "n" on
  every row of both corpora, and is validated against them before any call. Under same_corpus an edge is one
  unordered pair, whichever end names it.
- "scan": {"mode": "row"} cuts the scan by row instead of by pair: one call per focal Q item with its candidate
  partners in view, returning only the pairs worth keeping (pathfinder.scan_rows)."""
from __future__ import annotations
import copy, hashlib, json, threading
from concurrent.futures import ThreadPoolExecutor
from . import contracts, corpus, transport
from .contracts import extract_json as parse_json  # noqa: F401  kept for deployments that import it from here (proofTree)
from .admission import Refused


def context_of(campaign) -> dict | None:
    """The current state of play, {"revision", "text", "pairs"}, or None when the campaign has none."""
    path = campaign.path("scan-context.json")
    if not path.is_file():
        return None
    doc = json.loads(path.read_text())
    if not (isinstance(doc, dict) and isinstance(doc.get("revision"), str) and doc["revision"]
            and isinstance(doc.get("text"), str) and set(doc) <= {"revision", "text", "pairs", "papers"}):
        raise ValueError("scan-context.json must be {\"revision\": non-empty string, \"text\": string, "
                         "\"papers\": optional {Q paper id: string}, \"pairs\": optional {pair id: string}}")
    pairs = doc.get("pairs") or {}
    if not (isinstance(pairs, dict) and all(isinstance(v, str) and v.strip() for v in pairs.values())):
        raise ValueError("scan-context.json: \"pairs\" must map pair ids to non-empty strings")
    papers = doc.get("papers") or {}
    if not (isinstance(papers, dict) and all(isinstance(v, str) and v.strip() for v in papers.values())):
        raise ValueError("scan-context.json: \"papers\" must map Q paper ids to non-empty strings")
    return {"revision": doc["revision"], "text": doc["text"], "pairs": pairs, "papers": papers}


def _require_papers(campaign, ctx: dict | None) -> None:
    """An entry keyed by anything but a Q paper's id would never be shown: refuse it before any call."""
    if ctx and ctx.get("papers"):
        ids = {r["id"] for r in corpus.read(campaign.path("Q.jsonl"))}
        unknown = sorted(set(ctx["papers"]) - ids)
        if unknown:
            raise ValueError("scan-context.json: \"papers\" names no Q paper of this campaign (the key is the "
                             f"paper's id in Q.jsonl): {', '.join(unknown[:5])}")


def for_pair(ctx: dict | None, pair_id: str, q_id: str | None = None) -> dict | None:
    """What one pair is judged against: the shared text, the entry of its Q paper and the pair's own entry,
    each if there is one, with the digest of exactly that. A pair with neither entry has the shared digest."""
    if ctx is None:
        return None
    body = {"revision": ctx["revision"], "text": ctx["text"]}
    if q_id is not None and q_id in (ctx.get("papers") or {}):
        body.update(paper_id=q_id, paper_entry=ctx["papers"][q_id])
    if pair_id in ctx["pairs"]:
        body.update(pair_id=pair_id, entry=ctx["pairs"][pair_id])
    return {**body, "sha256": hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()}


def _archive(campaign, pctx: dict) -> None:
    path = campaign.path(f"scan-contexts/{pctx['sha256']}.json")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f"{path.name}.{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps({k: v for k, v in pctx.items() if k != "sha256"}, indent=1))
        tmp.replace(path)


def archived(campaign, sha256: str | None) -> dict | None:
    """The context a row was scored against, by its digest, or None."""
    path = campaign.path(f"scan-contexts/{sha256}.json") if sha256 else None
    try:
        return json.loads(path.read_text()) if path else None
    except (OSError, ValueError):
        return None


PAPER_RULE = ("Take this as given as well: it holds for the Q paper in every pair it is judged in.")
ENTRY_RULE = ("Take this as given: it reports what was found on this pair after both papers appeared, which the "
              "papers themselves cannot show. Judge the connexion and both scores against it. Where the state of "
              "play says how to state the connexion, that comes before the earlier instructions of this prompt: "
              "follow it, at whatever length it takes, rather than constructing a connexion from the papers alone.")


def shared_text(pctx: dict) -> str:
    """The part of the state of play that the pairs of one Q paper share: the text for all, then the paper's entry."""
    out = f"# State of play (revision {pctx['revision']})\n\n{pctx['text']}".rstrip()
    if pctx.get("paper_entry"):
        out += (f"\n\n## What is known about this paper ({pctx['paper_id']})\n\n{pctx['paper_entry'].rstrip()}"
                f"\n\n{PAPER_RULE}")
    return out


def entry_text(pctx: dict) -> str:
    """The pair's own entry as the judge reads it, or nothing."""
    if not pctx.get("entry"):
        return ""
    return f"## What is known about this pair ({pctx['pair_id']})\n\n{pctx['entry'].rstrip()}\n\n{ENTRY_RULE}"


def state_text(pctx: dict) -> str:
    """The state of play as the judge reads it: the shared text, then the pair's own entry."""
    return "\n\n".join(part for part in (shared_text(pctx), entry_text(pctx)) if part)


MODES = ("pair", "row")
DEFAULT_ROW_MAX = 40
DEFAULT_SECONDS = 600            # one call by pair; "scan": {"seconds": N} changes it


def settings(campaign) -> dict:
    return dict((campaign.raw or {}).get("scan") or {})


def mode(campaign) -> str:
    return settings(campaign).get("mode", "pair")


def validate_settings(raw: dict) -> None:
    """Malformed "scan" settings fail when the campaign loads. The edge list itself is read against the corpora
    when the scan needs it."""
    spec = raw.get("scan")
    if spec is None:
        return
    if not isinstance(spec, dict):
        raise ValueError(f"scan must be an object of scan settings, got {spec!r}")
    if spec.get("mode", "pair") not in MODES:
        raise ValueError(f"scan.mode must be one of {', '.join(MODES)}, got {spec['mode']!r}")
    limit = spec.get("row_max", DEFAULT_ROW_MAX)
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        raise ValueError(f"scan.row_max must be an integer of at least 1, got {limit!r}")
    for key in ("seconds", "row_seconds"):
        if key in spec and (isinstance(spec[key], bool) or not isinstance(spec[key], (int, float)) or spec[key] <= 0):
            raise ValueError(f"scan.{key} must be a positive number of seconds, got {spec[key]!r}")
    if "search" in spec:
        if not isinstance(spec["search"], bool):
            raise ValueError(f"scan.search must be true or false, got {spec['search']!r}")
        if spec["search"] and spec.get("mode", "pair") != "pair":
            raise ValueError("scan.search applies to a scan by pair: a row judge has no web search")
        if spec["search"] and "restricted_collection" in raw:
            raise ValueError("scan.search cannot be used with a restricted collection, whose calls never search")
    if "shared_head" in spec:
        if not isinstance(spec["shared_head"], bool):
            raise ValueError(f"scan.shared_head must be true or false, got {spec['shared_head']!r}")
        if spec["shared_head"] and spec.get("mode", "pair") != "pair":
            raise ValueError("scan.shared_head applies to a scan by pair: a row is one call already")
    name = spec.get("edges")
    if name is not None:
        from pathlib import Path
        if not isinstance(name, str) or not name or Path(name).is_absolute() or ".." in Path(name).parts:
            raise ValueError(f"scan.edges must name a file inside the campaign, such as 'scan-edges.json', got {name!r}")


def _numbers(rows: list[dict], side: str) -> dict:
    """{n: row} for a corpus an edge list refers to: every row numbered, no number twice."""
    out = {}
    for line, r in enumerate(rows, 1):
        n = r.get("n")
        if isinstance(n, bool) or not isinstance(n, int) or n < 1:
            raise ValueError(f"a declared edge list needs a permanent number \"n\" on every item: "
                             f"{side}.jsonl line {line} has none")
        if n in out:
            raise ValueError(f"{side}.jsonl uses the number {n} twice (line {line}); a number is never reused")
        out[n] = r
    return out


def declared(campaign, Q: list[dict], P: list[dict]) -> list[tuple[int, int]] | None:
    """The declared edge list as (Q number, P number) pairs, validated against the corpora; None when the
    campaign declares none. Under same_corpus each edge is given once, the lower number first."""
    name = settings(campaign).get("edges")
    if name is None:
        return None
    try:
        doc = json.loads(campaign.path(name).read_text())
    except OSError:
        raise ValueError(f"scan.edges names {name}, which cannot be read") from None
    except ValueError as error:
        raise ValueError(f"{name} is not JSON: {error}") from None
    if not isinstance(doc, dict) or len(set(doc) & {"pairs", "partners"}) != 1 or set(doc) - {"pairs", "partners"}:
        raise ValueError(f"{name} must hold exactly one of {{\"pairs\": [pair ids]}} and "
                         "{\"partners\": {Q number: [P numbers]}}")
    listed = []
    if "pairs" in doc:
        if not isinstance(doc["pairs"], list):
            raise ValueError(f"{name}: \"pairs\" must be a list of pair ids")
        for pid in doc["pairs"]:
            listed.append(corpus.numbers(pid if isinstance(pid, str) else ""))
    else:
        partners = doc["partners"]
        if not (isinstance(partners, dict) and all(isinstance(v, list) for v in partners.values())):
            raise ValueError(f"{name}: \"partners\" must map item numbers to lists of item numbers")
        for key, values in partners.items():
            if not str(key).isdigit() or any(isinstance(v, bool) or not isinstance(v, int) for v in values):
                raise ValueError(f"{name}: \"partners\" must map item numbers to lists of item numbers, got {key!r}: {values!r}")
            listed += [(int(key), v) for v in values]
    if not listed:
        raise ValueError(f"{name} declares no pair")
    if len(set(listed)) != len(listed):
        twice = next(e for e in listed if listed.count(e) > 1)
        raise ValueError(f"{name} names the pair Q{twice[0]:03d}-P{twice[1]:03d} more than once")
    same = (campaign.raw or {}).get("same_corpus") is True
    qn, pn = _numbers(Q, "Q"), _numbers(P, "P")
    out = []
    for i, j in listed:
        if i not in qn:
            raise ValueError(f"{name}: no item Q{i:03d} in Q.jsonl")
        if j not in pn:
            raise ValueError(f"{name}: no item P{j:03d} in P.jsonl")
        if same and i == j:
            raise ValueError(f"{name}: pairs item {i} with itself")
        edge = (min(i, j), max(i, j)) if same else (i, j)
        if edge not in out:                           # one unordered pair named from both ends
            out.append(edge)
    return out


def validate_contract(raw: dict) -> None:
    """A malformed scan_contract fails when the campaign loads, not at the first scan call."""
    spec = raw.get("scan_contract")
    if spec is None:
        return
    if not (isinstance(spec, dict) and isinstance(spec.get("name"), str) and spec["name"]
            and isinstance(spec.get("fields"), dict) and spec["fields"]
            and all(isinstance(v, dict) for v in spec["fields"].values())
            and set(spec) <= {"name", "fields", "check", "scores"}
            and (spec.get("check") is None or isinstance(spec["check"], str))):
        raise ValueError("scan_contract must be {\"name\": string, \"fields\": {name: JSON Schema}, \"check\": "
                         "optional \"module:function\", \"scores\": optional true or false}")
    if not isinstance(spec.get("scores", True), bool):
        raise ValueError(f"scan_contract.scores must be true or false, got {spec['scores']!r}")
    if spec.get("scores") is False and isinstance(raw.get("scan"), dict) and raw["scan"].get("mode") == "row":
        raise ValueError("scan_contract.scores cannot be false in a scan by row: a scan by row ranks the partners "
                         "of each item by the two scores")


def unscored(campaign) -> bool:
    """Whether the campaign's contract says the engine's two scores are not asked for ("scores": false): the
    judgement is all in the deployment's fields, and nothing ranks the campaign."""
    return ((campaign.raw or {}).get("scan_contract") or {}).get("scores") is False


def require_scores(campaign, what: str) -> None:
    if unscored(campaign):
        raise ValueError(f"{what} is refused: this campaign's scan_contract sets \"scores\": false, so its scan "
                         "holds no scores to rank")


def schema(campaign) -> dict:
    """The scan reply's schema: the engine's, plus the deployment's fields in one required "extra" object."""
    spec = (campaign.raw or {}).get("scan_contract")
    if not spec:
        return contracts.SCHEMAS["scan"]
    s = copy.deepcopy(contracts.SCHEMAS["scan"])
    s["properties"]["extra"] = {"type": "object", "required": list(spec["fields"]), "properties": spec["fields"]}
    s["required"] = [*s["required"], "extra"]
    if spec.get("scores") is False:               # the two scores are neither required nor described
        for name in ("feasibility", "gain"):
            s["properties"].pop(name); s["required"].remove(name)
    return s


def _check(campaign, ctx):
    spec = (campaign.raw or {}).get("scan_contract") or {}
    if not spec.get("check"):
        return None
    from . import extensions
    hook = extensions.resolve(campaign.root, ((campaign.raw or {}).get("extensions") or {}).get("path"),
                              spec["check"], "scan_contract check")
    return lambda value: hook(campaign, value, ctx)


def _fill(campaign, q, p, bodies, state, template, **over):
    from . import resources
    text = resources.prompt(campaign, "scan", **{"Q_TITLE": q["title"], "Q_BODY": bodies["Q"], "P_TITLE": p["title"],
                                                  "P_BODY": bodies["P"], "SCAN_CONTEXT": state, **over})
    return text if not state or "{{SCAN_CONTEXT}}" in template else text.rstrip("\n") + "\n\n" + state + "\n"


def _fitted(campaign, q: dict, p: dict, ctx: dict | None):
    """The single prompt, and the two bodies as it carries them (digested when the whole exceeds the budget)."""
    from . import resources
    from . import context
    ft = campaign.scan_fulltext
    bodies = {"Q": corpus.body(campaign, q, ft in ("q", "both")), "P": corpus.body(campaign, p, ft in ("p", "both"))}
    template = resources.prompt_template(campaign, "scan")
    state = state_text(ctx) if ctx else ""
    prompt, limit = _fill(campaign, q, p, bodies, state, template), context.budget(campaign, "scan")
    if len(prompt) > limit:                       # the judge has no tools: each body gets an equal share of what is left
        share = max((limit - (len(prompt) - len(bodies["Q"]) - len(bodies["P"]))) // 2, 0)
        bodies = {side: context.digest_text(side, text, share) if len(text) > share else text
                  for side, text in bodies.items()}
        prompt = _fill(campaign, q, p, bodies, state, template)
    if len(prompt) > limit:
        raise transport.PromptTooLarge(f"input too large: scan prompt is {len(prompt)} characters, budget {limit}")
    return prompt, bodies, template


def render(campaign, q: dict, p: dict, ctx: dict | None = None) -> str:
    return _fitted(campaign, q, p, ctx)[0]


def shared_head(campaign) -> bool:
    return settings(campaign).get("shared_head") is True


ELSEWHERE = "(Given in the message that follows this text.)"


def render_parts(campaign, q: dict, p: dict, ctx: dict | None = None) -> tuple[str, str]:
    """The scan prompt in two parts ("scan": {"shared_head": true}): what the pairs of one Q paper share (the
    instructions, Q, the state of play common to all pairs), and what is this pair's own (P, and the pair's
    entry). The first goes where the provider's cache reads it whole (transport.ModelRequest.system). Each body
    is as the single prompt would carry it, and the two parts together stay within the scan's budget."""
    from . import context
    _, bodies, template = _fitted(campaign, q, p, ctx)
    system = _fill(campaign, q, p, bodies, shared_text(ctx) if ctx else "", template, P_TITLE=ELSEWHERE, P_BODY=ELSEWHERE)
    message = f"## P\n\nTitle: {p['title']}\n\n{bodies['P']}".rstrip() + "\n"
    if ctx and entry_text(ctx):
        message += "\n" + entry_text(ctx) + "\n"
    size, limit = len(system) + len(message), context.budget(campaign, "scan")
    if size > limit:
        raise transport.PromptTooLarge(f"input too large: scan prompt is {size} characters, budget {limit}")
    return system, message

def rows(campaign) -> list[dict]:
    """Every scan row, in the order written."""
    p = campaign.path("scan.jsonl")
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.exists() else []


def done(campaign) -> set[str]:
    return {r["pair_id"] for r in rows(campaign)}


def _scored(r) -> bool:
    """Whether the row holds a judgement: the two scores, or, under a contract without scores, no error."""
    if r.get("scores") is False:
        return r.get("error") is None
    return r.get("feasibility") is not None and r.get("gain") is not None


def current(campaign, all_rows=None) -> list[dict]:
    """One row per pair, in first-scan order: its latest scored row (a failed rescan leaves the earlier score
    current), else its latest row. Each carries "unconditioned" (scored against no state of play) and "stale"
    (scored against another state than the current one)."""
    try:
        ctx = context_of(campaign)
    except (ValueError, OSError):                 # a malformed context stops the next scan, not the readers
        ctx = None
    latest: dict = {}
    for r in rows(campaign) if all_rows is None else all_rows:
        prev = latest.get(r["pair_id"])
        if prev is None or _scored(r) or not _scored(prev):
            latest[r["pair_id"]] = r
    out = []
    for r in latest.values():
        sha = r.get("context_sha256")
        out.append({**r, "unconditioned": sha is None,
                    "stale": sha is not None and (ctx is None or sha != for_pair(ctx, r["pair_id"], r.get("q"))["sha256"])})
    return out


def history(campaign, pair_id: str) -> list[dict]:
    """Every row of one pair, oldest first."""
    return [r for r in rows(campaign) if r["pair_id"] == pair_id]


def pairs(campaign, Q=None, P=None) -> list[tuple]:
    """(pair id, Q row, P row) for every pair the scan covers: every (Q, P), or under same_corpus each unordered
    pair once, the lower number on the Q side, never a paper with itself."""
    Q = corpus.read(campaign.path("Q.jsonl")) if Q is None else Q
    P = corpus.read(campaign.path("P.jsonl")) if P is None else P
    same = (campaign.raw or {}).get("same_corpus") is True
    if same and [r["id"] for r in Q] != [r["id"] for r in P]:
        raise ValueError("same_corpus: Q.jsonl and P.jsonl must list the same papers in the same order")
    edges = declared(campaign, Q, P)
    if edges is not None:                         # the declared pairs only, in corpus order
        wanted = set(edges)
        return [(f"Q{q['n']:03d}-P{p['n']:03d}", q, p) for q in Q for p in P if (q["n"], p["n"]) in wanted]
    return [(corpus.pair_id_for(campaign, i - 1, j - 1, Q, P), q, p)
            for i, q in enumerate(Q, 1) for j, p in enumerate(P, 1)
            if not same or q.get("n", i) < p.get("n", j)]


def expected(campaign) -> int:
    """How many pairs a complete scan holds."""
    return len(pairs(campaign))


def progress(campaign) -> dict:
    """How far the scan is, in its own unit: pairs scored of pairs expected, or rows done of rows to ask."""
    if mode(campaign) == "row":
        from . import scan_rows
        return scan_rows.progress(campaign)
    return {"unit": "pairs", "done": len(done(campaign)), "total": expected(campaign)}


def rescan(campaign, pair_ids, stop=lambda: False):
    """Score the named pairs again against the current scan context, appending their rows. A pair already
    scored at this context is skipped, so a resumed rescan repeats no call; a failed one is tried again."""
    if mode(campaign) == "row":
        raise ValueError("a scan by row has no rescan of named pairs: a pair is scored with its row")
    ctx = context_of(campaign)
    if ctx is None:
        raise ValueError("a rescan scores against the campaign's state of play: write scan-context.json first")
    _require_papers(campaign, ctx)
    known = {pid: (q, p) for pid, q, p in pairs(campaign)}
    unknown = [pid for pid in pair_ids if pid not in known]
    if unknown:
        raise ValueError(f"not pairs of this campaign: {', '.join(unknown)}")
    fresh = {r["pair_id"] for r in rows(campaign)
             if _scored(r) and r.get("context_sha256") == for_pair(ctx, r["pair_id"], r.get("q"))["sha256"]}
    _score(campaign, [(pid, *known[pid]) for pid in dict.fromkeys(pair_ids) if pid not in fresh], ctx, stop)


def note_text(path) -> str:
    """The operator's note for a retry, read from a file."""
    try:
        text = open(path).read()
    except OSError:
        raise ValueError(f"--note names {path}, which cannot be read") from None
    if not text.strip():
        raise ValueError(f"--note names {path}, which is empty")
    return text


def run(campaign, stop=lambda: False, retry_failed: bool = False, note: str | None = None):
    """@planks("When the connection judge assesses pair \"{pair_id}\"")
    @planks("When the connection scan resumes")
    @planks("When Pathfinder executes scan, peer, consolidation, and verification model requests")
    @planks("When Pathfinder executes one stage attempt")
    @planks("When Pathfinder verifies execution routing")
    """
    if note is not None and (not retry_failed or mode(campaign) == "row"):
        raise ValueError("--note goes with --retry-failed, in a scan by pair: it is added to the prompt of the "
                         "pairs being scored again")
    if mode(campaign) == "row":
        from . import scan_rows
        return scan_rows.run(campaign, stop)
    seen = {r["pair_id"] for r in rows(campaign) if _scored(r)} if retry_failed else done(campaign)
    ctx = context_of(campaign)
    _require_papers(campaign, ctx)
    todo = [(pid, q, p) for pid, q, p in pairs(campaign) if pid not in seen]
    if note is None:
        return _score(campaign, todo, ctx, stop)
    _score(campaign, todo, ctx, stop, note, done(campaign))       # the note goes to the pairs that have a row


def searching(campaign) -> bool:
    """Whether the by-pair judge may search the web ("scan": {"search": true}): it is then a reader, with tools
    to read and to search and none to write. The engine's own scan prompt tells the judge not to browse, so a
    searching scan needs the campaign's prompt."""
    return bool(settings(campaign).get("search"))


def _score(campaign, todo, ctx, stop, note: str | None = None, noted=frozenset()):
    write, halted = threading.Lock(), threading.Event()
    web = searching(campaign)
    bare = unscored(campaign)
    if bare and not campaign.path("prompts/scan.md").is_file():
        raise ValueError("a scan_contract with \"scores\": false needs the campaign's own prompts/scan.md: the "
                         "engine's scan prompt asks for the two scores")
    note_sha = hashlib.sha256(note.encode()).hexdigest() if note is not None else None
    if note is not None and any(pid in noted for pid, _, _ in todo):
        kept = campaign.path(f"scan-notes/{note_sha}.md")         # the text itself, by its digest
        kept.parent.mkdir(parents=True, exist_ok=True)
        kept.write_text(note)
    if web and not campaign.path("prompts/scan.md").is_file():
        raise ValueError("scan.search needs the campaign's own prompts/scan.md: the engine's scan prompt tells the "
                         "judge to use the text alone")
    spec = (campaign.raw or {}).get("scan_contract")
    contract = schema(campaign)
    stamp = {}
    if spec:
        stamp["contract"] = {"name": spec["name"], "schema_sha256": hashlib.sha256(
            json.dumps(contract, sort_keys=True).encode()).hexdigest()}

    def one(pid, q, p):
        if halted.is_set() or stop():
            return
        pctx = for_pair(ctx, pid, q["id"])
        if pctx:
            _archive(campaign, pctx)
        check = _check(campaign, pctx)
        row = {"pair_id": pid, "q": q["id"], "p": p["id"], "feasibility": None, "gain": None,
               "connexion": None, "rationale": None, "model": campaign.scan_model, "seconds": 0, "cost": 0, "error": None}
        if web:
            row.update(search=True, tool_calls=0)     # how the row was judged, and how many tool uses it reported
        if bare:
            row["scores"] = False                     # judged without the two scores: no error is a judgement
        system, prompt = render_parts(campaign, q, p, pctx) if shared_head(campaign) else (None, render(campaign, q, p, pctx))
        if system is not None:
            row["shared_head"] = True                 # judged with its task as system text: say so on the row
        if note is not None and pid in noted:
            from . import context
            prompt = prompt.rstrip("\n") + "\n\n" + note.strip() + "\n"
            if len(prompt) + len(system or "") > context.budget(campaign, "scan"):
                raise transport.PromptTooLarge(f"input too large: with the retry note the scan prompt is "
                                               f"{len(prompt) + len(system or '')} characters, budget {context.budget(campaign, 'scan')}")
            row["retry_note_sha256"] = note_sha
        for attempt in range(2):
            request = transport.ModelRequest(
                identity=f"{pid}:scan:{attempt}" + (f":{pctx['sha256'][:12]}" if pctx else ""),
                prompt=prompt, system=system, model=campaign.scan_model,
                tools=web, search=web, reads=web, cwd=campaign.path("scan-work"),
                timeout=int(settings(campaign).get("seconds", DEFAULT_SECONDS)), thread=pid,
                stage="scan", actor="judge", schema=contract)
            try:
                r = transport.execute(campaign, request)
                row["seconds"] += r["seconds"]; row["cost"] += r["cost"] or 0
                if web:
                    row["tool_calls"] += r.get("tool_calls") or 0
                if r.get("transport_failed") or r.get("error"):
                    row["error"] = r.get("error") or "transport failed"; continue      # the call failed: ask again
                v, fixed = contracts.ensure(campaign, request, r, contract if spec else "scan", check)
            except Refused:
                halted.set(); return              # a stop: the scan resumes from scan.jsonl
            if fixed is not r:
                row["seconds"] += fixed.get("seconds") or 0; row["cost"] += fixed.get("cost") or 0
            if v is None:
                row["error"] = fixed.get("error") or "transport failed"; break
            if not bare:
                row.update(feasibility=int(v["feasibility"]), gain=int(v["gain"]))
            row.update(connexion=v.get("connexion"), rationale=v.get("rationale"), error=None)
            if spec:
                row["extra"] = v["extra"]
            break
        row.update(stamp)
        if pctx:
            row.update(revision=pctx["revision"], context_sha256=pctx["sha256"])
        with write:                               # one line per pair, whole, whatever runs beside it
            with open(campaign.path("scan.jsonl"), "a") as f:
                f.write(json.dumps(row) + "\n")
            print(f"{pid} feasibility={row['feasibility']} gain={row['gain']} {row['error'] or ''}")

    with ThreadPoolExecutor(max(1, int(campaign.seats or 1))) as pool:   # side by side, up to the campaign's seats
        for future in [pool.submit(one, *item) for item in todo]:
            future.result()
