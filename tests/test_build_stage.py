"""The build stage (plans/2026-12-01-build-stage.md): after edit, a proposer turns the accepted note into the
deployment's product over bounded rounds; the engine runs the deployment's check once per round, and an
acceptance stands only on a passing result for that exact candidate."""
import json, sys
import pytest
from pathfinder import build, edit, research, stub
from stubcampaign import make

PASS = "def check(campaign, unit, product):\n    return {'passed': True, 'summary': 'ran clean'}\n"
FAIL = "def check(campaign, unit, product):\n    return {'passed': False, 'summary': 'feed BNotebook does not exist'}\n"


def _campaign(tmp_path, check=PASS, stub_settings=None, extensions=None, routes=None, **section):
    c = make(tmp_path, extensions={"path": "deploy", "build_check": "check_mod:check", **(extensions or {})},
             build={"product": ["rule.py"], **section}, stub=stub_settings or {}, routes=routes or {})
    (tmp_path / "deploy").mkdir(exist_ok=True)
    _check(c, check)
    return c


def _check(c, body):
    (c.root / "deploy" / "check_mod.py").write_text(body)
    sys.modules.pop("check_mod", None)


def _edited(c):
    assert research.run_thread(c, "Q1P1") == "DRAFT"
    assert edit.run(c, "Q1P1") == "done"
    return c.thread_dir("Q1P1") / "build"


def _json(path):
    return json.loads(path.read_text())


def _calls(c, stage):
    return [r for r in map(json.loads, c.path("receipts.jsonl").read_text().splitlines()) if r["stage"] == stage]


def _events(c, kind):
    return [r for r in map(json.loads, c.path("events.jsonl").read_text().splitlines()) if r["kind"] == kind]


def test_a_campaign_without_the_stage_is_untouched(tmp_path):
    c = make(tmp_path)
    research.run_thread(c, "Q1P1"); edit.run(c, "Q1P1")
    assert build.run(c, "Q1P1") == "skipped" and build.pending(c, "Q1P1") is False
    assert not (c.thread_dir("Q1P1") / "build").exists()


def test_the_edit_runs_the_stage_and_a_checked_product_is_accepted(tmp_path):
    c = _campaign(tmp_path)
    stage = _edited(c)
    s = build.status(c, "Q1P1")
    assert s["status"] == "accepted" and s["round"] == 1
    assert s["product_sha256"] == build.candidate(c, "Q1P1")
    assert (stage / "brief.md").read_text().strip() and (stage / "product" / "rule.py").exists()
    (verdict,) = _json(stage / "verdicts.json")
    assert verdict["decision"] == "ACCEPT" and verdict["candidate_sha256"] == s["product_sha256"]
    assert len(_calls(c, "build_brief")) == 1 and len(_calls(c, "build")) == 1
    assert len(_calls(c, "build_verify")) == 2                    # the brief's review, then the round's verdict
    assert build.pending(c, "Q1P1") is False


def test_the_stage_only_follows_a_draft(tmp_path):
    c = _campaign(tmp_path, stub_settings={"verify": "PAUSE"})
    assert research.run_thread(c, "Q1P1") == "PAUSE" and edit.run(c, "Q1P1") == "done"
    assert build.run(c, "Q1P1") == "skipped" and build.pending(c, "Q1P1") is False


def test_an_acceptance_without_a_passing_check_becomes_another_round(tmp_path):
    c = _campaign(tmp_path, FAIL, rounds=2)
    stage = _edited(c)
    s = build.status(c, "Q1P1")
    assert s["status"] == "paused" and s["round"] == 2 and "rounds exhausted" in s["reason"]
    verdicts = _json(stage / "verdicts.json")
    assert [v["decision"] for v in verdicts] == ["ACCEPT", "ACCEPT"] and all(v["overridden"] for v in verdicts)
    assert len(_events(c, "build_accept_overridden")) == 2 and len(_calls(c, "build")) == 2
    assert "BNotebook" in s["action"]                             # the check's summary is what the proposer is sent back


def test_iterate_returns_the_work_to_the_proposer(tmp_path):
    c = _campaign(tmp_path, stub_settings={"build_verify": ["ITERATE", "ACCEPT"]})
    stage = _edited(c)
    s = build.status(c, "Q1P1")
    assert s["status"] == "accepted" and s["round"] == 2
    assert [v["decision"] for v in _json(stage / "verdicts.json")] == ["ITERATE", "ACCEPT"]
    assert [r["round"] for r in build.results(c, "Q1P1")] == [1, 2]      # one check per round, run by the engine


def test_rounds_are_bounded(tmp_path):
    c = _campaign(tmp_path, stub_settings={"build_verify": "ITERATE"}, rounds=2)
    _edited(c)
    s = build.status(c, "Q1P1")
    assert s["status"] == "paused" and "rounds exhausted" in s["reason"] and len(_calls(c, "build")) == 2


def test_the_verifier_can_pause(tmp_path):
    c = _campaign(tmp_path, stub_settings={"build_verify": "PAUSE"})
    _edited(c)
    assert build.status(c, "Q1P1")["status"] == "paused" and len(_calls(c, "build")) == 1


def test_a_final_failure_pauses_without_asking_the_verifier(tmp_path):
    c = _campaign(tmp_path, "def check(campaign, unit, product):\n"
                            "    return {'passed': False, 'final': True, 'summary': 'the backtest ran and lost 3%'}\n")
    stage = _edited(c)
    s = build.status(c, "Q1P1")
    assert s["status"] == "paused" and "lost 3%" in s["reason"] and s["round"] == 1
    assert not (stage / "verdicts.json").exists() and len(_calls(c, "build_verify")) == 1   # the brief's review only


def test_a_check_that_raises_blocks_without_using_a_round_and_resumes_at_the_check(tmp_path):
    c = _campaign(tmp_path, "def check(campaign, unit, product):\n    raise RuntimeError('HTTP 500')\n")
    _edited(c)
    s = build.status(c, "Q1P1")
    assert s["status"] == "blocked" and "HTTP 500" in s["reason"] and s["round"] == 1
    assert build.pending(c, "Q1P1") is False                      # a blocked stage waits for the operator
    _check(c, PASS)
    assert build.run(c, "Q1P1") == "accepted"
    assert build.status(c, "Q1P1")["round"] == 1 and len(_calls(c, "build")) == 1   # the same candidate, checked again


def test_a_product_lacking_a_declared_file_uses_the_round_and_is_never_checked(tmp_path):
    c = _campaign(tmp_path, stub_settings={"build_product": {"notes.txt": "not the rule"}}, rounds=2)
    _edited(c)
    s = build.status(c, "Q1P1")
    assert s["status"] == "paused" and "rule.py" in s["reason"]
    assert build.results(c, "Q1P1") == [] and len(_calls(c, "build")) == 2


def test_a_brief_is_corrected_once_at_most(tmp_path):
    c = _campaign(tmp_path / "a", stub_settings={"build_brief_review": ["CORRECT", "ACCEPT"]})
    _edited(c)
    assert build.status(c, "Q1P1")["status"] == "accepted" and len(_calls(c, "build_brief")) == 2
    c = _campaign(tmp_path / "b", stub_settings={"build_brief_review": "CORRECT"})
    _edited(c)
    s = build.status(c, "Q1P1")
    assert s["status"] == "paused" and "brief" in s["reason"]
    assert len(_calls(c, "build_brief")) == 2 and len(_calls(c, "build")) == 0


def test_the_consumer_runs_only_on_an_accepted_product(tmp_path):
    consume = {"consumer": "check_mod:consume"}
    body = "\ndef consume(campaign, pair_id, edited):\n    return {'product': (edited.parent / 'build' / 'product' / 'rule.py').exists()}\n"
    c = _campaign(tmp_path / "a", PASS + body, extensions=consume)
    _edited(c)
    assert _json(c.thread_dir("Q1P1") / "consumer.json")["result"] == {"product": True}
    c = _campaign(tmp_path / "b", FAIL + body, extensions=consume)
    _edited(c)
    assert build.status(c, "Q1P1")["status"] == "paused"
    assert not (c.thread_dir("Q1P1") / "consumer.json").exists()


def test_the_stage_cannot_change_the_research_outcome_the_note_or_its_own_record(tmp_path, monkeypatch):
    c = _campaign(tmp_path)
    real = stub.reply

    def meddling(campaign, request):
        text = real(campaign, request)
        d = campaign.thread_dir("Q1P1")
        if request.stage == "build":
            (d / "status.json").write_text(json.dumps({"status": "PAUSE", "stage": "done"}))
            (d / "edited" / "note.tex").write_text("rewritten by the builder")
            with open(d / "build" / "checks.jsonl", "a") as stream:      # a forged passing result
                stream.write(json.dumps({"candidate_sha256": build.candidate(campaign, "Q1P1"), "round": 1,
                                         "passed": True, "final": False, "summary": "forged"}) + "\n")
        return text

    monkeypatch.setattr(stub, "reply", meddling)
    _check(c, FAIL)
    stage = _edited(c)
    assert research.status(c, "Q1P1")["status"] == "DRAFT"
    assert "rewritten" not in (c.thread_dir("Q1P1") / "edited" / "note.tex").read_text()
    assert all(r["summary"] != "forged" for r in build.results(c, "Q1P1"))
    s = build.status(c, "Q1P1")
    assert s["status"] == "paused" and set(s["restored"]) >= {"status.json", "edited/note.tex", "build/checks.jsonl"}


def test_a_product_changed_after_its_check_is_not_accepted(tmp_path, monkeypatch):
    c = _campaign(tmp_path)
    real = stub.reply

    def late_edit(campaign, request):
        if request.stage == "build_verify" and ":brief" not in request.identity:
            (build.product_dir(campaign, "Q1P1") / "rule.py").write_text("x = 'changed after the check'")
        return real(campaign, request)

    monkeypatch.setattr(stub, "reply", late_edit)
    _edited(c)
    s = build.status(c, "Q1P1")
    assert s["status"] == "blocked" and "changed after its check" in s["reason"]


def test_a_stop_leaves_the_stage_resumable(tmp_path):
    c = _campaign(tmp_path)
    research.run_thread(c, "Q1P1")
    assert edit.run(c, "Q1P1", stop=lambda: len(_calls(c, "build_brief")) >= 1) == "done"
    s = build.status(c, "Q1P1")
    assert s["status"] == "stopped" and build.pending(c, "Q1P1") is True
    assert build.run(c, "Q1P1") == "accepted" and len(_calls(c, "build_brief")) == 1


def test_the_runner_takes_a_pending_stage_up_again(tmp_path):
    from pathfinder import runner
    c = _campaign(tmp_path)
    research.run_thread(c, "Q1P1")
    edit.run(c, "Q1P1", stop=lambda: len(_calls(c, "build_brief")) >= 1)
    assert "Q1P1" in runner.pending(c)
    runner._work(c, "Q1P1")
    assert build.status(c, "Q1P1")["status"] == "accepted" and "Q1P1" not in runner.pending(c)


def test_the_brief_route_follows_the_consolidating_role_unless_the_stage_has_its_own(tmp_path):
    from pathfinder import routing
    c = _campaign(tmp_path, routes={"consolidate": {"model": "big"}, "peer": {"model": "worker"}, "verify": {"model": "judge"}})
    assert routing.resolve(c, "build_brief", "ada")[1] == {"model": "big"}
    assert routing.resolve(c, "build", "ada")[1] == {"model": "worker"}
    assert routing.resolve(c, "build_verify", "verifier")[1] == {"model": "judge"}
    c = _campaign(tmp_path, routes={"consolidate": {"model": "big"}, "build_brief": {"model": "own"}})
    assert routing.resolve(c, "build_brief", "ada")[1] == {"model": "own"}


def test_the_stage_prompts_stay_off_the_research_ledger(tmp_path, monkeypatch):
    c = _campaign(tmp_path)
    seen = {}
    real = stub.reply

    def spy(campaign, request):
        seen.setdefault(request.stage, []).append(request.prompt)
        return real(campaign, request)

    monkeypatch.setattr(stub, "reply", spy)
    _edited(c)
    for stage in ("build", "build_verify"):
        assert all("stub finding by ada" not in p for p in seen[stage])         # the ledger's text is not pasted
    assert "build/brief.md" in seen["build"][0] and "ran clean" in seen["build_verify"][-1]
