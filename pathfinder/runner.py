"""The research loop: seats, rolling admission, budget guard, stop as a drain, health flag."""
from __future__ import annotations
import copy, hashlib, json, os, signal, time
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from pathlib import Path
from . import research
from . import alerts, corpus, health
from .admission import Refused


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def create_manifest(campaign) -> dict:
    """@planks("When a comparison run is created")
    @planks("When the campaign is inspected or repeated")
    """
    digests = {side: _digest(campaign.path(f"{side}.jsonl")) for side in ("Q", "P")}
    manifest = {"snapshots": {side: f"{side}.jsonl" for side in ("Q", "P")}, "snapshot_digests": digests}
    campaign.path("manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest


def pair_identity(campaign, pair_id: str) -> str:
    """@planks("When both runs enumerate their cross-corpus pairs")"""
    q, p = (row["id"] for row in corpus.pair_rows(campaign, pair_id))
    return hashlib.sha256(f"{q}\0{p}".encode()).hexdigest()


def result_provenance(campaign, pair_id: str) -> dict:
    """@planks("Given a run produces a result for one cross-corpus pair")"""
    return {
        "record_ids": [row["id"] for row in corpus.pair_rows(campaign, pair_id)],
        "snapshot_digests": [_digest(campaign.path(f"{side}.jsonl")) for side in ("Q", "P")],
    }


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class Lock:
    """One lock file per thread directory holding the owner's pid."""

    def __init__(self, d: Path):
        self.d = Path(d); self.p = self.d / "lock"

    @staticmethod
    def holder(d: Path) -> int | None:
        p = Path(d) / "lock"
        if not p.exists():
            return None
        try:
            pid = int(p.read_text().strip()); os.kill(pid, 0); return pid
        except (ValueError, ProcessLookupError, PermissionError, FileNotFoundError):   # released while read
            return None

    def __enter__(self):
        if Lock.holder(self.d):
            raise RuntimeError(f"{self.d.name} is held by pid {Lock.holder(self.d)}")
        self.d.mkdir(parents=True, exist_ok=True); self.p.write_text(str(os.getpid())); return self

    def __exit__(self, *a):
        self.p.unlink(missing_ok=True)


def stopped(campaign) -> bool:
    """A stop marker on the campaign, or on the parent it runs under (campaign.raw["parent"]): the same
    predicate admission uses, so a refused call and the scheduler always agree that the run is stopping."""
    from .admission import _stop_marker
    return _stop_marker(campaign) is not None


def request_stop(campaign, reason: str, **details):
    campaign.path("stop.json").write_text(json.dumps({"reason": reason, "at": _now(), **details}))
    from . import events
    events.emit(campaign, "stop_requested", reason=reason, scope="campaign",
                failure_class=(details.get("failure") or {}).get("class"))


def _stop_marker_record(campaign) -> dict | None:
    try:
        return json.loads(campaign.path("stop.json").read_text())
    except (OSError, ValueError):
        return None


class PairBlocked(Exception):
    """A pair ended blocked in a stage (for example the editor wrote no note): the pair waits, the run goes on."""


def unhealthy(campaign) -> bool:
    return campaign.path("health.json").exists()


def guard_ok(campaign, inflight: int) -> bool:
    from . import budget
    reason = budget.refusal(campaign, inflight)
    if reason:
        if not stopped(campaign):
            request_stop(campaign, reason)
        return False
    return True


def pending(campaign) -> list[str]:
    """@planks("When Pathfinder admits pending investigations")
    @planks("When the operator runs the research command")
    @planks("Then it records the branch handoff without invoking account editing")
    """
    pairs = [p["pair_id"] for p in json.loads(campaign.path("shortlist.json").read_text())["pairs"]]
    selection = getattr(campaign, "selection", None)
    if selection is not None:                    # a bounded run: unlisted pairs, BLOCKED ones included, are not considered
        pairs = [p for p in pairs if p in selection]
    if getattr(campaign, "_research_only", False):
        return [p for p in pairs if not Lock.holder(campaign.thread_dir(p))
                and research.status(campaign, p).get("status") not in research.TERMINAL | {"BLOCKED", "HANDOFF"}]
    from . import actionability, build, edit
    return [p for p in pairs if not Lock.holder(campaign.thread_dir(p))
            and research.status(campaign, p).get("status") not in {"BLOCKED", "HANDOFF"}
            and edit.status(campaign, p).get("status") != "blocked"
            and (research.status(campaign, p).get("status") not in research.TERMINAL
                 or edit.status(campaign, p).get("status") != "done" or actionability.pending(campaign, p)
                 or build.pending(campaign, p))]


def _work(campaign, pair_id):
    """@planks("When the campaign processes pair \"{pair_id}\" to completion")"""
    with Lock(campaign.thread_dir(pair_id)):
        stop = lambda: stopped(campaign) or unhealthy(campaign)
        result = research.status(campaign, pair_id).get("status")
        stage = research.status(campaign, pair_id).get("stage")
        try:
            if result not in research.TERMINAL:
                result = research.run_thread(campaign, pair_id, stop=stop)
            if result in research.TERMINAL and not stop() and not getattr(campaign, "_research_only", False):
                from . import edit
                stage = "edit"
                if edit.status(campaign, pair_id).get("status") != "done":
                    edited = edit.run(campaign, pair_id, stop=stop)
                    if edited != "done" and not stop():
                        message = f"editor {edited}: {edit.status(campaign, pair_id).get('reason')}"
                        raise PairBlocked(message) if edited == "blocked" else RuntimeError(message)
                from . import build
                if build.pending(campaign, pair_id) and not stop():   # a stage stopped earlier resumes here
                    stage = "build"
                    build.run(campaign, pair_id, stop=stop)
                from . import actionability
                if actionability.pending(campaign, pair_id) and not stop():   # the end of the pipeline
                    stage = "actionability"
                    actionability.run(campaign, pair_id)
                from . import gc
                if gc.enabled(campaign):                 # each finished cycle drops what the record does not need
                    gc.collect_thread(campaign, pair_id)
            elif result in research.TERMINAL:            # research only (or stopping): its installs go
                from . import gc
                if gc.enabled(campaign):
                    gc.collect_thread(campaign, pair_id)
        except Exception as error:
            error.stage = stage if stage in ("edit", "build", "actionability") else research.status(campaign, pair_id).get("stage")
            raise
        return result


def _validate_selection(campaign, pairs) -> list[str]:
    pairs = list(pairs)
    shortlist = {p["pair_id"] for p in json.loads(campaign.path("shortlist.json").read_text())["pairs"]}
    if len(set(pairs)) != len(pairs):
        raise ValueError(f"duplicate pairs in selection: {pairs}")
    missing = [p for p in pairs if p not in shortlist]
    if missing:
        raise ValueError(f"not on the shortlist: {', '.join(missing)}")
    held = [p for p in pairs if Lock.holder(campaign.thread_dir(p))]
    if held:
        raise RuntimeError(f"held by another runner: {', '.join(held)}")
    return pairs


def run(campaign, interval: float = 5.0, pairs=None, accept_change: str | None = None, *, research_only=False):
    """Run under exclusive ownership; an explicit invocation starts a new run.
    pairs: a bounded run over exactly these shortlisted pairs, through research and edit. Unlisted pairs are
    ignored, BLOCKED ones included; when no listed pair has research or edit work left, the run returns at
    once with status nothing-to-run. A listed BLOCKED pair is reported and does not stop the others.
    research_only explicitly stops at terminal research, without editing or actionability; GC removes only installs."""
    # Execution scope is invocation-local, including failure/stop paths and nested coordination.
    campaign = copy.copy(campaign)
    campaign._research_only = bool(research_only)
    from . import substitution
    substitution.reset(campaign)                   # a limit met by an earlier run of this process is not this run's
    if pairs is not None:
        campaign.selection = _validate_selection(campaign, pairs)
    try:
        return _owned_run(campaign, interval, accept_change)
    finally:
        if pairs is not None:
            del campaign.selection


def _owned_run(campaign, interval, accept_change=None):
    with health.owner(campaign, nested=True):
        if stopped(campaign):
            print("stop marker exists; clear it explicitly before restarting")
            return 1
        selection = getattr(campaign, "selection", None)
        if selection is not None and not pending(campaign) and not _blocked(campaign):
            print("nothing to run: every selected pair has finished " +
                  ("research" if campaign._research_only else "research and edit"))
            return 0
        from . import provenance
        try:
            with provenance.run_context(campaign, accept_change):
                return _recorded_run(campaign, interval)
        except provenance.ChangeRefused as refused:
            print(f"refusing to resume: {refused}")
            return 1


def _write_state(campaign):
    """Refresh state.json beside each heartbeat; the state document must never stop a run."""
    try:
        from . import campaign_state
        campaign_state.write(campaign)
    except Exception as error:
        print(f"{_now()} state.json not written: {error!r}")


AGENT_TOOLS = ("codex", "claude")


def launch_record() -> dict:
    """How this runner was started: its parent, process group and session. A runner in its launcher's process
    group ends when that group is torn down, as an agent's tool session is when it ends (proofTree S21)."""
    import subprocess
    ppid = os.getppid()
    try:
        parent = subprocess.run(["ps", "-o", "command=", "-p", str(ppid)], capture_output=True, text=True,
                                timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        parent = ""
    return {"ppid": ppid, "pgid": os.getpgid(0), "sid": os.getsid(0), "own_group": os.getpgid(0) == os.getpid(),
            "parent": parent[:300]}


def warn_if_attached(launch: dict) -> None:
    """A warning, not a refusal: a runner sharing an agent tool session's process group dies with that session."""
    import sys
    parent = (launch.get("parent") or "").lower()
    if not launch.get("own_group") and any(tool in parent for tool in AGENT_TOOLS):
        print(f"warning: this runner shares the process group of an agent tool session ({launch['parent'][:80]}); it and "
              "its calls end when that session ends. Start long runs detached (setsid or nohup, output to a log): "
              "README, Launching long runs.", file=sys.stderr)


def _recorded_run(campaign, interval):
    old = health.read(campaign.path("health.json"))
    metadata = {"run_id": campaign.run_id, "pid": os.getpid(), "status": "running",
                "started_at": time.time(), "heartbeat_at": time.time(),
                "last_progress": None, "previous_failure": old, "launch": launch_record(),
                "stages": ["research"] if campaign._research_only else ["research", "edit"]}
    warn_if_attached(metadata["launch"])
    campaign.path("health.json").unlink(missing_ok=True)
    health.write(campaign.path("runner.json"), metadata); _write_state(campaign)
    try:
        result = _run(campaign, interval, metadata)
        metadata["status"] = "failed" if unhealthy(campaign) else "stopped" if stopped(campaign) else "blocked" if result else "finished"
        if getattr(campaign, "selection", None) is not None:
            metadata["selection"] = list(campaign.selection)
        return result
    except BaseException as error:
        metadata.update(status="failed", error=repr(error))
        alerts.emit(campaign, "runner failed", campaign.path("runner.json"))
        raise
    finally:
        metadata.update(heartbeat_at=time.time(), finished_at=time.time())
        from . import events
        events.emit(campaign, "run_finished", status=metadata.get("status"), error=metadata.get("error"))
        health.write(campaign.path("runner.json"), metadata); _write_state(campaign)


def _run(campaign, interval, metadata):
    """@planks("When the operator runs the research command")"""
    futures = {}
    interrupted = {"n": 0}

    def on_int(*_):
        interrupted["n"] += 1
        if interrupted["n"] == 1:
            request_stop(campaign, "interrupt"); print("stop requested: draining calls in flight; Ctrl-C again to abort")
        else:
            os._exit(130)

    previous = signal.signal(signal.SIGINT, on_int)
    try:
        with ThreadPoolExecutor(campaign.seats) as ex:
            _loop(campaign, ex, interval, futures, metadata)
    finally:
        signal.signal(signal.SIGINT, previous)
    blocked = _blocked(campaign)
    if blocked:
        print(f"blocked investigations require reconcile: {', '.join(blocked)}")
        alerts.emit(campaign, "research blocked", campaign.path("threads"))
    return 1 if unhealthy(campaign) or blocked else 0


def _blocked(campaign) -> list[str]:
    """BLOCKED pairs in scope: the whole shortlist, or only the selection of a bounded run."""
    selection = getattr(campaign, "selection", None)
    from . import edit
    return [p["pair_id"] for p in json.loads(campaign.path("shortlist.json").read_text())["pairs"]
            if (selection is None or p["pair_id"] in selection)
            and (research.status(campaign, p["pair_id"]).get("status") == "BLOCKED"
                 or (not getattr(campaign, "_research_only", False)
                     and edit.status(campaign, p["pair_id"]).get("status") == "blocked"))]


def _loop(campaign, ex, interval, futures, metadata):
    """@planks("When the operator requests a stop")"""
    metadata.setdefault("consecutive_failures", 0)
    metadata.setdefault("pair_failures", {})          # a pair is retried once, whatever succeeds elsewhere
    while True:
        metadata.update(heartbeat_at=time.time(), active_pairs=list(futures.values()),
                        status="draining" if stopped(campaign) or unhealthy(campaign) else "running")
        health.write(campaign.path("runner.json"), metadata); _write_state(campaign)
        from . import substitution
        limit = substitution.ended(campaign) is not None       # a call ended at a usage limit: admit no more, drain, end
        queue = [] if (stopped(campaign) or unhealthy(campaign) or limit) else pending(campaign)
        seats = 1 if metadata["consecutive_failures"] else campaign.seats     # after a failure, probe with one seat
        for pair_id in queue:
            if len(futures) >= seats:
                break
            if pair_id in futures.values():
                continue
            if not guard_ok(campaign, inflight=len(futures) + 1):
                break
            futures[ex.submit(_work, campaign, pair_id)] = pair_id
            print(f"{_now()} admitted {pair_id} ({len(futures)}/{campaign.seats} seats)")
        if not futures:
            if limit:
                print("ended at a usage limit: the pairs go on at the next run after the reset"); return
            if stopped(campaign) or unhealthy(campaign) or not pending(campaign):
                done = ("selected pairs finished " + ("research" if campaign._research_only else "research and edit")
                        if getattr(campaign, "selection", None) is not None else "all threads terminal")
                print("failure: inspect `pathfinder health`" if unhealthy(campaign) else "stopped" if stopped(campaign) else done); return
            time.sleep(interval); continue
        done, _ = wait(list(futures), timeout=interval, return_when=FIRST_COMPLETED)
        for f in done:
            pair_id = futures.pop(f)
            try:
                result = f.result()
                metadata["consecutive_failures"] = 0
                print(f"{_now()} {pair_id}: {result}")
                from . import edit
                if result in research.TERMINAL and (campaign._research_only or edit.status(campaign, pair_id).get("status") == "done"):
                    metadata["last_progress"] = {"pair": pair_id, "result": result, "at": _now()}
            except Refused as e:
                print(f"{_now()} {pair_id}: refused ({e}); stopping")
                if not stopped(campaign):
                    request_stop(campaign, f"refused: {e}")
            except PairBlocked as e:
                print(f"{_now()} {pair_id}: blocked ({e})")
                with campaign.path("failures.jsonl").open("a") as stream:
                    stream.write(json.dumps({"run_id": campaign.run_id, "at": _now(), "pair": pair_id, "stage": "edit",
                                             "reason": str(e), "counted": False}) + "\n")
            except Exception as e:
                print(f"{_now()} {pair_id}: error {e!r}")
                metadata["consecutive_failures"] = metadata.get("consecutive_failures", 0) + 1
                metadata["pair_failures"][pair_id] = metadata["pair_failures"].get(pair_id, 0) + 1
                failure = {"run_id": campaign.run_id, "at": _now(), "pair": pair_id,
                           "stage": getattr(e, "stage", None), "reason": repr(e),
                           "receipts": "receipts.jsonl", "counted": True,
                           "consecutive": metadata["consecutive_failures"]}
                with campaign.path("failures.jsonl").open("a") as stream:
                    stream.write(json.dumps(failure) + "\n")
                # the first failure is retried with one seat; the second in a row needs a person or the supervisor
                stop = _stop_marker_record(campaign)
                campaign_wide = ((stop or {}).get("failure") or {}).get("scope") == "campaign"
                repeated = metadata["pair_failures"][pair_id] >= 2
                if (metadata["consecutive_failures"] >= 2 or repeated or campaign_wide) and not unhealthy(campaign):
                    health.write(campaign.path("health.json"), failure)
                    alerts.emit(campaign, "runner stage failed twice in a row", campaign.path("health.json"))


PAPER_DONE = {"ACCEPTED", "CLEARED", "RELEASED", "PAUSE-ON-AMEND"}
STAGE_SETS = {("research",), ("research", "edit"), ("research", "edit", "paper")}


def pair_complete(campaign, pair_id, stages=("research", "edit", "paper")) -> bool:
    """Complete over the requested stages: research terminal and edit done; with paper, also either research
    is not DRAFT or the paper is ACCEPTED or PAUSE-ON-AMEND; with "presentation": true, an ACCEPTED paper also
    needs its presentation pass ended (CLEARED, or stopped for the operator).
    The explicit ("research",) scope requires terminal research only."""
    from . import edit, paper, presentation
    if research.status(campaign, pair_id).get("status") not in research.TERMINAL:
        return False
    if tuple(stages) == ("research",):
        return True
    if edit.status(campaign, pair_id).get("status") != "done":
        return False
    if "paper" in stages and research.status(campaign, pair_id).get("status") == "DRAFT":
        p = paper.status(campaign, pair_id).get("status")
        if p == "ACCEPTED" and presentation.enabled(campaign):
            return presentation.state(campaign, pair_id).get("state") in presentation.TERMINAL
        return p in PAPER_DONE
    return True


def run_pair(campaign, pair_id: str, stages=("research", "edit", "paper"), interval: float = 5.0,
             accept_change: str | None = None, links: dict | None = None) -> dict:
    """One shortlisted pair through the requested stages, resuming where it stands: research and edit as a
    bounded run, then, for a DRAFT, the paper under campaign ownership and the thread lock. Returns each
    stage's status and the research run's exit code."""
    stages = tuple(stages)
    if stages not in STAGE_SETS:
        raise ValueError(f"stages must be one of {sorted(STAGE_SETS)}, got {stages}")
    _validate_selection(campaign, [pair_id])       # always, before any completion shortcut or paper resume
    from . import provenance
    with provenance.run_context(campaign, accept_change, links):   # one run for research, edit and paper; may refuse
        return _run_pair(campaign, pair_id, stages, interval)


def _run_pair(campaign, pair_id, stages, interval) -> dict:
    from . import edit, paper
    code = 0
    research_only = stages == ("research",)
    if not pair_complete(campaign, pair_id, ("research",) if research_only else ("research", "edit")):
        code = run(campaign, interval=interval, pairs=[pair_id], research_only=research_only)
    out = {"code": code, "research": research.status(campaign, pair_id).get("status"),
           "edit": edit.status(campaign, pair_id).get("status"), "paper": paper.status(campaign, pair_id).get("status")}
    def paper_due():
        return (research.status(campaign, pair_id).get("status") == "DRAFT"
                and edit.status(campaign, pair_id).get("status") == "done"
                and paper.status(campaign, pair_id).get("status") not in PAPER_DONE
                and not stopped(campaign) and not unhealthy(campaign))
    if "paper" in stages and code == 0 and paper_due():
        with health.owner(campaign, nested=True), Lock(campaign.thread_dir(pair_id)):
            if paper_due():                          # re-read under ownership: state may have moved meanwhile
                out["paper"] = paper.run(campaign, pair_id, stop=lambda: stopped(campaign) or unhealthy(campaign))
            else:
                out["paper"] = paper.status(campaign, pair_id).get("status")
    from . import presentation
    def present_due():
        return (presentation.enabled(campaign) and research.status(campaign, pair_id).get("status") == "DRAFT"
                and paper.status(campaign, pair_id).get("status") == "ACCEPTED"
                and presentation.state(campaign, pair_id).get("state") not in presentation.TERMINAL
                and not stopped(campaign) and not unhealthy(campaign))
    if "paper" in stages and code == 0 and present_due():
        with health.owner(campaign, nested=True), Lock(campaign.thread_dir(pair_id)):
            if present_due():
                presentation.run(campaign, pair_id)
            out["paper"] = paper.status(campaign, pair_id).get("status")
    out["complete"] = pair_complete(campaign, pair_id, stages)
    return out
