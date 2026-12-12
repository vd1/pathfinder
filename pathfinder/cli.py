"""pathfinder: scan every pair of two corpora, research the shortlist."""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
from . import config, corpus, edit, health, monitor, paper, reconcile, research, runner, scan, select, transport


LIMIT_STATUS = 75                 # a command whose calls ended at a usage limit with no model left (EX_TEMPFAIL): run it again after the reset


def main(argv=None):
    """The command, then its status: LIMIT_STATUS when a call ended at a usage limit without waiting."""
    from . import substitution
    substitution.reset()
    code = _main(argv)
    limit = substitution.ended()
    if limit is None:
        return code
    print(f"ended at a usage limit: {limit['reason']}. Run the command again after {limit['until'] or 'the reset'}.")
    return LIMIT_STATUS


def _main(argv=None):
    """@planks("When the operator runs the research command")
    @planks("When the operator applies reconciliation to the shortlist")
    """
    if hasattr(sys.stdout, "reconfigure"):         # a detached run's log fills as it runs, not in 8 KB blocks
        sys.stdout.reconfigure(line_buffering=True)
    ap = argparse.ArgumentParser(prog="pathfinder"); ap.add_argument("--root", default=".")
    ap.add_argument("--accept-change", metavar="REASON",
                    help="dispatch although the run record changed since the previous run; the reason is recorded")
    sub = ap.add_subparsers(dest="cmd", required=True)
    br = sub.add_parser("budget-reservation", help="prepare or approve an immutable uncertain-usage reservation")
    br.add_argument("action", choices=("propose", "manifest", "report"))
    br.add_argument("--call-id")
    br.add_argument("--policy", choices=("served-capacity-reservation-v1", "claude-post-result-reservation-v1", "claude-init-tail-reservation-v1", "unserved-capacity-reservation-v1", "reboot-orphan-reservation-v1", "served-capacity-extension-v1", "unserved-capacity-extension-v1"),
                    default="served-capacity-reservation-v1")
    br.add_argument("--input-tokens", type=int)
    br.add_argument("--output-tokens", type=int)
    br.add_argument("--rationale")
    br.add_argument("--proposal", type=Path)
    br.add_argument("--approval", type=Path)
    br.add_argument("--out", type=Path)
    sub.add_parser("collection-check", help="read-only validation of a restricted collection and shared budget")
    f = sub.add_parser("fetch", help="fill Q.jsonl and P.jsonl from the arXiv API, or append older papers with --more")
    f.add_argument("--q"); f.add_argument("--p"); f.add_argument("--n", type=int, default=5)
    f.add_argument("--more", type=int, metavar="N", help="append the next N older papers per side using the saved queries")
    x = sub.add_parser("explore", help="open-ended: fetch older papers, flatten, scan the new pairs, grow the shortlist; repeat")
    x.add_argument("--min-score", type=float, required=True, help="a pair joins the shortlist at or above this score")
    x.add_argument("--page", type=int, default=5, help="papers to add per side per pass")
    x.add_argument("--passes", type=int, default=1, help="how many passes; 0 means until stopped")
    so = sub.add_parser("sources", help="the full text of every corpus paper through the source cache, or, with a pair, of one thread's papers")
    so.add_argument("pair", nargs="?", help="an existing thread: fetch its papers and library into the cache")
    so.add_argument("--into-inputs", action="store_true", help="also add them to the thread's inputs/, beside its files (recorded in inputs/added.json)")
    so.add_argument("--side", choices=["Q", "P", "both"], default="both")
    pf = sub.add_parser("prefetch", help="before research: the sources of each shortlisted pair's papers, their references and the papers citing both, into the cache")
    pf.add_argument("pairs", nargs="*", help="default: every shortlisted pair")
    sc = sub.add_parser("scan", help="phase A: score every pair")
    sc.add_argument("--rescan", nargs="+", metavar="PAIR", help="score these pairs again against scan-context.json, appending their rows")
    sc.add_argument("--retry-failed", action="store_true", help="by pair: also score again the pairs whose row holds an error and no score")
    sc.add_argument("--note", metavar="FILE", help="with --retry-failed: text added to the end of the prompt of each pair scored again; its digest is recorded on the row")
    s = sub.add_parser("select", help="freeze the top cut, or every pair at or above --min-score, as shortlist.json")
    s.add_argument("--cut", type=float); s.add_argument("--min-score", type=float); s.add_argument("--force", action="store_true")
    s.add_argument("--per-paper", type=int, help="at most this many pairs per paper; the next best pairs take the places")
    rs = sub.add_parser("research", help="run the shortlisted threads")
    rs.add_argument("--research-only", action="store_true", help="stop at terminal research; do not run editorial stages")
    rs.add_argument("--pairs", nargs="+", help="a bounded run over exactly these shortlisted pairs")
    co = sub.add_parser("coordinate", help="run a schedule of (arm, pair) entries across child campaigns, one pair at a time")
    co.add_argument("schedule"); co.add_argument("--status", action="store_true", help="print the aggregated snapshot instead")
    fz = sub.add_parser("freeze", help="write the engine's runtime files at a commit into a new directory")
    fz.add_argument("dest"); fz.add_argument("--ref", required=True); fz.add_argument("--repo")
    vf = sub.add_parser("verify-frozen", help="compare a frozen copy with its commit: verified, modified or unverifiable")
    vf.add_argument("dest"); vf.add_argument("--repo")
    sub.add_parser("stop", help="ask a running scan or research to drain and exit").add_argument("--clear", action="store_true", help="remove the stop marker instead")
    la = sub.add_parser("launch", help="start a long command detached and confirm it is alive: pathfinder launch -- research")
    la.add_argument("--settle", type=float, default=20.0, help="seconds to wait before checking the process")
    la.add_argument("args", nargs=argparse.REMAINDER, help="the pathfinder subcommand and its arguments, after --")
    sub.add_parser("playbook", help="the next actions for the operator or the supervising agent, with commands").add_argument("--json", action="store_true")
    sub.add_parser("economy", help="input tokens by stage and by pair, and the cached share").add_argument("--json", action="store_true")
    ie = sub.add_parser("import-eva2", help="a julien-2 eva2 experiment as a canonical composable campaign")
    ie.add_argument("experiment"); ie.add_argument("--out", required=True)
    pv = sub.add_parser("probe-vera", help="sound and planted-flaw copies of finished pairs, one direct-EVA review each")
    pv.add_argument("--pairs", nargs="+", required=True); pv.add_argument("--out", required=True)
    pz = sub.add_parser("pauses", help="provider subscriptions recorded as exhausted, which every campaign waits for")
    pz.add_argument("--clear", metavar="BACKEND", help="remove a pause by its name: a provider (codex, claude) or provider@model, as `pathfinder pauses` shows it")
    sub.add_parser("gc", help="remove what finished threads' records do not need, and compact old receipts").add_argument("--dry-run", action="store_true")
    sub.add_parser("status", help="print campaign and shortlist state")
    ev = sub.add_parser("evidence", help="a pair's evidence manifest: cited files, resolutions, errors and proposed declarations")
    ev.add_argument("pair"); ev.add_argument("--json", action="store_true")
    ev.add_argument("--apply", metavar="FILE", help="a JSON list of declarations to validate and commit atomically")
    sub.add_parser("state", help="the campaign state document: unit states, stage counts, blocks, token budget").add_argument("--json", action="store_true")
    sub.add_parser("health", help="read-only operational snapshot for the supervising agent").add_argument("--json", action="store_true")
    sub.add_parser("serve", help="serve the live monitor page").add_argument("--port", type=int, default=8790)
    vw = sub.add_parser("view", help="serve the operator view: state, pipeline, units and documents")
    vw.add_argument("--port", type=int, default=8791)
    vw.add_argument("--schedule", help="a coordination's schedule.json: one view over all its arms")
    w = sub.add_parser("paper", help="after DRAFT: write a paper with references and have it reviewed")
    w.add_argument("pair", nargs="?", help="default: every DRAFT thread without an accepted paper")
    w.add_argument("--review", action="store_true", help="one reviewer round on the paper as it stands, no author call (for a hand-edited paper)")
    w.add_argument("--amend", metavar="FINDINGS.json", help="an author round answering outside findings (review.json's findings schema), then a reviewer round")
    pr = sub.add_parser("present", help="the presentation pass on an accepted paper: editor, lookup, fresh check, corrections; ends CLEARED")
    pr.add_argument("pair", nargs="?", help="default: every accepted paper whose pass has not ended")
    pr.add_argument("--restart", action="store_true", help="start the pass afresh, discarding an earlier one")
    rt = sub.add_parser("rate-release", help="prepare or resume one Sol and one Astra significance rating of a dated release")
    rt.add_argument("pair")
    rt.add_argument("--apply", action="store_true", help="dispatch missing ratings once each; otherwise prepare only")
    rl = sub.add_parser("release", help="export a CLEARED paper as a clean article in paper/release/ with a leak check; ends RELEASED")
    rl.add_argument("pair")
    rl.add_argument("--timestamp", help="fixed release UTC timestamp, YYYYMMDDTHHMMSSZ; retries reuse it")
    oc = sub.add_parser("recover-orphan", help="archive a proven reboot-interrupted peer and retain unknown accounting")
    oc.add_argument("call_id")
    oc.add_argument("--apply", action="store_true")
    oc.add_argument("--expected-sha256")
    ur = sub.add_parser("recover-usage", help="inspect/apply evidence-bound final-result usage without rewriting receipts")
    ur.add_argument("call_id")
    ur.add_argument("--reason", required=True)
    ur.add_argument("--apply", action="store_true")
    ur.add_argument("--expected-sha256")
    ro = sub.add_parser("reopen", help="give a finished thread one more step: a repair (PAUSE-ON-REVISE), a peer round "
                        "(PAUSE-ON-ITERATE, PAUSE) or an extend round toward a target (DRAFT); the next verdict ends it")
    ro.add_argument("pair"); ro.add_argument("--grant", choices=("repair", "round", "extend"), required=True)
    ro.add_argument("--reason", required=True, help="why the operator grants it, kept in the thread's record")
    ro.add_argument("--note", help="added to the ledger as an operator entry (required to reopen a PAUSE, and an extend's target)")
    e = sub.add_parser("edit", help="after a terminal verdict: rewrite the note as a readable short paper with references")
    e.add_argument("pair", nargs="?", help="default: every terminal thread without an edited note")
    e.add_argument("--recheck", action="store_true", help="run the edited note's reference checks again, no model call")
    bd = sub.add_parser("build", help="run or resume a unit's build stage (a blocked one included), or grant it further rounds")
    bd.add_argument("pair")
    bd.add_argument("--grant", type=int, metavar="ROUNDS", help="add rounds to a stage paused on exhausted rounds")
    bd.add_argument("--reason", help="why the operator grants them, or the correction a reopening asks for; kept in the stage's record")
    bd.add_argument("--reopen", action="store_true", help="withdraw an acceptance or a verifier's pause for a correction "
                    "from outside the stage (with --rounds and a reason); changes the state only")
    bd.add_argument("--rounds", type=int, metavar="N", help="with --reopen: the rounds given to the correction")
    bd.add_argument("--reason-file", metavar="FILE", help="with --reopen: the correction, read from a file")
    xp = sub.add_parser("export", help="write a self-contained snapshot of the monitor page and every thread's documents")
    xp.add_argument("dir"); xp.add_argument("--with-sources", action="store_true", help="include the copied arXiv sources under inputs/")
    xp.add_argument("--zip", action="store_true", help="also zip the directory")
    sub.add_parser("restyle", help="rebuild every note, readable note and paper PDF with the current styles; sources untouched")
    r = sub.add_parser("reconcile", help="inspect a thread and name or apply the one safe action")
    r.add_argument("pair", nargs="?"); r.add_argument("--apply", action="store_true")
    r.add_argument("--repair-only", action="store_true",
                   help="make the action's state repair and call no model; the deployment's own command resumes")
    r.add_argument("--pce-grant", help="unique ID for an explicit bounded editorial continuation")
    r.add_argument("--passes", type=int)
    r.add_argument("--fact-checks", type=int)
    r.add_argument("--reason")
    r.add_argument("--retire-orphans", action="store_true",
                   help="only retire call records whose runner and child are dead; no thread is touched")
    sub.add_parser("repair-verdict", help="explicitly repair escaping in a saved terminal verifier reply; no model call").add_argument("pair")
    life = sub.add_parser("lifecycle", help="file custody inventory, dry-run cleanup and verified archive/restore")
    life.add_argument("action", choices=("inventory", "ignores", "cleanup", "archive", "verify", "restore"))
    life.add_argument("--archive", type=Path)
    life.add_argument("--dest", type=Path)
    life.add_argument("--sha256", help="required external archive digest for restore")
    ns = ap.parse_args(argv)
    if ns.cmd == "lifecycle":
        from . import lifecycle
        root = Path(ns.root)
        try:
            if ns.action == "inventory":
                result = lifecycle.inventory(root)
            elif ns.action == "ignores":
                archived = lifecycle.verify_archive(ns.archive) if ns.archive else None
                print(lifecycle.ignore_rules(lifecycle.inventory(root), archived), end=""); return 0
            elif ns.action == "cleanup":
                result = lifecycle.cleanup_plan(root)
            elif ns.action == "archive":
                if not ns.dest:
                    raise ValueError("archive requires --dest outside the source tree")
                result = lifecycle.archive(root, ns.dest)
            elif ns.action == "verify":
                if not ns.archive:
                    raise ValueError("verify requires --archive")
                result = lifecycle.verify_archive(ns.archive)
            else:
                if not (ns.archive and ns.dest and ns.sha256):
                    raise ValueError("restore requires --archive, --dest and --sha256")
                result = lifecycle.restore(ns.archive, ns.dest, ns.sha256)
            print(json.dumps(result, indent=1)); return 0
        except (ValueError, RuntimeError, OSError) as error:
            print(f"lifecycle refused: {error}", file=sys.stderr); return 1
    if ns.cmd == "budget-reservation":
        from . import budget_reservation as br, budget_group
        try:
            if ns.action == "report":
                value = budget_group.report(config.load(Path(ns.root)))
            elif ns.action == "propose":
                if not all((ns.call_id, ns.rationale, ns.out)):
                    raise ValueError("propose requires call-id, token amounts, rationale and out")
                value = br.propose(config.load(Path(ns.root)), ns.call_id, ns.input_tokens,
                                   ns.output_tokens, ns.rationale, policy=ns.policy)
                br.write_new(ns.out, value)
                value = dict(proposal=str(ns.out), proposal_sha256=br.digest(value), active=False)
            else:
                if not all((ns.proposal, ns.approval, ns.out)):
                    raise ValueError("manifest requires proposal, approval and out")
                value = br.approved_manifest(json.loads(ns.proposal.read_text()), json.loads(ns.approval.read_text()))
                br.write_new(ns.out, value)
                value = dict(manifest=str(ns.out), active=False,
                             note="Not installed; repinning and resume require quiescent operator action.")
            print(json.dumps(value, indent=2)); return 0
        except (ValueError, OSError) as error:
            print(f"budget reservation refused: {error}"); return 1
    if ns.cmd == "coordinate":
        from . import coordinator
        if ns.status:
            print(json.dumps(coordinator.snapshot(Path(ns.schedule)), indent=1, default=str)); return 0
        try:
            state = coordinator.run(Path(ns.schedule), accept_change=ns.accept_change)
        except coordinator.ScheduleChanged as refused:
            print(f"refusing to coordinate: {refused}"); return 1
        print(json.dumps(state, indent=1, default=str))
        return 0 if state["status"] in ("complete", "censored") else 1
    if ns.cmd in ("freeze", "verify-frozen"):
        from . import freeze
        repo = Path(ns.repo) if ns.repo else Path(__file__).resolve().parent.parent
        if ns.cmd == "freeze":
            print(json.dumps({k: v for k, v in freeze.freeze(repo, ns.ref, Path(ns.dest)).items() if k != "files"}, indent=1))
            return 0
        result = freeze.verify(Path(ns.dest), repo); print(json.dumps(result, indent=1))
        return 0 if result["status"] == "verified" else 1
    if ns.cmd == "view" and ns.schedule:         # a coordination: its parent need not be a campaign
        from . import coordinator, view
        _, arms, _ = coordinator.load(Path(ns.schedule))
        view.serve(arms, ns.port); return 0
    if ns.cmd == "launch":                       # before loading: the launched command loads the campaign itself
        from . import launch
        args = ns.args[1:] if ns.args[:1] == ["--"] else ns.args
        try:
            print(json.dumps(launch.run(Path(ns.root), args, ns.settle), indent=1))
        except RuntimeError as error:
            print(f"launched command exited: {error}"); return 1
        return 0
    if ns.cmd == "import-eva2":                  # makes a campaign: none to load first
        from . import import_eva2
        print(import_eva2.run(Path(ns.experiment), Path(ns.out))); return 0
    c = config.load(Path(ns.root))
    from . import collection
    if ns.cmd == "collection-check":
        result = collection.inspect(c)
        print(json.dumps(result, indent=1))
        return 0 if result["status"] == "verified" else 1
    if collection.enabled(c) and ns.cmd not in (
            "research", "state", "health", "stop", "playbook", "economy", "serve", "view"):
        raise collection.Refused("restricted collection permits research and read-only operational commands only")
    if ns.cmd == "scan" and runner.stopped(c):                # nothing would be scored: say why, and start no run
        from .admission import _stop_marker
        print(f"scan not started: a stop marker is present (reason: {_stop_marker(c) or 'none given'}); "
              "remove it with `pathfinder stop --clear`")
        return 1
    if ns.cmd in DISPATCHING and ns.cmd != "research":       # research opens its own run inside runner.run
        from . import provenance
        try:
            with provenance.run_context(c, ns.accept_change):
                return _dispatch(ns, c)
        except provenance.ChangeRefused as refused:
            print(f"refusing to dispatch: {refused}"); return 1
    return _dispatch(ns, c)


DISPATCHING = {"scan", "explore", "research", "paper", "edit", "present", "build"}


def _dispatch(ns, c):
    if ns.cmd == "fetch" and ns.more:
        for side in ("Q", "P"):
            for row in corpus.more(c, side, ns.more):
                print(f"  {side} + {row['id']}  {row['date']}  {row['title']}")
    elif ns.cmd == "fetch":
        if not (ns.q and ns.p):
            raise SystemExit("fetch needs --q and --p, or --more N after a first fetch")
        c.path("fetch.json").write_text(json.dumps({"q": ns.q, "p": ns.p, "n": ns.n, "q_start": ns.n, "p_start": ns.n}, indent=1))
        for side, query in (("Q", ns.q), ("P", ns.p)):
            rows = corpus.fetch(query, ns.n); corpus.write(rows, c.path(f"{side}.jsonl"))
            print(f"{side}: {len(rows)} papers for {query!r}")
            for row in rows:
                print(f"  {row['id']}  {row['date']}  {row['title']}")
    elif ns.cmd == "explore":
        explore(c, ns.min_score, ns.page, ns.passes)
    elif ns.cmd == "sources" and ns.pair:
        from . import library
        if ns.into_inputs:
            out = library.add_to_inputs(c, ns.pair)
            print(f"{ns.pair}: added {', '.join(out['added']) or 'nothing'}; read from {out['inputs'] or 'the files it had'}")
        else:
            library.prefetch(c, [ns.pair])
    elif ns.cmd == "prefetch":
        from . import library
        pairs = ns.pairs or [p["pair_id"] for p in json.loads(c.path("shortlist.json").read_text())["pairs"]]
        t = library.prefetch(c, pairs)
        print(f"{t['pairs']} pairs, {t['papers']} papers in the cache {library.cache(c)}, {t['failed']} without a source")
    elif ns.cmd == "sources":
        for side in (["Q", "P"] if ns.side == "both" else [ns.side]):
            corpus.sources(c, side)
    elif ns.cmd == "scan":
        if ns.rescan:
            scan.rescan(c, ns.rescan, stop=lambda: runner.stopped(c))
        else:
            if ns.note and not ns.retry_failed:
                raise ValueError("--note goes with --retry-failed: it is added to the prompt of the pairs being scored again")
            scan.run(c, stop=lambda: runner.stopped(c), retry_failed=ns.retry_failed,
                     note=scan.note_text(ns.note) if ns.note else None)
    elif ns.cmd == "select":
        out = select.run(c, ns.cut, ns.force, ns.min_score, ns.per_paper)
        print(f"selected {out['n_selected']} of {out['n_scored']} " + (f"at {out['cut']}%" if out["cut"] is not None else f"at score >= {out['min_score']}")
              + (f", at most {out['per_paper']} per paper" if out["per_paper"] else ""))
        if out.get("weights"):
            print(f"weighted by {out['weights']['path']} (revision {out['weights']['revision']})")
        for p in out["pairs"]:
            weighted = f"  weighted {p['weighted']:g} (x {p['weight']:g})" if "weighted" in p else ""
            print(f"  {p['pair_id']}  score {p['score']}  ({p['feasibility']} x {p['gain']}){weighted}")
    elif ns.cmd == "research":
        scan.require_scores(c, "research")
        return runner.run(c, pairs=ns.pairs, accept_change=ns.accept_change, research_only=ns.research_only)
    elif ns.cmd == "repair-verdict":
        from . import recovery
        print(json.dumps(recovery.repair_verdict(c, ns.pair), indent=2))
    elif ns.cmd == "stop":
        if ns.clear:
            c.path("stop.json").unlink(missing_ok=True); print("stop marker cleared")
        else:
            runner.request_stop(c, "operator"); print("stop requested; running commands will drain and exit")
    elif ns.cmd == "evidence":
        from . import composable, evidence
        c = composable.resolve(c, ns.pair)           # a composable pair: the branch or joint thread that owns the evidence
        if not (c.thread_dir(ns.pair) / "status.json").exists():
            print(f"no thread for {ns.pair}"); return 1
        if ns.apply:
            print(json.dumps(evidence.apply_declarations(c, ns.pair, json.loads(Path(ns.apply).read_text())), indent=1))
            return 0
        m = evidence.manifest(c, ns.pair)
        proposed = evidence.proposals(m, c.thread_dir(ns.pair))
        print(json.dumps({**m, "proposals": proposed}, indent=1) if ns.json else evidence.text(m, proposed))
    elif ns.cmd == "playbook":
        from . import playbook
        actions = playbook.next_actions(c)
        print(json.dumps(actions, indent=1) if ns.json else playbook.text(actions))
    elif ns.cmd == "probe-vera":
        from . import probe
        report = probe.run(c, ns.pairs, Path(ns.out))
        print(json.dumps({k: v for k, v in report.items() if k != "units"}, indent=1))
    elif ns.cmd == "economy":
        from . import economy
        summary = economy.summary(transport.receipts(c))
        print(json.dumps(summary, indent=1) if ns.json else economy.text(summary))
    elif ns.cmd == "pauses":
        from . import exhaustion
        if ns.clear:
            print(f"cleared the {ns.clear} pause" if exhaustion.clear(ns.clear) else f"no {ns.clear} pause")
        else:
            print("\n".join(exhaustion.describe(p) for p in exhaustion.all_active()) or "no provider is paused")
    elif ns.cmd == "gc":
        from . import gc
        report = gc.collect(c, dry_run=ns.dry_run)
        print(("would collect" if ns.dry_run else "collected") + f" {report['files']} files and {report['stripped']} prompt copies "
              f"in {report['threads']} finished threads, {(report['bytes'] + report['receipt_bytes']) / 1e6:.1f} MB "
              f"(receipts {report['receipt_bytes'] / 1e6:.1f} MB)")
    elif ns.cmd == "status":
        print(monitor.status_text(c))
    elif ns.cmd == "state":
        from . import campaign_state
        doc = campaign_state.build(c)
        print(json.dumps(doc, indent=1, default=str) if ns.json else campaign_state.text(doc))
    elif ns.cmd == "health":
        print(json.dumps(health.snapshot(c), indent=2) if ns.json else health.text(c))
    elif ns.cmd == "view":
        from . import view
        view.serve(c, ns.port)
    elif ns.cmd == "serve":
        monitor.serve(c, ns.port)
    elif ns.cmd == "paper" and ns.amend:
        if not ns.pair:
            raise SystemExit("--amend needs a pair")
        try:
            print(f"{ns.pair}: {paper.amend(c, ns.pair, ns.amend)}")
        except transport.TransportFailed:
            print(f"{ns.pair}: transport failure; run `pathfinder paper {ns.pair}` later to resume the amend")
    elif ns.cmd == "paper" and ns.review:
        if not ns.pair:
            raise SystemExit("--review needs a pair")
        try:
            print(f"{ns.pair}: {paper.review(c, ns.pair)}")
        except transport.TransportFailed:
            print(f"{ns.pair}: transport failure; run again later")
    elif ns.cmd == "paper":
        pairs = [ns.pair] if ns.pair else [p["pair_id"] for p in json.loads(c.path("shortlist.json").read_text())["pairs"]
                                           if research.status(c, p["pair_id"]).get("status") == "DRAFT"
                                           and paper_due(c, p["pair_id"])]
        for pid, result in paper.run_many(c, pairs, stop=lambda: runner.stopped(c)).items():
            print(f"{pid}: {result}")
    elif ns.cmd == "present":
        from . import presentation
        pairs = [ns.pair] if ns.pair else [p["pair_id"] for p in json.loads(c.path("shortlist.json").read_text())["pairs"]
                                           if research.status(c, p["pair_id"]).get("status") == "DRAFT"
                                           and paper.status(c, p["pair_id"]).get("status") == "ACCEPTED"
                                           and presentation.state(c, p["pair_id"]).get("state") not in presentation.TERMINAL]
        for pid in pairs:
            try:
                print(f"{pid}: {presentation.run(c, pid, restart=ns.restart)}")
            except transport.TransportFailed:
                print(f"{pid}: transport failure; run again later to resume")
            reason = presentation.state(c, pid).get("reason")
            if reason:
                print(f"  {reason}")
    elif ns.cmd == "rate-release":
        from . import significance
        print(json.dumps(significance.run(c, ns.pair, apply=ns.apply,
                                         accept_change=ns.accept_change), indent=2))
    elif ns.cmd == "release":
        from . import release
        out = release.run(c, ns.pair, timestamp=ns.timestamp)
        print(f"{ns.pair}: {out['status']}: {out['path']} ({out['keys']} keys renamed, {out['pointers']} ledger pointers kept in paper/provenance.json)")
    elif ns.cmd == "recover-orphan":
        from . import orphan_recovery
        print(json.dumps(orphan_recovery.recover(c, ns.call_id, apply=ns.apply, expected=ns.expected_sha256), indent=2))
    elif ns.cmd == "recover-usage":
        from . import usage_recovery
        print(json.dumps(usage_recovery.recover(c, ns.call_id, ns.reason,
                         apply=ns.apply, expected=ns.expected_sha256), indent=2))
    elif ns.cmd == "reopen":
        from . import reopen
        try:
            entry = reopen.reopen(c, ns.pair, ns.grant, ns.reason, ns.note)
        except (ValueError, RuntimeError) as error:
            raise SystemExit(f"reopen refused: {error}")
        print(f"{ns.pair}: reopen {entry['n']} from {entry['from']['status']} with {'an' if ns.grant == 'extend' else 'a'} {ns.grant} grant"
              + (f"; archived {', '.join(entry['archived'])}" if entry["archived"] else "")
              + f"\nthe runner reaches it on its next pass; on its own: pathfinder research --pairs {ns.pair}")
    elif ns.cmd == "edit" and ns.recheck:
        if not ns.pair:
            raise SystemExit("--recheck needs a pair")
        checks = edit.recheck(c, ns.pair)
        print(f"{ns.pair}: references rechecked: " + ("; ".join(checks) or "no findings"))
    elif ns.cmd == "edit":
        pairs = [ns.pair] if ns.pair else [p["pair_id"] for p in json.loads(c.path("shortlist.json").read_text())["pairs"]
                                           if research.status(c, p["pair_id"]).get("status") in research.TERMINAL
                                           and edit.status(c, p["pair_id"]).get("status") != "done"]
        for pid in pairs:
            try:
                print(f"{pid}: {edit.run(c, pid, stop=lambda: runner.stopped(c))}")
            except transport.TransportFailed:
                print(f"{pid}: transport failure; run again later")
    elif ns.cmd == "build":
        from . import build
        if ns.reopen:
            if ns.grant is not None:
                raise SystemExit("--reopen and --grant are two commands: a grant adds rounds to a stage that ran out "
                                 "of them, a reopening withdraws a verdict")
            if ns.rounds is None:
                raise SystemExit("--reopen needs --rounds N")
            if bool(ns.reason) == bool(ns.reason_file):
                raise SystemExit("--reopen needs one of --reason TEXT and --reason-file FILE")
            reason = ns.reason
            if ns.reason_file:
                try:
                    reason = Path(ns.reason_file).read_text()
                except (OSError, UnicodeDecodeError) as error:
                    raise SystemExit(f"--reason-file {ns.reason_file} cannot be read: {error}")
            try:
                s = build.reopen(c, ns.pair, ns.rounds, reason or "")
            except ValueError as error:
                raise SystemExit(str(error))
            print(f"{ns.pair}: reopened at round {s['round']}; `pathfinder build {ns.pair}` runs it")
            return
        if ns.rounds is not None or ns.reason_file:
            raise SystemExit("--rounds and --reason-file go with --reopen")
        if ns.grant is not None:
            try:
                build.grant(c, ns.pair, ns.grant, ns.reason or "")
            except ValueError as error:
                raise SystemExit(str(error))
        with runner.Lock(c.thread_dir(ns.pair)):
            try:
                print(f"{ns.pair}: {build.run(c, ns.pair, stop=lambda: runner.stopped(c))}")
            except transport.TransportFailed:
                print(f"{ns.pair}: transport failure; run again later")
    elif ns.cmd == "export":
        print(monitor.export(c, Path(ns.dir), ns.with_sources, ns.zip))
    elif ns.cmd == "restyle":
        from . import restyle
        res = restyle.regenerate(c)
        print(f"rebuilt {res['rebuilt']}, failed {len(res['failed'])}")
        for name, tail in res["failed"]:
            print(f"--- {name}\n{tail[-800:]}")
    elif ns.cmd == "reconcile":
        if ns.pce_grant:
            from . import pce_recovery
            if not ns.pair or not (ns.apply or ns.repair_only) or ns.retire_orphans:
                raise SystemExit("PCE grant requires one pair and --apply or --repair-only")
            print(pce_recovery.apply(c, ns.pair, identity=ns.pce_grant, passes=ns.passes,
                                    fact_checks=ns.fact_checks, reason=ns.reason, resume=not ns.repair_only, accept_change=ns.accept_change))
            return
        pairs = [ns.pair] if ns.pair else [p["pair_id"] for p in json.loads(c.path("shortlist.json").read_text())["pairs"]]
        for path, call in health.orphans(c, None if not ns.pair else set(pairs)):
            print(f"orphaned call record {call.get('attempt_id')} ({call.get('thread')}/{call.get('stage')}/{call.get('actor')}): "
                  "its runner and child are dead" + ("" if ns.apply or ns.repair_only or ns.retire_orphans
                                                        else "; --retire-orphans retires it"))
        if ns.apply or ns.repair_only or ns.retire_orphans:
            for call in health.retire_orphans(c, None if not ns.pair else set(pairs)):
                print(f"  -> retired orphaned call record {call.get('attempt_id')} (event call_abandoned)")
        for pid in [] if ns.retire_orphans else pairs:
            info = reconcile.inspect(c, pid); print(f"{pid}: {info['status']} at {info['stage']} round {info['round']}: {info['action']}")
            if (ns.apply or ns.repair_only) and not info["action"].startswith("nothing"):
                print(f"  -> {reconcile.apply(c, pid, resume=not ns.repair_only, accept_change=ns.accept_change)}")


def explore(c, min_score: float, page: int, passes: int):
    """One pass: append older papers on both sides, flatten them, scan the new pairs, regrow the shortlist."""
    done = 0
    while not runner.stopped(c) and (passes == 0 or done < passes):
        if not runner.guard_ok(c, inflight=0):
            print("budget guard stopped exploration"); return
        added = sum(len(corpus.more(c, side, page)) for side in ("Q", "P"))
        print(f"pass {done + 1}: {added} papers added")
        if not added:
            print("nothing more to fetch"); return
        for side in ("Q", "P"):
            corpus.sources(c, side)
        scan.run(c, stop=lambda: runner.stopped(c))
        out = select.run(c, min_score=min_score)
        print(f"shortlist: {out['n_selected']} pairs at score >= {min_score}")
        done += 1


def paper_due(c, pair_id) -> bool:
    """`pathfinder paper` with no pair: a paper not yet accepted, or, with "presentation": true, an accepted one
    whose presentation pass has not ended."""
    from . import paper, presentation
    s = paper.status(c, pair_id).get("status")
    if s not in paper.ACCEPTED_STATES:
        return True
    return (s == "ACCEPTED" and presentation.enabled(c)
            and presentation.state(c, pair_id).get("state") not in presentation.TERMINAL)


if __name__ == "__main__":
    sys.exit(main())

