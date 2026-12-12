"""A usage limit on one model (statarb PF-03, 12 December 2026). Claude answered every Fable call with "You've
hit your Fable limit · resets 2am (Europe/Paris)". The quota pattern expected "hit your limit", so the calls
were classed undiagnosed and a weekly limit looked like the failure of six papers. The message is now a quota
failure; its reset time is the one the stream gives in its rate_limit_event, since the message gives an hour
without a date; and the pause covers the model the message names, so calls to another model of the same
provider go on."""
import json, time
from datetime import datetime, timedelta, timezone
import pytest
from pathfinder import admission, cli, exhaustion, failures, health, transport
from stubcampaign import make

FABLE = ("You've hit your Fable limit · resets 2am (Europe/Paris). Switch to another model, or manage usage "
         "credits at https://claude.ai/settings/usage?from=cc_cli_limit_message, to continue.")
MODEL = "claude-fable-5-2"


def _epoch(seconds):
    return int(time.time()) + seconds


def _iso(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _event(status, resets):
    return json.dumps({"type": "rate_limit_event", "rate_limit_info": {
        "status": status, "resetsAt": resets, "rateLimitType": "seven_day_overage_included"}})


@pytest.mark.parametrize("message", [FABLE, "You've hit your Opus limit · resets 9pm", "You've hit your limit",
                                     "You've hit your weekly limit · resets Monday", "usage_limit_reached"])
def test_a_limit_message_that_names_a_model_or_a_window_is_a_quota_failure(message):
    assert failures.classify("error", message).cls == "quota"


def test_an_ordinary_sentence_about_limits_is_not(tmp_path):
    assert failures.classify("error", "the proof hit your stated bound, a limit of the method").cls == "undiagnosed"


def test_the_model_a_message_names_is_found_in_the_call_s_model():
    assert failures.limited_model(FABLE, MODEL) == MODEL
    assert failures.limited_model(FABLE, "claude-opus-5-5") is None       # the message names another model
    assert failures.limited_model("You've hit your usage limit", MODEL) is None
    assert failures.limited_model("You've hit your weekly limit", MODEL) is None


def test_the_reset_is_the_last_rejection_the_stream_reported():
    late = _epoch(86400)
    lines = [_event("allowed_warning", _epoch(60)), "not json", _event("rejected", late), json.dumps({"type": "result"})]
    assert transport._provider_limit(lines) == {"reset_at": _iso(late), "type": "seven_day_overage_included"}
    assert transport._provider_limit([_event("allowed_warning", late)]) is None
    assert transport._provider_limit([_event("rejected", "soon")]) is None


def _limited(c, resets, model=MODEL, error=FABLE):
    return transport._receipt(c, "Q1P1", "peer", "ada", model, {
        "outcome": "error", "error": error, "provider_limit": {"reset_at": _iso(resets), "type": "seven_day"}})


def test_the_receipt_and_the_pause_take_the_stream_s_reset_time(tmp_path):
    c = make(tmp_path, backend="claude")
    resets = _epoch(86400)
    failure = _limited(c, resets)
    assert (failure.cls, failure.reset_at) == ("quota", _iso(resets))
    row = json.loads(c.path("receipts.jsonl").read_text().splitlines()[-1])
    assert row["failure"]["reset_at"] == _iso(resets) and row["provider_limit"]["type"] == "seven_day"
    pause = exhaustion.active("claude", MODEL)
    assert (pause["until"], pause["until_source"], pause["model"]) == (_iso(resets), "provider", MODEL)


def test_the_pause_covers_the_model_and_not_the_provider(tmp_path):
    c = make(tmp_path, backend="claude")
    _limited(c, _epoch(3600))
    assert exhaustion.active("claude", MODEL) and exhaustion.active("claude", "claude-opus-5-5") is None
    assert exhaustion.active("claude") is None
    other = make(tmp_path / "other", backend="claude")
    start = time.time()
    with admission.admission(other, "verify", "verifier", thread="Q1P1", model="claude-opus-5-5"):
        pass
    assert time.time() - start < 1.0                              # Opus goes on working
    assert MODEL in exhaustion.describe(exhaustion.active("claude", MODEL))


def test_a_call_to_the_limited_model_waits_for_its_reset(tmp_path):
    c = make(tmp_path / "first", backend="claude")
    _limited(c, _epoch(2))
    other = make(tmp_path / "other", backend="claude")
    start = time.time()
    with admission.admission(other, "peer", "ada", thread="Q1P1", model=MODEL):
        pass
    assert time.time() - start >= 1.0


def test_a_limit_that_names_no_model_still_pauses_the_provider(tmp_path):
    c = make(tmp_path, backend="claude")
    _limited(c, _epoch(3600), error="You've hit your usage limit.")
    assert exhaustion.active("claude") and exhaustion.active("claude", "claude-opus-5-5")


def test_the_pause_is_listed_warned_of_and_cleared_by_its_name(tmp_path, capsys):
    c = make(tmp_path, backend="claude", model=MODEL)
    _limited(c, _epoch(3600))
    assert any(MODEL in w for w in health.snapshot(c)["warnings"])
    cli.main(["--root", str(tmp_path), "pauses"])
    assert MODEL in capsys.readouterr().out
    cli.main(["--root", str(tmp_path), "pauses", "--clear", f"claude@{MODEL}"])
    assert exhaustion.active("claude", MODEL) is None
