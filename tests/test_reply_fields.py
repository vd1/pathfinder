"""A deployment's own fields in a verifier's reply (statarb OBS-08, 11 December 2026). A consumer wanted each
gate that judges a candidate to state an estimate of it in the reply it already gives; the verify and
build_verify contracts were fixed. "reply_fields": {contract: {name: JSON Schema}} adds the declared fields in
one "extra" object, as the scan contract does: asked for, checked, stored with the verdict, and never read by a
transition. An "extra" that is still wrong after the repair turn is dropped, and the verdict stands."""
import json
import sys
import pytest
from pathfinder import build, contracts, edit, research, stub
from stubcampaign import make

PAIR = "Q1P1"
ESTIMATE = {"estimate": {"type": "object", "properties": {
    "gain": {"type": "number", "minimum": 0, "maximum": 100}, "why": {"type": "string"}}}}
GOOD = {"estimate": {"gain": 40, "why": "a modest edge"}}
BAD = {"estimate": {"gain": 500}}


def _verifier(monkeypatch, *replies, stage="verify"):
    """The verifier of `stage` answers with these objects in turn (the last one from then on); returns its requests."""
    real, left, seen = stub.reply, list(replies), []

    def reply(campaign, request):
        if request.stage != stage or ":brief" in request.identity:
            return real(campaign, request)
        seen.append(request)
        return json.dumps(left.pop(0) if len(left) > 1 else left[0])

    monkeypatch.setattr(stub, "reply", reply)
    return seen


def _verdict(c):
    (verdict,) = json.loads((c.thread_dir(PAIR) / f"{PAIR}.verdict.json").read_text())
    return verdict


def test_the_declared_fields_are_asked_for_and_stored_with_the_verdict(tmp_path, monkeypatch):
    c = make(tmp_path, reply_fields={"verify": ESTIMATE})
    seen = _verifier(monkeypatch, {"decision": "DRAFT", "reason": "sound", "extra": GOOD})
    assert research.run_thread(c, PAIR) == "DRAFT"
    (request,) = seen                                             # accepted as it came: no repair turn
    assert request.schema["properties"]["extra"]["properties"] == ESTIMATE and "extra" in request.schema["required"]
    assert '"extra"' in request.prompt and '"estimate"' in request.prompt
    verdict = _verdict(c)
    assert verdict["extra"] == GOOD and "extra_error" not in verdict


def test_a_wrong_extra_is_repaired_once(tmp_path, monkeypatch):
    c = make(tmp_path, reply_fields={"verify": ESTIMATE})
    seen = _verifier(monkeypatch, {"decision": "DRAFT", "extra": BAD}, {"decision": "DRAFT", "extra": GOOD})
    assert research.run_thread(c, PAIR) == "DRAFT"
    assert len(seen) == 2 and seen[1].identity.endswith(":contract-repair")
    assert _verdict(c)["extra"] == GOOD


@pytest.mark.parametrize("reply, problem", [
    ({"decision": "DRAFT", "reason": "sound", "extra": BAD}, "500 is above 100"),
    ({"decision": "DRAFT", "reason": "sound"}, "missing extra"),
    ({"decision": "DRAFT", "reason": "sound", "extra": "none"}, "expected object"),
])
def test_an_extra_still_wrong_after_the_repair_is_dropped_and_the_verdict_stands(tmp_path, monkeypatch, reply, problem):
    c = make(tmp_path, reply_fields={"verify": ESTIMATE})
    seen = _verifier(monkeypatch, reply)
    assert research.run_thread(c, PAIR) == "DRAFT"
    assert len(seen) == 2                                         # the reply, then its one repair turn
    verdict = _verdict(c)
    assert verdict["decision"] == "DRAFT" and "extra" not in verdict and problem in verdict["extra_error"]
    s = research.status(c, PAIR)
    assert (s["status"], s["reason"]) == ("DRAFT", "sound") and not s.get("failure")
    events = [json.loads(line) for line in c.path("events.jsonl").read_text().splitlines()]
    assert [e for e in events if e["kind"] == "reply_extra_dropped"]


def test_a_reply_wrong_in_the_engine_s_own_fields_still_blocks(tmp_path, monkeypatch):
    c = make(tmp_path, reply_fields={"verify": ESTIMATE})
    _verifier(monkeypatch, {"decision": "MAYBE", "extra": GOOD})
    assert research.run_thread(c, PAIR) == "BLOCKED"
    assert not (c.thread_dir(PAIR) / f"{PAIR}.verdict.json").exists()


def test_the_transitions_do_not_read_the_fields(tmp_path, monkeypatch):
    c = make(tmp_path, reply_fields={"verify": ESTIMATE}, rounds=2)
    _verifier(monkeypatch, {"decision": "ITERATE", "reason": "more", "action": "do", "extra": {"estimate": {"gain": 100}}},
              {"decision": "PAUSE", "reason": "stop", "extra": {"estimate": {"gain": 100}}})
    assert research.run_thread(c, PAIR) == "PAUSE" and research.status(c, PAIR)["round"] == 2


def test_the_build_verifier_takes_its_own_fields_and_the_brief_review_none(tmp_path, monkeypatch):
    c = make(tmp_path, extensions={"path": "deploy", "build_check": "check_mod:check"}, build={"product": ["rule.py"]},
             reply_fields={"build_verify": ESTIMATE})
    (tmp_path / "deploy").mkdir()
    (tmp_path / "deploy" / "check_mod.py").write_text(
        "def check(campaign, unit, product):\n    return {'passed': True, 'summary': 'ran clean'}\n")
    sys.modules.pop("check_mod", None)
    briefs, real = [], stub.reply
    seen = _verifier(monkeypatch, {"decision": "ACCEPT", "reason": "works", "extra": GOOD}, stage="build_verify")
    patched = stub.reply
    monkeypatch.setattr(stub, "reply", lambda campaign, request: (
        briefs.append(request) if request.stage == "build_verify" and ":brief" in request.identity else None, patched(campaign, request))[1])
    assert research.run_thread(c, PAIR) == "DRAFT" and edit.run(c, PAIR) == "done"
    assert build.status(c, PAIR)["status"] == "accepted"
    (verdict,) = json.loads((c.thread_dir(PAIR) / "build" / "verdicts.json").read_text())
    assert verdict["decision"] == "ACCEPT" and verdict["extra"] == GOOD
    assert "extra" in seen[0].schema["properties"] and '"estimate"' in seen[0].prompt
    (brief,) = briefs
    assert "extra" not in brief.schema["properties"] and '"estimate"' not in brief.prompt
    (research_verdict,) = json.loads((c.thread_dir(PAIR) / f"{PAIR}.verdict.json").read_text())
    assert "extra" not in research_verdict and "extra_error" not in research_verdict


def test_without_the_setting_the_contracts_are_as_before(tmp_path, monkeypatch):
    c = make(tmp_path)
    seen = _verifier(monkeypatch, {"decision": "DRAFT", "reason": "sound"})
    assert research.run_thread(c, PAIR) == "DRAFT"
    assert seen[0].schema == contracts.SCHEMAS["verify"] and "deployment's fields" not in seen[0].prompt
    assert set(_verdict(c)) == {"round", "at", "note_sha256", "decision", "reason"}


@pytest.mark.parametrize("settings, message", [
    ({"reply_fields": ["verify"]}, "reply_fields must be"),
    ({"reply_fields": {"scan": ESTIMATE}}, "reply_fields.scan"),
    ({"reply_fields": {"verify": {}}}, "reply_fields.verify must be"),
    ({"reply_fields": {"verify": {"estimate": "number"}}}, "reply_fields.verify must be"),
    ({"reply_fields": {"verify": ESTIMATE}, "research_scheme": "composable"}, "classic scheme"),
])
def test_a_declaration_the_engine_cannot_serve_fails_when_the_campaign_loads(tmp_path, settings, message):
    with pytest.raises(ValueError, match=message):
        make(tmp_path, **settings)
