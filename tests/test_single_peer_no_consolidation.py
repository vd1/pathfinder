"""One peer, no consolidation (statarb OBS-07, 10 December 2026). With a single peer the consolidator has
nothing to merge: it restated the peer's conclusion at 0.5 to 1.7 million input tokens per investigation.
"consolidate": false on the classic scheme sends the ledger straight to the verifier, whose REVISE and ITERATE
both return to the peer, and the editor writes the note from the ledger."""
import json
import pytest
from pathfinder import cli, edit, paper, reopen, research, stub
from pathfinder.ledger import Ledger
from stubcampaign import make

PAIR = "Q1P1"


def _campaign(tmp_path, **overrides):
    return make(tmp_path, **{"consolidate": False, "rounds": 3, "repairs": 1, **overrides})


def _receipts(c):
    return [json.loads(line) for line in c.path("receipts.jsonl").read_text().splitlines()]


def _stages(c):
    return [r["stage"] for r in _receipts(c)]


def _verdicts(monkeypatch, *decisions):
    """The verifier answers with these decisions in turn (the last one from then on); returns its prompts."""
    real, left, prompts = stub.reply, list(decisions), []

    def reply(campaign, request):
        if request.stage != "verify":
            return real(campaign, request)
        prompts.append(request.prompt)
        decision = left.pop(0) if len(left) > 1 else left[0]
        return json.dumps({"decision": decision, "reason": f"because {decision}", "action": "do this"})

    monkeypatch.setattr(stub, "reply", reply)
    return prompts


def test_the_thread_ends_draft_with_no_consolidation_call_and_no_account(tmp_path, monkeypatch):
    c = _campaign(tmp_path)
    prompts = _verdicts(monkeypatch, "DRAFT")
    assert research.run_thread(c, PAIR) == "DRAFT"
    assert _stages(c) == ["peer", "verify"]
    d = c.thread_dir(PAIR)
    assert not (d / f"{PAIR}.tex").exists() and not (d / "consolidation").exists()
    s = research.status(c, PAIR)
    assert (s["status"], s["stage"], s["round"], s["reason"]) == ("DRAFT", "done", 1, "because DRAFT")
    (verdict,) = json.loads((d / f"{PAIR}.verdict.json").read_text())
    assert verdict["decision"] == "DRAFT" and len(verdict["ledger_sha256"]) == 64 and "note_sha256" not in verdict
    assert "ledger" in prompts[0] and f"{PAIR}.tex" not in prompts[0]


def test_a_pause_ends_the_thread_the_same_way(tmp_path, monkeypatch):
    c = _campaign(tmp_path)
    _verdicts(monkeypatch, "PAUSE")
    assert research.run_thread(c, PAIR) == "PAUSE" and _stages(c) == ["peer", "verify"]


def test_iterate_gives_the_peer_another_round(tmp_path, monkeypatch):
    c = _campaign(tmp_path)
    _verdicts(monkeypatch, "ITERATE", "DRAFT")
    assert research.run_thread(c, PAIR) == "DRAFT"
    assert _stages(c) == ["peer", "verify", "peer", "verify"]
    assert research.status(c, PAIR)["round"] == 2
    reviews = [r for r in Ledger(c.thread_dir(PAIR) / "ledger.jsonl").read() if r["actor"] == "verifier"]
    assert [r["text"].split(":")[0] for r in reviews] == ["ITERATE"]


def test_revise_returns_to_the_peer_within_the_round(tmp_path, monkeypatch):
    c = _campaign(tmp_path)
    _verdicts(monkeypatch, "REVISE", "DRAFT")
    assert research.run_thread(c, PAIR) == "DRAFT"
    assert _stages(c) == ["peer", "verify", "peer", "verify"]
    s = research.status(c, PAIR)
    assert (s["round"], s["repairs"]) == (1, 1)
    reviews = [r for r in Ledger(c.thread_dir(PAIR) / "ledger.jsonl").read() if r["actor"] == "verifier"]
    assert reviews[0]["text"].startswith("REVISE: because REVISE Corrections: do this")


def test_the_terminal_statuses_are_the_classic_ones(tmp_path, monkeypatch):
    c = _campaign(tmp_path / "iterate", rounds=2)
    _verdicts(monkeypatch, "ITERATE")
    assert research.run_thread(c, PAIR) == "PAUSE-ON-ITERATE" and _stages(c).count("peer") == 2
    c = _campaign(tmp_path / "revise")
    _verdicts(monkeypatch, "REVISE")
    assert research.run_thread(c, PAIR) == "PAUSE-ON-REVISE" and _stages(c).count("peer") == 2


def test_a_stopped_thread_resumes_at_the_verifier(tmp_path, monkeypatch):
    c = _campaign(tmp_path)
    _verdicts(monkeypatch, "DRAFT")
    halt = {"now": False}

    def stop():
        return halt["now"]

    real = stub.reply
    monkeypatch.setattr(stub, "reply", lambda campaign, request: (
        halt.update(now=request.stage == "peer"), real(campaign, request))[1])
    assert research.run_thread(c, PAIR, stop) == "stopped"
    assert research.status(c, PAIR)["stage"] == "verify"
    halt["now"] = False
    monkeypatch.setattr(stub, "reply", real)
    assert research.run_thread(c, PAIR) == "DRAFT" and _stages(c) == ["peer", "verify"]


def test_the_editor_writes_the_note_from_the_ledger(tmp_path, monkeypatch):
    c = _campaign(tmp_path)
    _verdicts(monkeypatch, "DRAFT")
    research.run_thread(c, PAIR)
    seen = []
    real = stub.reply
    monkeypatch.setattr(stub, "reply", lambda campaign, request: (seen.append(request), real(campaign, request))[1])
    assert edit.run(c, PAIR) == "done"
    (request,) = [r for r in seen if r.stage == "edit"]
    assert f"{PAIR}.tex" not in request.prompt and "ledger.jsonl" in request.prompt
    assert f"{PAIR}.verdict.json" in request.prompt
    assert (c.thread_dir(PAIR) / "edited" / "note.tex").exists()


def test_the_campaign_s_own_prompts_for_the_two_roles_are_used(tmp_path, monkeypatch):
    c = _campaign(tmp_path)
    c.path("prompts").mkdir()
    c.path("prompts/verify-ledger.append.md").write_text("DEPLOYMENT RULE FOR THE VERIFIER\n")
    c.path("prompts/verify.append.md").write_text("RULE WRITTEN FOR THE ACCOUNT\n")
    prompts = _verdicts(monkeypatch, "DRAFT")
    research.run_thread(c, PAIR)
    assert "DEPLOYMENT RULE FOR THE VERIFIER" in prompts[0] and "RULE WRITTEN FOR THE ACCOUNT" not in prompts[0]


@pytest.mark.parametrize("settings, message", [
    ({"consolidate": "no"}, "consolidate must be true or false"),
    ({"peers": ["ada", "emmy"]}, "needs exactly one peer"),
    ({"research_scheme": "composable"}, "classic scheme"),
    ({"novelty_stage": True}, "novelty stage"),
    ({"edit_scheme": "pce"}, "edit_scheme"),
])
def test_settings_it_cannot_serve_fail_when_the_campaign_loads(tmp_path, settings, message):
    with pytest.raises(ValueError, match=message):
        _campaign(tmp_path, **settings)


def test_stages_that_read_the_account_are_refused(tmp_path, monkeypatch):
    c = _campaign(tmp_path)
    _verdicts(monkeypatch, "DRAFT")
    research.run_thread(c, PAIR)
    with pytest.raises(ValueError, match="no research account"):
        paper.run(c, PAIR)
    with pytest.raises(ValueError, match="no research account"):
        reopen.reopen(c, PAIR, "round", "more work")


def test_with_consolidation_the_classic_thread_is_unchanged(tmp_path):
    c = make(tmp_path, consolidate=True)
    assert research.run_thread(c, PAIR) == "DRAFT" and _stages(c) == ["peer", "consolidate", "verify"]
    (verdict,) = json.loads((c.thread_dir(PAIR) / f"{PAIR}.verdict.json").read_text())
    assert "note_sha256" in verdict and "ledger_sha256" not in verdict


@pytest.mark.parametrize("present, missing", [
    ("verify.append.md", "verify-ledger"), ("verify.md", "verify-ledger"),
    ("editor.append.md", "editor-ledger"), ("editor.md", "editor-ledger"),
])
def test_an_overlay_the_setting_would_skip_is_refused_when_the_campaign_loads(tmp_path, present, missing):
    """statarb, 10 December 2026: its verify and editor overlays would have been skipped without a word."""
    (tmp_path / "prompts").mkdir(parents=True)
    (tmp_path / "prompts" / present).write_text("DEPLOYMENT RULE\n")
    with pytest.raises(ValueError, match=f"prompts/{present}.*prompts/{missing}"):
        _campaign(tmp_path)
    (tmp_path / "prompts" / f"{missing}.append.md").write_text("DEPLOYMENT RULE\n")
    _campaign(tmp_path)                                           # either form under the new name settles it
    make(tmp_path / "classic", consolidate=True)


def test_a_full_prompt_under_the_new_name_also_settles_it(tmp_path):
    (tmp_path / "prompts").mkdir(parents=True)
    (tmp_path / "prompts" / "editor.append.md").write_text("DEPLOYMENT RULE\n")
    (tmp_path / "prompts" / "editor-ledger.md").write_text("The deployment's own editor prompt.\n")
    _campaign(tmp_path)
