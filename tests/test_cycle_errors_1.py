"""Errors met in a deployment's first cycle on engine-v1.21.0 (2 December 2026)."""
import json, subprocess, sys
import pytest
from pathfinder import cli, freeze, scan, stub
from scancampaign import jsonl, numbered, scan_calls


def test_a_scan_started_under_a_stop_marker_says_so_and_starts_no_run(tmp_path, capsys):
    c = numbered(tmp_path)
    c.path("stop.json").write_text(json.dumps({"reason": "operator", "at": "2026-12-02T09:20:00Z"}))
    assert cli.main(["--root", str(c.root), "scan"]) == 1
    out = capsys.readouterr().out
    assert "stop marker" in out and "stop --clear" in out and "operator" in out
    assert scan_calls(c) == [] and not [e for e in jsonl(c.path("events.jsonl")) if e["kind"] == "run_started"]


def test_an_unreadable_commit_names_the_repository_that_was_searched(tmp_path):
    repo = tmp_path / "other"; repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    dest = tmp_path / "engine"; dest.mkdir()
    (dest / freeze.MANIFEST).write_text(json.dumps({"commit": "dd4ba87c793afd0f2064ae1054c12443be6f1dcd", "files": {}}))
    result = freeze.verify(dest, repo)
    assert result["status"] == "unverifiable"
    assert str(repo) in result["reason"] and "--repo" in result["reason"] and "dd4ba87" in result["reason"]


def test_the_engine_starts_as_a_module(tmp_path):
    done = subprocess.run([sys.executable, "-m", "pathfinder", "--help"], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0 and "verify-frozen" in done.stdout


def test_the_deadline_of_a_scan_call_by_pair_is_a_setting(tmp_path, monkeypatch):
    seen = []
    real = stub.reply
    monkeypatch.setattr(stub, "reply", lambda campaign, request: (seen.append(request.timeout), real(campaign, request))[1])
    scan.run(numbered(tmp_path / "default", q=(1,), p=(1,)))
    scan.run(numbered(tmp_path / "short", q=(1,), p=(1,), scan={"seconds": 180}))
    assert seen == [600, 180]
    with pytest.raises(ValueError, match="scan.seconds"):
        numbered(tmp_path / "bad", scan={"seconds": 0})


def test_failed_pairs_are_scored_again_only_on_request(tmp_path, monkeypatch, capsys):
    c = numbered(tmp_path, q=(1,), p=(1, 2))
    real = stub.reply
    monkeypatch.setattr(stub, "reply", lambda campaign, request: "no json here" if request.thread == "Q001-P002" else real(campaign, request))
    scan.run(c)
    assert [(r["pair_id"], r["feasibility"]) for r in scan.current(c)] == [("Q001-P001", 50), ("Q001-P002", None)]
    monkeypatch.setattr(stub, "reply", real)
    calls = len(scan_calls(c))
    scan.run(c)                                                    # as before: a pair with a row is not asked again
    assert len(scan_calls(c)) == calls
    cli.main(["--root", str(c.root), "scan", "--retry-failed"])
    assert [(r["pair_id"], r["feasibility"]) for r in scan.current(c)] == [("Q001-P001", 50), ("Q001-P002", 50)]
    assert len(scan_calls(c)) == calls + 1
