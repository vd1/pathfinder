"""Calls that ended without a total: an estimate of what they used, and a receipt for those the engine did not
live to record (statarb's break test, 11 December 2026: four calls killed with the engine left no receipt and a
timed-out build call left one without counters, about 10 USD of 60 in no account).

The estimate is kept apart from the accounting counters, which only a complete total fills, and enters no
budget. On Claude each assistant event carries the usage of one request to the provider: the input, cache-write
and cache-read counts are final and are summed once per message; the output count of a streamed message is a
placeholder of a few tokens, so output stays unknown. On Codex the last cumulative snapshot is taken, when the
stream carried one. A cost is given only when the campaign's price table has a rate for each kind of input.

A call record whose engine and child are dead, and whose journal shows the call reached a model, becomes a
receipt with outcome "interrupted": the seconds run to the journal's last write. A Codex peer is left to
`recover-orphan`, which binds its own evidence; a record with no journal never reached a model and is retired by
`reconcile --retire-orphans` as before."""
from __future__ import annotations
import hashlib
import json
import time

ERROR = "the engine died during this call; receipt written afterwards from the call record and the journal"


def _events(lines):
    for line in lines:
        try:
            event = json.loads(line)
        except (ValueError, TypeError):
            continue
        if isinstance(event, dict):
            yield event


def _count(value):
    return value if type(value) is int and value >= 0 else 0


def estimate(campaign, backend, model, lines) -> dict | None:
    """What the stream reported before it ended, or None when it reported no usage."""
    if backend == "claude":
        messages = {}
        for event in _events(lines):
            message = event.get("message") if event.get("type") == "assistant" else None
            if isinstance(message, dict) and isinstance(message.get("usage"), dict):
                messages[message.get("id")] = message["usage"]     # one request, however many content events
        if not messages:
            return None
        total = lambda key: sum(_count(u.get(key)) for u in messages.values())
        e = {"basis": "sum of message usage up to the last complete message; output not reported",
             "messages": len(messages), "input_tokens": total("input_tokens"),
             "cache_write": total("cache_creation_input_tokens"), "cache_read": total("cache_read_input_tokens"),
             "output_tokens": None, "cost": None, "cost_basis": None}
        rates = (getattr(campaign, "prices", None) or {}).get(model) or {}
        if all(k in rates for k in ("input_per_m", "cache_write_per_m", "cached_input_per_m")):
            e["cost"] = (e["input_tokens"] * rates["input_per_m"] + e["cache_write"] * rates["cache_write_per_m"]
                         + e["cache_read"] * rates["cached_input_per_m"]) / 1e6
            e["cost_basis"] = "priced, input only"
        return e
    snapshot = None
    for event in _events(lines):
        info = event.get("info") if event.get("type") == "token_count" else None
        if event.get("type") == "event_msg" and isinstance(event.get("payload"), dict) \
                and event["payload"].get("type") == "token_count":
            info = event["payload"].get("info")
        if isinstance(info, dict) and isinstance(info.get("total_token_usage"), dict):
            snapshot = info["total_token_usage"]
    if snapshot is None:
        return None
    return {"basis": "last cumulative snapshot of the stream", "input_tokens": _count(snapshot.get("input_tokens")),
            "cache_write": None, "cache_read": _count(snapshot.get("cached_input_tokens")),
            "output_tokens": _count(snapshot.get("output_tokens")), "cost": None, "cost_basis": None}


def _receipted(campaign) -> set:
    path = campaign.path("receipts.jsonl")
    if not path.exists():
        return set()
    return {json.loads(line).get("call_id") for line in path.read_text().splitlines() if line.strip().startswith("{")}


def _served(lines) -> tuple:
    """(backend, model) as the journal shows them; (None, None) when it shows no session."""
    backend = model = None
    for event in _events(lines):
        kind = event.get("type")
        if backend is None and kind == "thread.started":
            backend = "codex"
        elif backend is None and kind in ("system", "assistant", "result"):
            backend = "claude"
        if model is None and kind == "assistant" and isinstance(event.get("message"), dict):
            model = event["message"].get("model")
    return backend, model


def settle(campaign, pairs=None) -> list[dict]:
    """Write the "interrupted" receipt of each dead call that reached a model, and remove its record. The caller
    holds the campaign (health.owner) or is its reconciliation."""
    from . import events, health, provider_evidence, transport
    done, ids = [], None
    for path, call in health.orphans(campaign, pairs):
        attempt = call.get("attempt_id")
        journal = campaign.path(f"transport-evidence/{attempt}.events.jsonl")
        if not isinstance(attempt, str) or not journal.exists() or not journal.stat().st_size:
            continue
        data = journal.read_bytes()
        lines = data.decode(errors="replace").splitlines()
        seen_backend, seen_model = _served(lines)
        backend = call.get("backend") or seen_backend or campaign.backend
        if backend == "codex" and call.get("stage") == "peer":
            continue                                             # recover-orphan binds this one's evidence
        ids = _receipted(campaign) if ids is None else ids
        if attempt in ids:
            continue                                             # already receipted: retirement removes the record
        started = call.get("started_at")
        seconds = round(max(0.0, journal.stat().st_mtime - started), 1) if isinstance(started, (int, float)) else None
        model = call.get("model") or seen_model
        evidence = provider_evidence.inspect(lines)
        row = {"v": 3, "call_id": attempt, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "run_id": call.get("run_id"), "thread": call.get("thread"), "branch": call.get("branch"),
               "stage": call.get("stage"), "actor": call.get("actor"), "backend": backend, "model": model,
               "outcome": "interrupted", "seconds": seconds, "deadline_seconds": call.get("timeout_seconds"),
               "usage": None, "input_tokens": None, "output_tokens": None, "cache_write": None, "cache_read": None,
               "cost": None, "cost_basis": None, "error": ERROR, "failure": None,
               "tool_calls": transport._tool_calls(lines), "usage_completeness": evidence["usage_completeness"],
               "evidence_journal": {"events.jsonl": {"path": str(journal), "sha256": hashlib.sha256(data).hexdigest(),
                                                     "size": len(data)}}}
        guess = estimate(campaign, backend, model, lines)
        if guess:
            row["estimate"] = guess
        with open(campaign.path("receipts.jsonl"), "a") as f:
            f.write(json.dumps(row) + "\n")
        ids.add(attempt)
        events.emit(campaign, "call_abandoned", attempt_id=attempt, unit=call.get("thread"), stage=call.get("stage"),
                    actor=call.get("actor"), call_run_id=call.get("run_id"), pid=call.get("pid"),
                    child_pid=call.get("child_pid"), started_at=started, exception=call.get("exception"), receipt=attempt)
        path.unlink(missing_ok=True)
        done.append(row)
    return done
