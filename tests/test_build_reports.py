"""The build stage in the operator's tools: the state document, reconcile, the playbook, the command and a
grant of further rounds."""
import json, sys
import pytest
from pathfinder import build, campaign_state, cli, edit, playbook, reconcile, research
from stubcampaign import make

PASS = "def check(campaign, unit, product):\n    return {'passed': True, 'summary': 'ran clean'}\n"
RAISES = "def check(campaign, unit, product):\n    raise RuntimeError('HTTP 500')\n"


def _campaign(tmp_path, check=PASS, stub_settings=None, **section):
    c = make(tmp_path, extensions={"path": "deploy", "build_check": "check_mod:check"},
             build={"product": ["rule.py"], **section}, stub=stub_settings or {})
    (tmp_path / "deploy").mkdir(exist_ok=True)
    _check(c, check)
    research.run_thread(c, "Q1P1"); edit.run(c, "Q1P1")
    return c


def _check(c, body):
    (c.root / "deploy" / "check_mod.py").write_text(body)
    sys.modules.pop("check_mod", None)


def _calls(c, stage):
    return [r for r in map(json.loads, c.path("receipts.jsonl").read_text().splitlines()) if r["stage"] == stage]


def test_a_grant_adds_rounds_to_a_stage_that_ran_out(tmp_path):
    c = _campaign(tmp_path, stub_settings={"build_verify": ["ITERATE", "ITERATE", "ACCEPT"]}, rounds=2)
    assert build.status(c, "Q1P1")["status"] == "paused"
    build.grant(c, "Q1P1", 1, "the second round was close")
    s = build.status(c, "Q1P1")
    assert s["status"] == "stopped" and s["grant"] == 1 and build.pending(c, "Q1P1")
    assert s["history"][-1]["reason"] == "the second round was close" and s["history"][-1]["rounds"] == 1
    assert build.run(c, "Q1P1") == "accepted"
    assert build.status(c, "Q1P1")["round"] == 3 and len(_calls(c, "build")) == 3


@pytest.mark.parametrize("ending", [{"build_verify": "PAUSE"}, {}])
def test_a_grant_is_only_for_exhausted_rounds(tmp_path, ending):
    c = _campaign(tmp_path, stub_settings=ending)                 # the verifier's pause, or an acceptance
    with pytest.raises(ValueError):
        build.grant(c, "Q1P1", 1, "try again")
    with pytest.raises(ValueError):
        build.grant(_campaign(tmp_path / "n", stub_settings={"build_verify": "ITERATE"}, rounds=1), "Q1P1", 0, "none")
    with pytest.raises(ValueError):
        build.grant(_campaign(tmp_path / "r", stub_settings={"build_verify": "ITERATE"}, rounds=1), "Q1P1", 1, " ")


def test_the_state_document_reports_the_stage(tmp_path):
    c = _campaign(tmp_path)
    (unit,) = campaign_state.build(c)["units"]
    assert unit["build"] == {"status": "accepted", "step": "done", "round": 1, "reason": "stub build verdict"}
    plain = make(tmp_path / "plain")
    research.run_thread(plain, "Q1P1"); edit.run(plain, "Q1P1")
    assert "build" not in campaign_state.build(plain)["units"][0]


def test_a_blocked_stage_is_a_block_the_operator_sees(tmp_path):
    c = _campaign(tmp_path, RAISES)
    state = campaign_state.build(c)
    assert any(b["cause"] == "check" and b["units"] == ["Q1P1"] for b in state["blocks"])
    assert reconcile.inspect(c, "Q1P1")["action"].startswith("nothing: build blocked: check: RuntimeError: HTTP 500")
    (item,) = [a for a in playbook.next_actions(c) if "build" in a["action"]]
    assert item["owner"] == "operator" and item["command"].endswith("build Q1P1")


def test_reconcile_resumes_a_stopped_stage_and_leaves_a_paused_one_to_the_operator(tmp_path):
    c = _campaign(tmp_path)
    build._set(c, "Q1P1", status="stopped", step="check", reason="stop requested")
    assert reconcile.inspect(c, "Q1P1")["action"] == "run build"
    assert reconcile.apply(c, "Q1P1") == "accepted"
    assert reconcile.inspect(c, "Q1P1")["action"] == "nothing: terminal"
    p = _campaign(tmp_path / "p", stub_settings={"build_verify": "PAUSE"})
    assert reconcile.inspect(p, "Q1P1")["action"] == "nothing: build paused: stub build verdict"


def test_the_build_command_retries_a_blocked_stage_and_grants_rounds(tmp_path, capsys):
    c = _campaign(tmp_path, RAISES)
    _check(c, PASS)
    cli.main(["--root", str(c.root), "build", "Q1P1"])
    assert "Q1P1: accepted" in capsys.readouterr().out
    g = _campaign(tmp_path / "g", stub_settings={"build_verify": ["ITERATE", "ACCEPT"]}, rounds=1)
    with pytest.raises(SystemExit):
        cli.main(["--root", str(g.root), "build", "Q1P1", "--grant", "1"])       # a grant needs its reason
    cli.main(["--root", str(g.root), "build", "Q1P1", "--grant", "1", "--reason", "one more"])
    assert "Q1P1: accepted" in capsys.readouterr().out and build.status(g, "Q1P1")["grant"] == 1


def test_the_build_command_opens_a_run_and_refuses_an_unaccepted_change(tmp_path, capsys):
    """statarb PF-02, 7 December 2026: `pathfinder build UNIT` dispatched model calls outside a run, so a changed
    check extension was neither refused nor recorded, and the stage's receipts named no run."""
    import json, sys
    from stubcampaign import make
    root = tmp_path
    c = make(root, extensions={"path": "deploy", "build_check": "check_mod:check"}, build={"product": ["rule.py"]})
    (root / "deploy").mkdir()
    check = root / "deploy" / "check_mod.py"
    check.write_text("def check(campaign, unit, product):\n    raise RuntimeError('HTTP 500')\n")
    sys.modules.pop("check_mod", None)
    research.run_thread(c, "Q1P1")
    assert cli.main(["--root", str(root), "edit", "Q1P1"]) in (0, None)        # the first run; the check blocks the stage
    assert build.status(c, "Q1P1")["status"] == "blocked"
    lines = lambda name: [json.loads(l) for l in (root / name).read_text().splitlines() if l.strip()]
    assert len(lines("runs.jsonl")) == 1

    check.write_text("def check(campaign, unit, product):\n    return {'passed': True, 'summary': 'ran clean'}\n")
    from pathfinder import extensions
    sys.modules.pop("check_mod", None); extensions._first_seen.clear()        # each command is a new process
    assert cli.main(["--root", str(root), "build", "Q1P1"]) == 1               # the extension changed: refused
    assert "refusing to dispatch" in capsys.readouterr().out
    assert build.status(c, "Q1P1")["status"] == "blocked" and len(lines("runs.jsonl")) == 1

    before = len(lines("receipts.jsonl"))
    assert cli.main(["--root", str(root), "--accept-change", "check repaired", "build", "Q1P1"]) in (0, None)
    assert build.status(c, "Q1P1")["status"] == "accepted"
    runs = lines("runs.jsonl")
    assert len(runs) == 2 and "check repaired" in json.dumps(runs[-1])
    fresh = lines("receipts.jsonl")[before:]
    assert fresh and all(r["run_id"] == runs[-1]["run_id"] for r in fresh)
