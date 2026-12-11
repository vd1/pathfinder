"""Calls that ended without a total (statarb's break test, 11 December 2026). Four calls killed with the engine
left no receipt, and a build call that timed out left one with no counters: about 10 USD of 60 in no account.
A receipt without a complete total now carries an estimate apart from the accounting counters, read from what
the stream reported; and a call record whose engine and child are dead becomes an "interrupted" receipt, written
from the record and the journal by the next command that takes the campaign."""
import hashlib
import json
import subprocess
import sys
import time
import pytest
from pathfinder import budget, events, health, interrupted, transport
from pathfinder.config import Campaign
from stubcampaign import make


def _message(mid, inp, write, read, out=5, model="m"):
    return {"type": "assistant", "message": {"id": mid, "model": model, "content": [], "usage": {
        "input_tokens": inp, "output_tokens": out, "cache_creation_input_tokens": write, "cache_read_input_tokens": read}}}


STREAM = [{"type": "system", "subtype": "init", "session_id": "s1"},
          _message("m1", 3, 1000, 0), _message("m1", 3, 1000, 0),          # one message, two content events
          {"type": "user", "message": {"content": []}},
          _message("m2", 4, 200, 1000)]
LINES = [json.dumps(e) + "\n" for e in STREAM]


def _claude(tmp_path, prices=None):
    return Campaign(root=tmp_path, backend="claude", model="m", scan_model="m", peer_search=True, seats=1, cut=1,
                    rounds=1, allowances={}, budget_usd=9, prices=prices or {}, scan_fulltext=None,
                    raw={"unserved_retries": 0, "transient_backoff_seconds": []})


def _dead_pid():
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait(timeout=5)
    return child.pid


def _orphan(c, attempt, lines=LINES, stage="verify", actor="verifier", **more):
    """A call record left by a dead engine, with the journal its stream had reached."""
    dead, now = _dead_pid(), time.time()
    health.write(c.path(f"active-calls/{attempt}.json"), {
        "attempt_id": attempt, "run_id": "dead-run", "pid": dead, "child_pid": dead, "thread": "Q1P1", "stage": stage,
        "actor": actor, "started_at": now - 600, "deadline_at": now + 300, "timeout_seconds": 900, "cwd": None, **more})
    if lines is not None:
        journal = c.path(f"transport-evidence/{attempt}.events.jsonl")
        journal.parent.mkdir(parents=True, exist_ok=True)
        journal.write_text("".join(lines))
    return c.path(f"active-calls/{attempt}.json")


def _rows(c):
    p = c.path("receipts.jsonl")
    return [json.loads(line) for line in p.read_text().splitlines()] if p.exists() else []


def test_the_estimate_sums_each_message_once_and_leaves_output_unknown(tmp_path):
    e = interrupted.estimate(_claude(tmp_path), "claude", "m", LINES)
    assert (e["messages"], e["input_tokens"], e["cache_write"], e["cache_read"]) == (2, 7, 1200, 1000)
    assert e["output_tokens"] is None and e["cost"] is None and "output" in e["basis"]


def test_the_estimate_is_priced_only_with_a_rate_for_each_kind_of_input(tmp_path):
    rates = {"input_per_m": 10.0, "output_per_m": 40.0, "cached_input_per_m": 1.0, "cache_write_per_m": 20.0}
    e = interrupted.estimate(_claude(tmp_path, {"m": rates}), "claude", "m", LINES)
    assert e["cost"] == pytest.approx((7 * 10 + 1200 * 20 + 1000 * 1) / 1e6) and e["cost_basis"] == "priced, input only"
    flat = interrupted.estimate(_claude(tmp_path, {"m": {"input_per_m": 10.0, "output_per_m": 40.0}}), "claude", "m", LINES)
    assert flat["cost"] is None


def test_a_stream_that_reported_no_usage_has_no_estimate(tmp_path):
    assert interrupted.estimate(_claude(tmp_path), "claude", "m", LINES[:1]) is None
    assert interrupted.estimate(_claude(tmp_path), "claude", "m", []) is None


def test_a_codex_stream_gives_its_last_cumulative_snapshot(tmp_path):
    lines = [json.dumps(e) for e in (
        {"type": "thread.started", "thread_id": "t"},
        {"type": "token_count", "info": {"total_token_usage": {"input_tokens": 50, "cached_input_tokens": 40, "output_tokens": 5}}},
        {"type": "token_count", "info": {"total_token_usage": {"input_tokens": 90, "cached_input_tokens": 70, "output_tokens": 9}}})]
    e = interrupted.estimate(_claude(tmp_path), "codex", "m", lines)
    assert (e["input_tokens"], e["cache_read"], e["output_tokens"]) == (90, 70, 9) and "snapshot" in e["basis"]


def test_a_call_that_times_out_keeps_its_counters_empty_and_gains_the_estimate(tmp_path, monkeypatch):
    monkeypatch.setattr(transport, "SESSION_GRACE", 2)
    code = ("import sys, time; sys.stdin.read(); sys.stdout.write(" + repr("".join(LINES)) + "); sys.stdout.flush(); time.sleep(30)")
    monkeypatch.setattr(transport, "_command", lambda *a: [sys.executable, "-c", code])
    c = _claude(tmp_path)
    r = transport.call("p", campaign=c, model="m", tools=False, search=False, cwd=tmp_path, timeout=2, thread="T",
                       stage="build", actor="builder")
    assert r["outcome"] == "timeout"
    (row,) = _rows(c)
    assert row["input_tokens"] is None and row["cost"] is None and row["usage_completeness"] == "partial"
    assert (row["estimate"]["cache_write"], row["estimate"]["cache_read"], row["estimate"]["output_tokens"]) == (1200, 1000, None)


def test_a_completed_call_has_no_estimate(tmp_path):
    c = make(tmp_path)
    from pathfinder import research
    research.run_thread(c, "Q1P1")
    assert all("estimate" not in row for row in _rows(c))


def test_a_dead_engine_s_call_becomes_an_interrupted_receipt_when_the_campaign_is_next_taken(tmp_path):
    c = make(tmp_path)
    record = _orphan(c, "a" * 32, backend="claude", model="m")
    with health.owner(c):
        pass
    assert not record.exists()
    (row,) = _rows(c)
    assert (row["call_id"], row["outcome"], row["thread"], row["stage"], row["actor"]) == ("a" * 32, "interrupted", "Q1P1", "verify", "verifier")
    assert (row["backend"], row["model"], row["run_id"]) == ("claude", "m", "dead-run")
    assert row["input_tokens"] is None and row["output_tokens"] is None and row["cost"] is None
    assert row["usage_completeness"] == "partial" and row["estimate"]["cache_write"] == 1200
    assert 590 <= row["seconds"] <= 620 and row["deadline_seconds"] == 900     # up to the journal's last write
    journal = c.path(f"transport-evidence/{'a' * 32}.events.jsonl")
    assert row["evidence_journal"]["events.jsonl"]["sha256"] == hashlib.sha256(journal.read_bytes()).hexdigest()
    (event,) = [e for e in events.read(c)[0] if e["kind"] == "call_abandoned"]
    assert event["attempt_id"] == "a" * 32 and event["receipt"] == "a" * 32
    with health.owner(c):                                         # settled once
        pass
    assert len(_rows(c)) == 1


def test_an_older_record_without_backend_is_read_from_its_journal(tmp_path):
    c = make(tmp_path)
    _orphan(c, "b" * 32)
    (row,) = interrupted.settle(c)
    assert row["backend"] == "claude" and row["model"] == "m" and row["estimate"]["messages"] == 2


def test_a_journal_without_usage_gives_a_receipt_that_counts_the_seconds(tmp_path):
    c = make(tmp_path)
    _orphan(c, "c" * 32, lines=LINES[:1], backend="claude", model="m")
    (row,) = interrupted.settle(c)
    assert row["outcome"] == "interrupted" and "estimate" not in row and row["usage_completeness"] == "unknown"
    assert row["seconds"] > 0


def test_reconcile_s_retirement_settles_it_too(tmp_path):
    c = make(tmp_path)
    record = _orphan(c, "d" * 32, backend="claude", model="m")
    assert [r["attempt_id"] for r in health.retire_orphans(c)] == ["d" * 32]
    assert not record.exists() and [r["outcome"] for r in _rows(c)] == ["interrupted"]


def test_what_it_leaves_alone(tmp_path):
    c = make(tmp_path)
    live = _orphan(c, "e" * 32, backend="claude", model="m")
    health.write(live, {**json.loads(live.read_text()), "child_pid": __import__("os").getpid()})   # its child still runs
    unlaunched = _orphan(c, "f" * 32, lines=None, backend="claude", model="m")                        # never reached a model
    codex_peer = _orphan(c, "1" * 32, lines=[json.dumps({"type": "thread.started", "thread_id": "t"}) + "\n"],
                         stage="peer", actor="ada")                # the host recovery's case (recover-orphan)
    assert interrupted.settle(c) == [] and _rows(c) == []
    assert live.exists() and unlaunched.exists() and codex_peer.exists()


def test_the_estimates_are_shown_apart_and_enter_no_budget_total(tmp_path):
    c = make(tmp_path, budget={"input_tokens": 1000})
    before = budget.usage(c)
    _orphan(c, "a" * 32, backend="claude", model="m")
    interrupted.settle(c)
    used = budget.usage(c)
    assert used["input_tokens"] == before["input_tokens"] == 0
    assert used["estimated"] == {"calls": 1, "input_tokens": 2207, "cache_read": 1000, "cost": None}
    assert used["interrupted"]["calls"] == 1
    assert budget.refusal(c, 0) is None                           # 2,207 estimated tokens against a cap of 1,000
