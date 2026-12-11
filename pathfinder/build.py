"""The build stage's gate material (plans/2026-12-01-build-stage.md): the candidate a deployment's product
amounts to, and the record of what the deployment's check found on it.

    "build": {"product": ["rule.py", "feeds/*.json"], "rounds": 3},
    "extensions": {"path": "deploy", "build_check": "checks:run"}

The product lives in threads/<unit>/build/product. "product" declares its files, as paths or patterns relative
to that folder; the candidate's hash covers exactly those files, and a candidate with a declared file missing
has no hash. The check is trusted deployment code, called as build_check(campaign, unit, product_dir), and
returns {"passed": bool, "summary": str} with, optionally, "final" (a failure no further round should try to
remove), "inputs" (an object fixing what it ran against) and "details" (a path inside the stage folder). Each
result is one line of threads/<unit>/build/checks.jsonl, recorded against the hash of the candidate it ran on.
A check can be run again on the same candidate; the latest result for a hash is the one that counts. A check
that raises, or returns something else, or changes the candidate, is an operational failure (CheckFailed): no
result is recorded."""
from __future__ import annotations
import hashlib, json, time
from pathlib import Path
from . import events, extensions

DEFAULT_ROUNDS = 3


class Incomplete(Exception):
    """The candidate lacks a file the deployment declared: it has no hash and cannot be checked or accepted."""


class CheckFailed(Exception):
    """The deployment's check did not produce a result: an operational failure, never a verdict on the product."""


def settings(campaign) -> dict:
    return dict((campaign.raw or {}).get("build") or {})


def enabled(campaign) -> bool:
    """The stage runs only when the campaign has a build section and names a check."""
    return bool(settings(campaign)) and bool(((campaign.raw or {}).get("extensions") or {}).get("build_check"))


def rounds(campaign) -> int:
    return int(settings(campaign).get("rounds", DEFAULT_ROUNDS))


def stage_dir(campaign, unit: str) -> Path:
    return campaign.thread_dir(unit) / "build"


def product_dir(campaign, unit: str) -> Path:
    return stage_dir(campaign, unit) / "product"


def _declared(campaign) -> list[str]:
    declared = settings(campaign).get("product") or []
    if not isinstance(declared, list) or not declared:
        raise ValueError('"build": "product" must list the product\'s files')
    for pattern in declared:
        parts = Path(pattern).parts if isinstance(pattern, str) else ()
        if not parts or Path(pattern).is_absolute() or ".." in parts:
            raise ValueError(f'"build": "product": {pattern!r} is not a path inside the product folder')
    return declared


def files(campaign, unit: str) -> tuple[list[Path], list[str]]:
    """The candidate's files, sorted, and the declared entries that match no file."""
    root = product_dir(campaign, unit)
    found, missing = set(), []
    for pattern in _declared(campaign):
        matched = [f for f in root.glob(pattern) if f.is_file() and f.resolve().is_relative_to(root.resolve())]
        if not matched:
            missing.append(pattern)
        found.update(matched)
    return sorted(found), missing


def candidate(campaign, unit: str) -> str | None:
    """sha256 over the sorted (relative path, file sha256) of the declared files; None while one is missing."""
    found, missing = files(campaign, unit)
    if missing:
        return None
    root = product_dir(campaign, unit)
    listing = [[f.relative_to(root).as_posix(), hashlib.sha256(f.read_bytes()).hexdigest()] for f in found]
    return hashlib.sha256(json.dumps(listing).encode()).hexdigest()


def _read(result, stage: Path) -> dict:
    if not isinstance(result, dict):
        raise CheckFailed(f"the check returned {type(result).__name__}, not an object")
    if not isinstance(result.get("passed"), bool):
        raise CheckFailed('the check\'s result has no boolean "passed"')
    if not isinstance(result.get("summary"), str) or not result["summary"].strip():
        raise CheckFailed('the check\'s result has no "summary"')
    inputs = result.get("inputs", {})
    if not isinstance(inputs, dict):
        raise CheckFailed('the check\'s "inputs" must be an object')
    details = result.get("details")
    if details is not None:
        if not isinstance(details, str) or not (stage / details).resolve().is_relative_to(stage.resolve()) \
                or not (stage / details).is_file():
            raise CheckFailed(f'the check\'s "details" {details!r} is not a file inside the stage folder')
    passed = result["passed"]
    return {"passed": passed, "final": bool(result.get("final")) and not passed,   # a pass always goes to the verifier
            "summary": result["summary"].strip(), "inputs": inputs, "details": details}


def run_check(campaign, unit: str, round: int) -> dict:
    """Run the deployment's check on the current candidate and record the result against its hash."""
    sha = candidate(campaign, unit)
    if sha is None:
        raise Incomplete("the product lacks declared files: " + ", ".join(files(campaign, unit)[1]))
    stage = stage_dir(campaign, unit)
    try:
        check = extensions.load(campaign, "build_check")
        if check is None:
            raise CheckFailed("no build_check extension is configured")
        returned = check(campaign, unit, product_dir(campaign, unit))
    except CheckFailed:
        raise
    except Exception as error:                       # the deployment's failure: reported, never taken for a verdict
        raise CheckFailed(f"{type(error).__name__}: {error}") from error
    if candidate(campaign, unit) != sha:
        raise CheckFailed("the check changed the candidate it was checking")
    row = {"candidate_sha256": sha, "round": round, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           **_read(returned, stage)}
    with open(stage / "checks.jsonl", "a") as stream:
        stream.write(json.dumps(row) + "\n")
    events.emit(campaign, "build_check", unit=unit, round=round, candidate_sha256=sha, passed=row["passed"],
                final=row["final"])
    return row


def results(campaign, unit: str) -> list[dict]:
    try:
        lines = (stage_dir(campaign, unit) / "checks.jsonl").read_text().splitlines()
    except OSError:
        return []
    return [json.loads(line) for line in lines if line.strip()]


def latest(campaign, unit: str, sha: str | None) -> dict | None:
    """The result that counts for a candidate: the last one recorded against its hash."""
    return next((row for row in reversed(results(campaign, unit)) if row["candidate_sha256"] == sha), None)


# --- the stage -----------------------------------------------------------------------------------------------
#
# After edit, for a thread that ended DRAFT: the consolidating role writes a builder's brief, the verifier
# reviews it once, then rounds of proposer, check and verifier. The engine runs the check, once per round, on
# the candidate the proposer left; the verifier reads the result. ACCEPT stands only when the latest result for
# that exact candidate passed, and is otherwise recorded as overridden and taken as ITERATE. Status lives in
# threads/<unit>/build/build.json: running, accepted, paused, blocked, stopped. A blocked or stopped stage
# resumes at the step it reached; the runner takes a stopped one up again and leaves a blocked one to the
# operator. The stage cannot change the research outcome, the note, its edit record, a frozen brief or its
# own record: each is restored after a model call that changed it.

DONE = {"accepted", "paused"}
BRIEF = "build/brief.md"


def status(campaign, unit: str) -> dict:
    p = stage_dir(campaign, unit) / "build.json"
    return json.loads(p.read_text()) if p.exists() else {"status": "none"}


def _set(campaign, unit: str, **kw) -> dict:
    from .thread import _atomic_write, _now
    s = status(campaign, unit); before = dict(s); s.update(kw, updated=_now())
    stage_dir(campaign, unit).mkdir(parents=True, exist_ok=True)
    _atomic_write(stage_dir(campaign, unit) / "build.json", json.dumps(s, indent=1).encode())
    events.transition(campaign, unit, "build", before, s)
    return s


def _eligible(campaign, unit: str) -> bool:
    from . import edit, research
    return (enabled(campaign) and research.status(campaign, unit).get("status") == "DRAFT"
            and edit.status(campaign, unit).get("status") == "done")


def pending(campaign, unit: str) -> bool:
    """Enabled, the thread a DRAFT with its note edited, and the stage neither ended nor blocked."""
    return _eligible(campaign, unit) and status(campaign, unit).get("status") not in DONE | {"blocked"}


def grant(campaign, unit: str, more: int, reason: str) -> dict:
    """The operator's grant of further rounds to a stage that ran out of them, with its reason kept in the
    stage's record. Nothing else is reopened this way: a verifier's pause and a final check result stand."""
    from .thread import _now
    s = status(campaign, unit)
    if s.get("status") != "paused" or not str(s.get("reason") or "").startswith("rounds exhausted"):
        raise ValueError(f"{unit}: a grant adds rounds to a build stage paused on exhausted rounds; this one is "
                         f"{s.get('status')}" + (f" ({s['reason']})" if s.get("reason") else ""))
    if int(more) < 1:
        raise ValueError("a grant adds at least one round")
    if not str(reason or "").strip():
        raise ValueError("a grant needs its reason")
    history = list(s.get("history") or []) + [{"at": _now(), "rounds": int(more), "reason": reason.strip(),
                                               "from_reason": s.get("reason")}]
    return _set(campaign, unit, status="stopped", step="propose", round=s["round"] + 1, checked_sha256=None,
                grant=int(s.get("grant") or 0) + int(more), reason=f"granted {int(more)} more round(s)", history=history)


OUTSIDE = "A review outside this stage, made after {when}, asks for this correction"


def reopen(campaign, unit: str, more: int, reason: str) -> dict:
    """A correction from outside to a finished stage (statarb, 11 December 2026: its own reviewer refused an
    accepted rule for a fault the builder could fix, and the paper ended). An acceptance, or the verifier's
    pause, is withdrawn; the builder gets the reason as its task for `more` rounds, the verifier reads it in the
    history, the brief is kept, and the check and the verdict run as in any round. It only changes the state.
    A pause on exhausted rounds is a grant's case; a final check result and a blocked stage are not reopened."""
    from .thread import _now
    s = status(campaign, unit)
    state, why = s.get("status"), str(s.get("reason") or "")
    if state == "paused" and why.startswith("rounds exhausted"):
        raise ValueError(f"{unit}: this build stage is paused on exhausted rounds; --grant adds rounds to it")
    if state == "paused" and why.startswith("final check result"):
        raise ValueError(f"{unit}: this build stage ended on a final check result, which stands ({why})")
    if state not in DONE:
        raise ValueError(f"{unit}: a reopening is for an accepted build stage or one its verifier paused; this one "
                         f"is {state}" + (f" ({why})" if why else ""))
    if int(more) < 1:
        raise ValueError("a reopening gives at least one round")
    if not str(reason or "").strip():
        raise ValueError("a reopening needs its reason: the correction to make")
    reason = reason.strip()
    history = list(s.get("history") or []) + [{
        "at": _now(), "kind": "reopen", "rounds": int(more), "reason": reason, "after_round": s["round"],
        "from_status": state, "from_reason": s.get("reason"), "product_sha256": s.get("product_sha256")}]
    when = "the product was accepted" if state == "accepted" else "the reviewer paused the stage"
    events.emit(campaign, "build_reopened", unit=unit, after_round=s["round"], rounds=int(more), from_status=state,
                product_sha256=s.get("product_sha256"))
    return _set(campaign, unit, status="stopped", step="propose", round=s["round"] + 1, checked_sha256=None,
                product_sha256=None, action=OUTSIDE.format(when=when) + ":\n" + reason,
                grant=s["round"] + int(more) - rounds(campaign),     # the rounds of the correction, no unused earlier ones
                reason=f"reopened for {int(more)} round(s) on a correction from outside the stage", history=history)


def _guarded(campaign, unit: str, frozen_brief: bool) -> dict:
    d = campaign.thread_dir(unit)
    names = ["status.json", "edited/edit.json", "edited/note.tex", "build/build.json", "build/checks.jsonl",
             "build/verdicts.json"] + ([BRIEF] if frozen_brief else [])
    return {name: (d / name).read_bytes() if (d / name).exists() else None for name in names}


def _restore(campaign, unit: str, before: dict) -> list[str]:
    from .thread import _atomic_write
    d, changed = campaign.thread_dir(unit), []
    for name, data in before.items():
        now = (d / name).read_bytes() if (d / name).exists() else None
        if now != data:
            changed.append(name)
            if data is None:
                (d / name).unlink()
            else:
                _atomic_write(d / name, data)
    return changed


def _call(campaign, unit: str, stage: str, actor: str, tag: str, prompt: str, *, reads: bool, seconds: int,
          schema: dict | None = None, frozen_brief: bool = True):
    """One model call of the stage, with what the stage must not change restored after it."""
    from . import transport
    request = transport.ModelRequest(
        identity=f"{unit}:{stage}:{tag}", prompt=prompt, model=campaign.model, tools=True, search=False,
        cwd=campaign.thread_dir(unit), timeout=seconds, thread=unit, stage=stage, actor=actor, reads=reads, schema=schema)
    before = _guarded(campaign, unit, frozen_brief)
    try:
        result = transport.execute(campaign, request)
    finally:
        changed = _restore(campaign, unit, before)
        if changed:
            _set(campaign, unit, restored=sorted(set(status(campaign, unit).get("restored") or []) | set(changed)))
    if result["transport_failed"] or result.get("error") and schema is None:
        raise transport.TransportFailed(unit, failure=result.get("failure"))
    return request, result


def _history(campaign, unit: str) -> str:
    """Each earlier round: what the check found and what the verifier decided."""
    verdicts_file = stage_dir(campaign, unit) / "verdicts.json"
    verdicts = json.loads(verdicts_file.read_text()) if verdicts_file.exists() else []
    checks = {r["round"]: r for r in results(campaign, unit)}                # the latest check of each round
    current, out = status(campaign, unit).get("round", 1), []
    for n in range(1, current):
        check, verdict = checks.get(n), next((v for v in reversed(verdicts) if v["round"] == n), None)
        lines = [f"### round {n}"]
        lines.append(f"Check: {'passed' if check['passed'] else 'did not pass'}. {check['summary']}" if check
                     else "Check: not run, the product lacked declared files.")
        if verdict:
            lines.append(f"Reviewer: {verdict['decision']}"
                         + (" (not taken: the check had not passed on that product)" if verdict.get("overridden") else "")
                         + f". {verdict.get('reason') or ''}".rstrip())
            if verdict.get("action"):
                lines.append(f"Asked for: {verdict['action']}")
        out.append("\n".join(lines))
    for entry in status(campaign, unit).get("history") or []:        # kept at the end, so a shortened history shows them
        if entry.get("kind") == "reopen":
            when = "the product was accepted" if entry.get("from_status") == "accepted" else "the reviewer paused the stage"
            out.append(f"### correction from outside, after round {entry['after_round']}\n"
                       + OUTSIDE.format(when=when) + f":\n{entry['reason']}")
    return "\n\n".join(out) or "None: this is the first round."


def _recent(text: str) -> str:
    """The stage's history shortened: the last two rounds in full, a count of the ones before."""
    rounds = text.split("### round ")
    if len(rounds) <= 3:
        return text
    return f"({len(rounds) - 3} earlier rounds omitted; see build/verdicts.json and build/checks.jsonl)\n\n### round " \
           + "### round ".join(rounds[-2:])


def _values(campaign, unit: str) -> dict:
    s = status(campaign, unit)
    return {"PRODUCT": settings(campaign).get("description") or "the deployment's product",
            "BRIEF": BRIEF, "NOTE": "edited/note.tex", "PRODUCT_DIR": str(product_dir(campaign, unit).resolve()),
            "DECLARED": ", ".join(_declared(campaign)), "ROUND": s.get("round", 1),
            "ROUNDS": rounds(campaign) + int(s.get("grant") or 0)}


def _context(campaign, unit: str, stage: str, role: str, extra: list, suffix: str = "", **values) -> str:
    from . import context
    from .thread import _prompt
    d = campaign.thread_dir(unit)
    task = "## your task\n\n" + _prompt(campaign, role, **{**_values(campaign, unit), **values}) + suffix
    sections = [context.Section("builder's brief", path=d / BRIEF), context.Section("accepted note", path=d / "edited" / "note.tex"),
                *extra, context.Section("", text=task, keep=True)]
    return context.build(campaign, stage, [s for s in sections if s.path is None or s.path.exists()],
                         tools=True, cwd=d, unit=unit)


def _seconds(campaign, name: str, like: str, default: int) -> int:
    allowances = campaign.allowances or {}
    return int(allowances.get(name, allowances.get(like, default)))


def run(campaign, unit: str, stop=lambda: False) -> str:
    """The stage for one unit, resuming at the step it reached. "skipped" when the campaign has no build stage,
    the thread is not a DRAFT or its note is not edited."""
    from . import transport
    from .admission import Refused
    from .thread import Stopped, OVERSIZE_FAILURE
    if not _eligible(campaign, unit):
        return "skipped"
    if status(campaign, unit).get("status") in DONE:
        return status(campaign, unit)["status"]
    try:
        _declared(campaign)
        outcome = _run(campaign, unit, stop)
    except ValueError as error:
        return _set(campaign, unit, status="blocked", reason=f"configuration: {error}")["status"]
    except Stopped:
        return _set(campaign, unit, status="stopped", reason="stop requested")["status"]
    except Refused as refused:
        return _set(campaign, unit, status="stopped", reason=f"refused: {refused}")["status"]
    except transport.PromptTooLarge as error:
        return _set(campaign, unit, status="blocked", reason=str(error), failure=OVERSIZE_FAILURE)["status"]
    except transport.TransportFailed as failed:
        _set(campaign, unit, status="stopped", reason=transport.stopped_reason(failed.failure), failure=failed.failure)
        raise
    if outcome == "accepted":
        from . import consumer
        consumer.run(campaign, unit)                 # what follows acceptance is the deployment's
    return outcome


def _run(campaign, unit: str, stop) -> str:
    from . import context, contracts
    from .thread import _atomic_write, _check, _now
    d, stage = campaign.thread_dir(unit), stage_dir(campaign, unit)
    product_dir(campaign, unit).mkdir(parents=True, exist_ok=True)
    proposer = campaign.peers[0]
    s = status(campaign, unit)
    s = _set(campaign, unit, status="running", step=s.get("step") or "brief", round=s.get("round") or 1,
             reason=None, failure=None,
             note_sha256=s.get("note_sha256") or hashlib.sha256((d / "edited" / "note.tex").read_bytes()).hexdigest())

    def end(state: str, reason: str, **kw) -> str:
        return _set(campaign, unit, status=state, reason=reason, **kw)["status"]

    def judged(role: str, contract: str, tag: str, extra: list) -> dict | None:
        """A verifier's reply read under its contract, repaired at most once; None when it stays unreadable."""
        prompt = _context(campaign, unit, "build_verify", role, extra, suffix=contracts.fields_section(campaign, contract))
        request, result = _call(campaign, unit, "build_verify", "verifier", tag, prompt, reads=True,
                                seconds=_seconds(campaign, "build_verify_seconds", "verify_seconds", 600),
                                schema=contracts.schema_of(contracts.contract_for(campaign, contract)))
        value, result = contracts.judge(campaign, request, result, contract)
        if value is None:
            from . import transport
            if result.get("transport_failed"):
                raise transport.TransportFailed(unit, failure=result.get("failure"))
            end("blocked", f"contract: {role}: {(result.get('error') or '').removeprefix('contract: ')}", failure=result.get("failure"))
        return value

    def next_round(action: str, why: str) -> str | None:
        if s["round"] >= rounds(campaign) + int(s.get("grant") or 0):
            return end("paused", f"rounds exhausted: {why}", action=action)
        _set(campaign, unit, round=s["round"] + 1, step="propose", action=action, checked_sha256=None)
        return None

    while True:
        _check(stop)
        s = status(campaign, unit)
        step = s["step"]
        if step == "brief":
            correction = ("\nA reviewer read your earlier brief, which is still at that path, and asks for these "
                          f"corrections. Make them in place:\n{s['correction']}\n") if s.get("correction") else ""
            prompt = _context(campaign, unit, "build_brief", "build_brief", [], CORRECTION=correction)
            _call(campaign, unit, "build_brief", proposer, f"brief:{s.get('brief_reviews', 0)}", prompt, reads=False,
                  seconds=_seconds(campaign, "build_brief_seconds", "consolidate_seconds", 900), frozen_brief=False)
            if not (d / BRIEF).is_file() or not (d / BRIEF).read_text(errors="replace").strip():
                return end("blocked", "the brief's author wrote no build/brief.md")
            _set(campaign, unit, step="brief_review")
        elif step == "brief_review":
            v = judged("build_brief_review", "build_brief_review", f"brief-review:{s.get('brief_reviews', 0)}", [])
            if v is None:
                return "blocked"
            if v["decision"] == "ACCEPT":
                _set(campaign, unit, step="propose", correction=None,
                     brief_sha256=hashlib.sha256((d / BRIEF).read_bytes()).hexdigest())
            elif s.get("brief_reviews", 0) >= 1:                  # corrected once already
                return end("paused", f"the builder's brief was refused twice: {v.get('action')}")
            else:
                _set(campaign, unit, step="brief", brief_reviews=1, correction=v.get("action") or "")
        elif step == "propose":
            task = (f"Your task this round: {s['action']}" if s.get("action")
                    else "Your task this round: build the product from the brief and the note.")
            prompt = _context(campaign, unit, "build", "build",
                              [context.Section("rounds so far", text=_history(campaign, unit), project=_recent)], TASK=task)
            _, result = _call(campaign, unit, "build", proposer, f"round:{s['round']}", prompt, reads=False,
                              seconds=_seconds(campaign, "build_seconds", "edit_seconds", 900))
            (stage / f"builder-{s['round']}.md").write_text(result.get("text") or "")
            _set(campaign, unit, step="check")
        elif step == "check":
            sha = candidate(campaign, unit)
            if sha is None:
                missing = "the product lacks declared files: " + ", ".join(files(campaign, unit)[1])
                outcome = next_round(f"Write the missing files. {missing}", missing)
                if outcome:
                    return outcome
                continue
            known = latest(campaign, unit, sha)
            if known is None or known["round"] != s["round"]:    # a result of this round on this candidate is kept
                try:
                    known = run_check(campaign, unit, s["round"])
                except CheckFailed as failed:                    # the deployment's failure: no round is used
                    return end("blocked", f"check: {failed}")
            if known["final"]:
                return end("paused", f"final check result: {known['summary']}", product_sha256=sha)
            _set(campaign, unit, step="verify", checked_sha256=sha)
        elif step == "verify":
            check = latest(campaign, unit, s["checked_sha256"])
            shown = (f"Candidate {s['checked_sha256']}, round {s['round']}: the check "
                     f"{'PASSED' if check['passed'] else 'DID NOT PASS'}.\n\n{check['summary']}"
                     + (f"\n\nFull output: build/{check['details']}" if check.get("details") else ""))
            v = judged("build_verify", "build_verify", f"round:{s['round']}",
                       [context.Section("rounds so far", text=_history(campaign, unit), project=_recent),
                        context.Section("the check on the current product", text=shown, keep=True)])
            if v is None:
                return "blocked"
            now = candidate(campaign, unit)
            if now != s["checked_sha256"]:
                return end("blocked", "the product changed after its check; the check must run again before a verdict",
                           step="check")
            verdict = {"round": s["round"], "at": _now(), "candidate_sha256": now, **v}
            counts = latest(campaign, unit, now)
            passed = bool(counts and counts["passed"])
            if v["decision"] == "ACCEPT" and not passed:
                verdict["overridden"] = True
                events.emit(campaign, "build_accept_overridden", unit=unit, round=s["round"], candidate_sha256=now)
            verdicts_file = stage / "verdicts.json"
            history = json.loads(verdicts_file.read_text()) if verdicts_file.exists() else []
            _atomic_write(verdicts_file, json.dumps(history + [verdict], indent=1).encode())
            if v["decision"] == "ACCEPT" and passed:
                return end("accepted", v.get("reason"), product_sha256=now, step="done")
            if v["decision"] == "PAUSE":
                return end("paused", v.get("reason") or "the verifier paused the build", product_sha256=now)
            action = (f"The check did not pass on your product, so its acceptance was not taken. {check['summary']}"
                      if v["decision"] == "ACCEPT" else v.get("action") or v.get("reason") or "address the reviewer's reason")
            outcome = next_round(action, v.get("reason") or check["summary"])
            if outcome:
                return outcome
        else:
            return end("blocked", f"unknown step {step!r} in build.json")
