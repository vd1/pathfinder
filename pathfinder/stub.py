"""A model-free backend for contract tests: "backend": "stub" in campaign.json.

Each stage gets a deterministic reply that satisfies the engine's contracts, so a deployment can drive its
campaigns through research, edit, paper and style builds without a model call. Replies go through the same
admission, active-call records and receipts as real calls; receipts say backend "stub", cost 0.

Settings under "stub" in campaign.json: "verify" (the verifier's decision, default DRAFT), "review"
(the paper reviewer's decision, default ACCEPT), "actionability" (default NEEDS_INPUTS); the presentation pass
returns the manuscript unchanged, a clear check and dismissed claims; and for PCE editing "pce_fact" (pass), "pce_critic" (pass)
and "pce_editor" (accept)."""
from __future__ import annotations
import json, re, threading
from pathlib import Path
from .ledger import Ledger, SUBSTANTIVE

PEER_TURN = threading.Lock()   # a stub peer's finding and its ready mark land together, so concurrent peers
                               # never both see each other's finding in a first turn (the outcome must not depend on timing)

NOTE = r"""\documentclass{article}
\usepackage{pathfinder-note}
\title{Stub research account}
\begin{document}
\maketitle
\section{What was found}
A stub finding, recorded in the ledger \ledger{1}.
\end{document}
"""

READABLE = r"""\documentclass{article}
\usepackage{pathfinder-readable}
\title{Stub readable account}
\begin{document}
\maketitle
\begin{abstract}
A stub account for contract tests.
\end{abstract}
\section{Introduction}
The stub cites one source \cite{stub}.
\bibliographystyle{plainurl}
\bibliography{references}
\end{document}
"""

PAPER = READABLE.replace("pathfinder-readable", "pathfinder-paper").replace("Stub readable account", "Stub paper")

BIB = "@misc{stub,\n  title = {Stub source},\n  howpublished = {\\url{https://example.org/stub}},\n  year = {2026}\n}\n"


def reply(campaign, request) -> str:
    """The text a stage receives, after writing whatever files the stage expects its agent to write."""
    settings = (campaign.raw or {}).get("stub") or {}
    cwd = Path(request.cwd or campaign.path(f"{request.stage}-work"))
    stage = request.stage
    if stage == "peer":
        ledger = Ledger(cwd / "ledger.jsonl")
        with PEER_TURN:
            if not any(r["actor"] == request.actor and r["kind"] in SUBSTANTIVE for r in ledger.read()):
                ledger.add(request.actor, "finding", f"stub finding by {request.actor}")
            latest = ledger.count()
            ledger.add(request.actor, "ready", f"ready at #{latest}", seen=latest)
        return "stub peer turn"
    if stage == "consolidate":
        return NOTE
    if stage in ("verify", "ledger_review") and (campaign.raw or {}).get("research_scheme") == "direct_eva":
        prior = request.prompt.rsplit("Prior requests and dispositions:\n", 1)
        active = [k for k, v in (json.loads(prior[1]) if len(prior) == 2 else {}).items() if v.get("status") == "active"]
        return json.dumps({"requests": [], "dispositions": [{"id": k, "status": "resolved", "reason": "stub"} for k in active]})
    if stage == "verify":
        return json.dumps({"decision": settings.get("verify", "DRAFT"), "reason": "stub verdict", "action": ""})
    if stage == "edit" and (request.actor or "").startswith("pce-"):
        return pce_reply(campaign, request.actor[len("pce-"):], request.prompt)
    if stage == "edit" and request.actor == "editor":
        ed = cwd / "edited"; ed.mkdir(exist_ok=True)
        (ed / "note.tex").write_text(READABLE); (ed / "references.bib").write_text(BIB)
        return "stub readable account written"
    if stage == "author":
        pd = cwd / "paper"; pd.mkdir(exist_ok=True)
        (pd / "paper.tex").write_text(PAPER); (pd / "references.bib").write_text(BIB)
        (pd / "search.md").write_text("Stub search record: no search was run.\n")
        return "stub paper written"
    if stage in ("present", "present_lookup"):       # the manuscript back unchanged, nothing left open
        tex = request.prompt.split("## manuscript\n\n", 1)[1].split("\n\n## ", 1)[0]
        return "===PAPER===\n" + tex + "\n===REPORT===\n" + json.dumps({"changelog": [], "title": None, "findings": [], "escalations": []})
    if stage == "present_check":
        return json.dumps({"findings": [], "clear": True})
    if stage == "review" and request.actor == "claims":
        items = json.loads(request.prompt.split("## items to decide\n\n", 1)[1].split("\n\n## ", 1)[0])
        return json.dumps({"items": [{"id": i["id"], "decision": "dismissed", "reason": "stub"} for i in items]})
    if stage == "review":
        return json.dumps({"decision": settings.get("review", "ACCEPT"), "summary": "stub review", "findings": []})
    if stage == "actionability":
        return json.dumps({"decision": settings.get("actionability", "NEEDS_INPUTS"), "rationale": "stub assessment",
                           "evidence": ["stub"], "required_inputs": ["stub input"], "next_experiment": "stub step",
                           "falsification": "stub condition"})
    if stage == "novelty":
        return json.dumps({"results": [{"result": "stub result", "status": "new", "closest": None, "note": "stub"}],
                           "missing": [], "overclaims": [], "previous": [], "queries": ["stub query"]})
    if stage == "scan" and request.actor == "row-judge":
        # a row: "scan_row_keep" is "all" (default), a number (the first so many shown) or a list of labels
        import re
        shown = re.findall(r"(?m)^### ([A-Z]\d+): ", request.prompt)
        keep = settings.get("scan_row_keep", "all")
        kept = shown if keep == "all" else shown[:keep] if isinstance(keep, int) else [s for s in shown if s in keep]
        extra = {"extra": settings["scan_row_extra"]} if "scan_row_extra" in settings else {}
        return json.dumps({"edges": [{"partner": label, "feasibility": 50, "gain": 50, "connexion": "stub",
                                      "rationale": "stub", **extra} for label in kept]})
    if stage == "scan":
        return json.dumps({"feasibility": 50, "gain": 50, "connexion": "stub", "rationale": "stub"})
    if stage in ("build_brief", "build", "build_verify"):
        return build_reply(campaign, request, settings, cwd)
    return "stub reply"


def pce_reply(campaign, role: str, prompt: str, verdict: str | None = None) -> str:
    """A PCE role's reply in its contract's envelope, from the files and outputs its prompt names: the author
    marks the baseline with its pass, the gates and the editor answer with the configured verdicts."""
    settings = (getattr(campaign, "raw", None) or {}).get("stub") or {}
    permitted = json.loads(re.search(r"^Permitted outputs: (.*)$", prompt, re.M).group(1))
    files = json.loads(prompt.split("Allowed input files:\n", 1)[1])
    if role == "author":
        n = 1 + sum(1 for k in files if k.startswith("reviews/history/") and k.endswith("fact-check.json"))
        draft = files["sources/internal/baseline.tex"].replace(
            "\\end{document}", f"Revised by the stub PCE author, pass {n}.\n\\end{{document}}")
        claims = [{"id": "c1", "text": "The stub cites one source.", "kind": "fact", "location": "Introduction",
                   "status": "needs-review"}]
        out = ({permitted[0]: json.dumps(claims)} if permitted == ["claims/current.json"]
               else {permitted[0]: draft, permitted[1]: json.dumps(claims)})
    elif role == "archivist":
        out = {permitted[0]: "Stub provenance note: the author's draft, kept by the host."}
    elif role == "fact-checker":
        v = verdict or settings.get("pce_fact", "pass")
        report = {"verdict": v, "summary": "stub fact check", "claims": [
            {"id": c["id"], "status": "supported" if v == "pass" else "unsupported", "basis": "research record",
             "evidence": ["sources/external/research-supplement.md"], "notes": "stub"}
            for c in json.loads(files["claims/current.json"])]}
        out = {p: json.dumps(report) for p in permitted}
    elif role == "critic":
        v = verdict or settings.get("pce_critic", "pass")
        profile = re.search(r"^\s*- Profile: (\S+)", prompt, re.M).group(1)
        review = (f"# Critic Review\n\n- Profile: {profile}\n- Score: 4\n- Verdict: {v}\n- Strengths: clear\n"
                  f"- Risks: none\n- Required revisions: {'None' if v == 'pass' else 'Tighten the abstract.'}\n")
        out = {p: review for p in permitted}
    else:
        out = {permitted[0]: json.dumps({"decision": verdict or settings.get("pce_editor", "accept"),
                                         "findings": ["stub finding"], "feedback": "stub feedback",
                                         "evidence_change_requested": False})}
    return json.dumps({"files": out})


def _nth(setting, n: int, default):
    """A stub setting given once, or as a list read by position (1-based), its last entry repeating."""
    if isinstance(setting, list):
        return setting[min(n, len(setting)) - 1] if setting else default
    return default if setting is None else setting


def build_reply(campaign, request, settings, cwd) -> str:
    """The build stage's roles: "build_product" ({file: text}, or a list of them by round; default: each declared
    literal path), "build_verify" and "build_brief_review" (a decision, or a list by round or by review)."""
    stage_dir = cwd / "build"
    try:
        state = json.loads((stage_dir / "build.json").read_text())
    except (OSError, ValueError):
        state = {}
    if request.stage == "build_brief":
        stage_dir.mkdir(exist_ok=True)
        (stage_dir / "brief.md").write_text("# Builder's brief\n\nA stub brief: no endpoint was tried.\n")
        return "stub brief written"
    if request.stage == "build":
        declared = ((campaign.raw or {}).get("build") or {}).get("product") or []
        default = {p: "stub product\n" for p in declared if not any(ch in p for ch in "*?[")}
        product = stage_dir / "product"
        for name, text in _nth(settings.get("build_product"), state.get("round", 1), default).items():
            (product / name).parent.mkdir(parents=True, exist_ok=True)
            (product / name).write_text(text)
        return "stub product written"
    if ":brief" in request.identity:
        decision = _nth(settings.get("build_brief_review"), state.get("brief_reviews", 0) + 1, "ACCEPT")
        return json.dumps({"decision": decision, "action": "name the scripts by path" if decision == "CORRECT" else None})
    decision = _nth(settings.get("build_verify"), state.get("round", 1), "ACCEPT")
    return json.dumps({"decision": decision, "reason": "stub build verdict",
                       "action": "stub next step" if decision == "ITERATE" else None})


def execute(campaign, request) -> dict:
    text = reply(campaign, request)
    return {"text": text, "session": "stub", "seconds": 0.0, "usage": {"input_tokens": 0, "output_tokens": 0},
            "input_tokens": 0, "output_tokens": 0, "cache_write": None, "cache_read": None, "prefix_read": None,
            "cost": 0.0, "cost_basis": "stub", "rates": None, "outcome": "completed", "error": None,
            "transport_failed": False, "exit_status": 0, "terminal_event": None, "raw_events": [],
            "prompt_chars": len(request.prompt) + len(request.system or ""), "tool_calls": 0}
