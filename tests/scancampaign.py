"""A stub campaign whose corpora carry permanent numbers, for the scan's edge list and row mode."""
import json
from pathfinder import config
from stubcampaign import make


def numbered(root, q=(1, 2, 3), p=(1, 2, 3, 4), edges=None, same=False, **overrides):
    """Q and P rows numbered as given (P is Q again under same_corpus); `edges` is written to scan-edges.json
    and named in campaign.json; other keywords go into campaign.json ("scan" settings are merged)."""
    settings = dict(overrides.pop("scan", {}) or {})
    if edges is not None:
        settings["edges"] = "scan-edges.json"
    if same:
        overrides["same_corpus"] = True
    make(root, scan=settings, **overrides)
    rows = lambda side, ns: [{"n": n, "id": f"{side}{n}", "title": f"{side.upper()} item {n}",
                              "abstract": f"Abstract of {side}{n}."} for n in ns]
    q_rows = rows("c", q)
    p_rows = q_rows if same else rows("s", p)
    (root / "Q.jsonl").write_text("".join(json.dumps(r) + "\n" for r in q_rows))
    (root / "P.jsonl").write_text("".join(json.dumps(r) + "\n" for r in p_rows))
    if edges is not None:
        (root / "scan-edges.json").write_text(json.dumps(edges))
    return config.load(root)


def jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []


def scan_calls(c):
    return [r for r in jsonl(c.path("receipts.jsonl")) if r["stage"] == "scan"]
