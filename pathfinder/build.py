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
