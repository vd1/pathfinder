"""Scan by row ("scan": {"mode": "row"}): one tool-less call per focal item with its candidate partners in view,
returning only the pairs worth keeping, each with its scores and connexion.

A row is a focal Q item and its partners: the P items it has a declared edge to, or the whole other side when
the campaign declares no edge list. Under same_corpus every item is a focal item in turn, with every item it
shares an edge with, so each pair is seen from both ends and is kept when either end keeps it. Partners come in
corpus order. A row longer than "scan": {"row_max": N} (default 40), or than the scan's prompt budget, is cut
into consecutive chunks, the same way every time; each chunk is one call.

What is written:
- scan.jsonl gets one ordinary pair row per kept pair, marked "mode": "row" with the row it came from, so the
  shortlist, the operator page and research read it as any other score. A pair the judge did not keep gets no
  row: it was never judged on its own, so it has no score.
- scan-rows.jsonl gets one record per call: the focal item, the partners shown in order, the chunk, the kept
  pairs, cost and error. "sha256" on the items and "row_digest" are reserved for item versioning and are null.

Resume is by row record: a chunk is done when a record without error exists for the same focal item and the
same partners in the same order. A changed edge list therefore asks again exactly the rows it changed. A row
score is relative to the partners shown; it is not comparable across rows nor with a score by pair."""
from __future__ import annotations
import copy, hashlib, json, threading, time
from concurrent.futures import ThreadPoolExecutor
from . import contracts, corpus, scan, transport
from .admission import Refused

FILE = "scan-rows.jsonl"
ROLE = "scan-row"
ACTOR = "row-judge"
DEFAULT_SECONDS = 900


def records(campaign) -> list[dict]:
    p = campaign.path(FILE)
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.exists() else []


def _label(side: str, n: int) -> str:
    return f"{side}{n:03d}"


def _item(side: str, row: dict, position: int) -> dict:
    return {"side": side, "n": row.get("n", position), "id": row["id"], "sha256": None}


def rows(campaign) -> list[dict]:
    """Every row before chunking: {"focal": item, "source": corpus row, "partners": [(item, corpus row)]}."""
    Q = corpus.read(campaign.path("Q.jsonl")); P = corpus.read(campaign.path("P.jsonl"))
    same = (campaign.raw or {}).get("same_corpus") is True
    position = {id(r): i for rows_ in (Q, P) for i, r in enumerate(rows_, 1)}
    by_focal: dict[int, dict] = {}

    def add(focal_row, partner_row, pair_id):
        focal = _item("Q", focal_row, position[id(focal_row)])
        entry = by_focal.setdefault(focal["n"], {"focal": focal, "source": focal_row, "partners": []})
        partner = _item("P", partner_row, position[id(partner_row)])
        partner = {"side": "P", "n": partner["n"], "id": partner["id"], "label": _label("P", partner["n"]),
                   "pair_id": pair_id, "sha256": None}
        entry["partners"].append((partner, partner_row))

    for pair_id, q, p in scan.pairs(campaign, Q, P):
        add(q, p, pair_id)
        if same:                                      # the same pair, seen from its other end
            add(Q[position[id(p)] - 1], P[position[id(q)] - 1], pair_id)
    out = [by_focal[n] for n in sorted(by_focal)]
    for entry in out:
        entry["partners"].sort(key=lambda pair: pair[0]["n"])
    return out


def _partner_text(campaign, partner: dict, row: dict, ctx, room: int | None = None) -> str:
    from . import context
    body = corpus.body(campaign, row, campaign.scan_fulltext in ("p", "both"))
    if room is not None and len(body) > room:
        body = context.digest_text(partner["label"], body, room)
    text = f"### {partner['label']}: {row['title']}\n\n{body}"
    entry = (ctx or {}).get("pairs", {}).get(partner["pair_id"])
    if entry:
        text += f"\n\nWhat is known about this pairing: {entry.rstrip()}"
    return text


def _render(campaign, entry: dict, partners: list, ctx, room: int | None = None) -> str:
    from . import resources
    focal = entry["focal"]
    state = f"# State of play (revision {ctx['revision']})\n\n{ctx['text']}".rstrip() if ctx else ""
    template = resources.prompt_template(campaign, ROLE)
    text = resources.prompt(
        campaign, ROLE, FOCAL_LABEL=_label("Q", focal["n"]), FOCAL_TITLE=entry["source"]["title"],
        FOCAL_BODY=corpus.body(campaign, entry["source"], campaign.scan_fulltext in ("q", "both")),
        N_PARTNERS=len(partners), SCAN_CONTEXT=state,
        PARTNERS="\n\n".join(_partner_text(campaign, p, r, ctx, room) for p, r in partners))
    return text if not ctx or "{{SCAN_CONTEXT}}" in template else text.rstrip("\n") + "\n\n" + state + "\n"


def chunks(campaign, ctx=None) -> list[dict]:
    """Every call the scan makes: each row cut into consecutive chunks of at most row_max partners that fit the
    scan's prompt budget. A partner too long to fit alone is shown as a digest."""
    from . import context
    limit, most = context.budget(campaign, "scan"), int(scan.settings(campaign).get("row_max", scan.DEFAULT_ROW_MAX))
    out = []
    for entry in rows(campaign):
        room = max(limit - len(_render(campaign, entry, [], ctx)), 0)
        cut, current, used = [], [], 0
        for partner, row in entry["partners"]:
            size = len(_partner_text(campaign, partner, row, ctx, room)) + 2
            if current and (len(current) >= most or used + size > room):
                cut.append(current); current, used = [], 0
            current.append((partner, row)); used += size
        if current:
            cut.append(current)
        for index, part in enumerate(cut, 1):
            out.append({"row": f"{_label('Q', entry['focal']['n'])}#{index}", "focal": entry["focal"],
                        "source": entry["source"], "chunk": {"index": index, "of": len(cut)}, "partners": part,
                        "room": room})
    return out


def _key(focal: dict, partners: list[dict]) -> tuple:
    return focal["n"], tuple(p["n"] for p in partners)


def finished(campaign) -> set[tuple]:
    return {_key(r["focal"], r["partners"]) for r in records(campaign) if not r.get("error")}


def progress(campaign) -> dict:
    todo, seen = chunks(campaign, _context(campaign)), finished(campaign)
    return {"unit": "rows", "done": sum(_key(c["focal"], [p for p, _ in c["partners"]]) in seen for c in todo),
            "total": len(todo)}


def _context(campaign):
    try:
        return scan.context_of(campaign)
    except (ValueError, OSError):
        return None


def schema(campaign) -> dict:
    """The row reply: the pairs kept, each with a shown partner's label and the scan's fields."""
    edge = copy.deepcopy(scan.schema(campaign))
    edge["properties"] = {"partner": {"type": "string"}, **edge["properties"]}
    edge["required"] = ["partner", *edge["required"]]
    return {"type": "object", "title": "scan row", "required": ["edges"],
            "properties": {"edges": {"type": "array", "items": edge}}}


def _checker(campaign, shown: list[str], pair_of: dict, ctx):
    spec = (campaign.raw or {}).get("scan_contract") or {}

    def check(value):
        seen = set()
        for edge in value["edges"]:
            label = edge["partner"].strip()
            if label not in shown:
                raise ValueError(f"{label} was not shown in this row; name only the partners listed")
            if label in seen:
                raise ValueError(f"{label} is listed more than once; give each partner at most once")
            seen.add(label)
            if spec.get("check"):                      # the deployment's own check, pair by pair
                hook = scan._check(campaign, scan.for_pair(ctx, pair_of[label]))
                hook(edge)
    return check


def run(campaign, stop=lambda: False) -> None:
    ctx = scan.context_of(campaign)
    if ctx and ctx.get("papers"):
        raise ValueError("scan-context.json \"papers\" entries apply to a scan by pair: a row judge reads the "
                         "shared text only")
    seen = finished(campaign)
    todo = [c for c in chunks(campaign, ctx) if _key(c["focal"], [p for p, _ in c["partners"]]) not in seen]
    write, halted = threading.Lock(), threading.Event()
    spec = (campaign.raw or {}).get("scan_contract")
    contract = schema(campaign)
    stamp = {}
    if spec:
        stamp["contract"] = {"name": spec["name"], "schema_sha256": hashlib.sha256(
            json.dumps(scan.schema(campaign), sort_keys=True).encode()).hexdigest()}
    seconds = int(scan.settings(campaign).get("row_seconds", DEFAULT_SECONDS))

    def one(chunk):
        if halted.is_set() or stop():
            return
        partners = [p for p, _ in chunk["partners"]]
        by_label = {p["label"]: p for p in partners}
        record = {"row": chunk["row"], "at": None, "focal": chunk["focal"], "chunk": chunk["chunk"], "partners": partners,
                  "kept": [], "row_digest": None, "model": campaign.scan_model, "seconds": 0, "cost": 0, "error": None}
        check = _checker(campaign, list(by_label), {k: p["pair_id"] for k, p in by_label.items()}, ctx)
        value = None
        try:
            prompt = _render(campaign, chunk, chunk["partners"], ctx, chunk["room"])
            if ctx:
                for p in partners:
                    scan._archive(campaign, scan.for_pair(ctx, p["pair_id"]))
            for attempt in range(2):
                request = transport.ModelRequest(
                    identity=f"{chunk['row']}:scan-row:{attempt}:" + hashlib.sha256(prompt.encode()).hexdigest()[:12],
                    prompt=prompt, model=campaign.scan_model, tools=False, search=False,
                    cwd=campaign.path("scan-work"), timeout=seconds, thread=chunk["row"].split("#")[0],
                    stage="scan", actor=ACTOR, schema=contract)
                r = transport.execute(campaign, request)
                record["seconds"] += r["seconds"]; record["cost"] += r["cost"] or 0
                if r.get("transport_failed") or r.get("error"):
                    record["error"] = r.get("error") or "transport failed"; continue   # the call failed: ask again
                value, fixed = contracts.ensure(campaign, request, r, contract, check)
                if fixed is not r:
                    record["seconds"] += fixed.get("seconds") or 0; record["cost"] += fixed.get("cost") or 0
                record["error"] = None if value is not None else fixed.get("error") or "transport failed"
                break
        except Refused:
            halted.set(); return                      # a stop: the scan resumes from scan-rows.jsonl
        except transport.PromptTooLarge as error:
            record["error"] = str(error)
        edges = []
        for kept in (value or {}).get("edges", []):
            partner = by_label[kept["partner"].strip()]
            q, p = corpus.pair_rows(campaign, partner["pair_id"])
            row = {"pair_id": partner["pair_id"], "q": q["id"], "p": p["id"], "feasibility": int(kept["feasibility"]),
                   "gain": int(kept["gain"]), "connexion": kept.get("connexion"), "rationale": kept.get("rationale"),
                   "model": campaign.scan_model, "seconds": 0, "cost": 0, "error": None, "mode": "row", "row": chunk["row"]}
            if spec:
                row["extra"] = kept["extra"]
            row.update(stamp)
            pctx = scan.for_pair(ctx, partner["pair_id"])
            if pctx:
                row.update(revision=pctx["revision"], context_sha256=pctx["sha256"])
            edges.append(row)
            record["kept"].append({"pair_id": row["pair_id"], "partner": partner["label"], "feasibility": row["feasibility"],
                                   "gain": row["gain"], "connexion": row["connexion"]})
        record["at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        with write:                                   # the kept pairs first, the row record last: it marks the row done
            if edges:
                with open(campaign.path("scan.jsonl"), "a") as f:
                    f.write("".join(json.dumps(row) + "\n" for row in edges))
            with open(campaign.path(FILE), "a") as f:
                f.write(json.dumps(record) + "\n")
            print(f"{chunk['row']} kept {len(edges)} of {len(partners)} {record['error'] or ''}")

    with ThreadPoolExecutor(max(1, int(campaign.seats or 1))) as pool:   # side by side, up to the campaign's seats
        for future in [pool.submit(one, chunk) for chunk in todo]:
            future.result()
