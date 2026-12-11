"""A correction from outside to a finished build (statarb, 11 December 2026). statarb's own reviewer reads the
built rule after the stage accepted it; when it refused for a fault the builder could fix, the paper ended,
since a grant adds rounds only to a stage paused on exhausted rounds. `build UNIT --reopen --rounds N --reason
TEXT` withdraws an acceptance, or a verifier's pause, and gives the builder the outside correction; the brief is
kept, and the check and the verifier run as in any round. A grant stays what it was: more rounds, no verdict
set aside."""
import json, sys
import pytest
from pathfinder import build, cli, edit, events, research, stub
from stubcampaign import make

PASS = "def check(campaign, unit, product):\n    return {'passed': True, 'summary': 'ran clean'}\n"
FINAL = "def check(campaign, unit, product):\n    return {'passed': False, 'final': True, 'summary': 'lost 3%'}\n"
FAULT = "the fill delay differs from the note's: use one bar"


def _campaign(tmp_path, check=PASS, stub_settings=None, **section):
    c = make(tmp_path, extensions={"path": "deploy", "build_check": "check_mod:check"},
             build={"product": ["rule.py"], **section}, stub=stub_settings or {})
    (tmp_path / "deploy").mkdir(exist_ok=True)
    (c.root / "deploy" / "check_mod.py").write_text(check)
    sys.modules.pop("check_mod", None)
    research.run_thread(c, "Q1P1"); edit.run(c, "Q1P1")
    return c


def _calls(c, stage):
    return [r for r in map(json.loads, c.path("receipts.jsonl").read_text().splitlines()) if r["stage"] == stage]


def _seen(monkeypatch):
    seen, real = {}, stub.reply
    monkeypatch.setattr(stub, "reply", lambda campaign, request: (
        seen.setdefault(request.stage, []).append(request.prompt), real(campaign, request))[1])
    return seen


def test_an_accepted_build_is_reopened_with_the_outside_correction(tmp_path, monkeypatch):
    c = _campaign(tmp_path)
    accepted = build.status(c, "Q1P1")
    assert accepted["status"] == "accepted" and accepted["round"] == 1
    brief = (c.thread_dir("Q1P1") / "build" / "brief.md").read_bytes()
    build.reopen(c, "Q1P1", 1, FAULT)
    s = build.status(c, "Q1P1")
    assert (s["status"], s["step"], s["round"]) == ("stopped", "propose", 2) and build.pending(c, "Q1P1")
    assert s["product_sha256"] is None                            # the acceptance is withdrawn
    entry = s["history"][-1]
    assert (entry["kind"], entry["rounds"], entry["reason"], entry["after_round"]) == ("reopen", 1, FAULT, 1)
    assert entry["from_status"] == "accepted" and entry["product_sha256"] == accepted["product_sha256"]
    (event,) = [e for e in events.read(c)[0] if e["kind"] == "build_reopened"]
    assert event["unit"] == "Q1P1" and event["product_sha256"] == accepted["product_sha256"]
    assert len(_calls(c, "build")) == 1                           # the reopening itself calls no model
    seen = _seen(monkeypatch)
    assert build.run(c, "Q1P1") == "accepted"
    assert FAULT in seen["build"][0] and "outside this stage" in seen["build"][0]
    assert FAULT in seen["build_verify"][0]                       # the verifier judges whether it was made
    assert "build_brief" not in seen and (c.thread_dir("Q1P1") / "build" / "brief.md").read_bytes() == brief
    verdicts = json.loads((c.thread_dir("Q1P1") / "build" / "verdicts.json").read_text())
    assert [v["round"] for v in verdicts] == [1, 2]               # the earlier verdict is kept


def test_the_rounds_given_are_those_of_the_correction(tmp_path):
    c = _campaign(tmp_path, stub_settings={"build_verify": ["ACCEPT", "ITERATE", "ITERATE", "ITERATE"]}, rounds=3)
    assert build.status(c, "Q1P1")["round"] == 1                  # accepted early: two configured rounds unused
    build.reopen(c, "Q1P1", 2, FAULT)
    assert build.run(c, "Q1P1") == "paused"
    s = build.status(c, "Q1P1")
    assert s["round"] == 3 and s["reason"].startswith("rounds exhausted")     # rounds 2 and 3, not the unused ones too
    build.grant(c, "Q1P1", 1, "one more")                         # and a grant then works as on any exhausted stage
    assert build.status(c, "Q1P1")["round"] == 4


def test_a_verifier_s_pause_can_be_reopened(tmp_path):
    c = _campaign(tmp_path, stub_settings={"build_verify": ["PAUSE", "ACCEPT"]})
    assert build.status(c, "Q1P1")["status"] == "paused"
    build.reopen(c, "Q1P1", 1, "the feed exists under another name: BNotebook2")
    assert build.status(c, "Q1P1")["history"][-1]["from_status"] == "paused"
    assert build.run(c, "Q1P1") == "accepted"


def test_what_a_reopening_is_refused_on(tmp_path):
    exhausted = _campaign(tmp_path / "x", stub_settings={"build_verify": "ITERATE"}, rounds=1)
    with pytest.raises(ValueError, match="--grant"):
        build.reopen(exhausted, "Q1P1", 1, FAULT)
    final = _campaign(tmp_path / "f", check=FINAL)
    with pytest.raises(ValueError, match="final check result"):
        build.reopen(final, "Q1P1", 1, FAULT)
    stopped = _campaign(tmp_path / "s")
    build._set(stopped, "Q1P1", status="stopped", step="check", reason="stop requested")
    with pytest.raises(ValueError, match="stopped"):
        build.reopen(stopped, "Q1P1", 1, FAULT)
    ok = _campaign(tmp_path / "o")
    with pytest.raises(ValueError, match="at least one round"):
        build.reopen(ok, "Q1P1", 0, FAULT)
    with pytest.raises(ValueError, match="needs its reason"):
        build.reopen(ok, "Q1P1", 1, "  ")
    assert build.status(ok, "Q1P1")["status"] == "accepted"


def test_the_command_changes_the_state_and_runs_nothing(tmp_path, capsys):
    c = _campaign(tmp_path)
    cli.main(["--root", str(c.root), "build", "Q1P1", "--reopen", "--rounds", "1", "--reason", FAULT])
    assert "reopened" in capsys.readouterr().out
    assert build.status(c, "Q1P1")["status"] == "stopped" and len(_calls(c, "build")) == 1
    cli.main(["--root", str(c.root), "build", "Q1P1"])
    assert "Q1P1: accepted" in capsys.readouterr().out and len(_calls(c, "build")) == 2


def test_the_reason_may_come_from_a_file(tmp_path):
    c = _campaign(tmp_path / "c")
    refusal = tmp_path / "refusal.md"
    refusal.write_text(f"Refused.\n\n- {FAULT}\n")
    cli.main(["--root", str(c.root), "build", "Q1P1", "--reopen", "--rounds", "1", "--reason-file", str(refusal)])
    assert build.status(c, "Q1P1")["history"][-1]["reason"] == f"Refused.\n\n- {FAULT}"


@pytest.mark.parametrize("arguments, message", [
    (["--reopen", "--reason", FAULT], "--rounds"),
    (["--reopen", "--rounds", "1"], "--reason"),
    (["--reopen", "--rounds", "1", "--reason", FAULT, "--reason-file", "x.md"], "one of"),
    (["--reopen", "--rounds", "1", "--reason-file", "absent.md"], "cannot be read"),
    (["--reopen", "--rounds", "1", "--reason", FAULT, "--grant", "1"], "--grant"),
    (["--rounds", "1"], "--reopen"),
])
def test_the_command_refuses_what_it_cannot_read(tmp_path, arguments, message):
    c = _campaign(tmp_path)
    with pytest.raises(SystemExit, match=message):
        cli.main(["--root", str(c.root), "build", "Q1P1", *arguments])
    assert build.status(c, "Q1P1")["status"] == "accepted"
