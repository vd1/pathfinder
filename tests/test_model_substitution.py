"""A change of model when a subscription's usage runs out (statarb OBS-10, 12 December 2026). A campaign that
met a usage limit stopped, and statarb runs with nobody in the loop. A route may now declare ordered substitutes:
the engine chooses, before each call, the first model of the route that is neither at its limit nor past the
share of its window the campaign set; a call that meets the limit is run again on the next one; the first model
is taken again once its reset time has passed. With "limits": {"when_none": "end"} a call that no model can
serve is refused at once with the reset time, no stop marker is written, and the command ends with status 75."""
import json, time
from datetime import datetime, timezone
import pytest
from pathfinder import admission, cli, config, exhaustion, research, scan, substitution, transport
from stubcampaign import make

PEER = {"model": "alpha", "substitutes": [{"backend": "stub", "model": "beta"}]}


def _iso(seconds):
    return datetime.fromtimestamp(time.time() + seconds, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _pause(model, seconds=3600):
    return exhaustion.record("stub", f"You've hit your {model} limit", until=_iso(seconds), model=model)


def _rows(c):
    p = c.path("receipts.jsonl")
    return [json.loads(line) for line in p.read_text().splitlines()] if p.exists() else []


def _peer(c):
    return transport.call("p", campaign=c, model=c.model, tools=False, search=False, cwd=c.path("w"), timeout=60,
                          thread="Q1P1", stage="peer", actor="ada")


def _limits(monkeypatch, *models):
    """The provider answers a call to one of these models with its usage limit, as Claude does."""
    real = transport._attempt

    def attempt(campaign, request):
        if request.model not in models:
            return real(campaign, request)
        r = {"text": "", "session": None, "seconds": 0.0, "outcome": "error", "transport_failed": True,
             "error": f"You've hit your {request.model} limit · resets 2am",
             "provider_limit": {"reset_at": _iso(3600), "type": "seven_day"}}
        transport._receipt(campaign, request.thread, request.stage, request.actor, request.model, r)
        return r
    monkeypatch.setattr(transport, "_attempt", attempt)


def test_a_call_runs_on_the_first_model_while_it_has_usage_left(tmp_path):
    c = make(tmp_path, routes={"peer": PEER})
    assert _peer(c)["outcome"] == "completed"
    (row,) = _rows(c)
    assert row["model"] == "alpha" and "substituted_for" not in row["route"]


def test_a_model_at_its_limit_is_replaced_by_the_next_of_its_route(tmp_path):
    c = make(tmp_path, routes={"peer": PEER})
    pause = _pause("alpha")
    assert _peer(c)["outcome"] == "completed"
    (row,) = _rows(c)
    assert row["model"] == "beta" and row["route"]["key"] == "peer"
    assert row["route"]["substituted_for"] == {"backend": "stub", "model": "alpha"}
    assert row["route"]["substitution"] == {"reason": "limit", "share": None, "reset_at": pause["until"]}
    assert not c.path("stop.json").exists()


def test_the_call_that_meets_the_limit_is_run_again_on_the_substitute(tmp_path, monkeypatch):
    c = make(tmp_path, routes={"peer": PEER})
    _limits(monkeypatch, "alpha")
    assert research.run_thread(c, "Q1P1") == "DRAFT"                # the unit did not fail
    rows = _rows(c)
    assert (rows[0]["model"], rows[0]["failure"]["class"]) == ("alpha", "quota")
    assert rows[1]["model"] == "beta" and rows[1]["outcome"] == "completed"
    assert [r["model"] for r in rows if r["stage"] == "peer"].count("alpha") == 1     # asked once, then known
    assert not c.path("stop.json").exists() and exhaustion.active("stub", "alpha")


def test_the_first_model_is_taken_again_after_its_reset(tmp_path):
    c = make(tmp_path, routes={"peer": PEER})
    _pause("alpha", seconds=1)
    assert _peer(c)["outcome"] == "completed"
    time.sleep(1.2)
    assert _peer(c)["outcome"] == "completed"
    assert [r["model"] for r in _rows(c)] == ["beta", "alpha"]


def test_a_route_gives_way_before_the_limit_at_the_share_the_campaign_set(tmp_path):
    c = make(tmp_path, routes={"peer": PEER}, limits={"switch_at": 0.9})
    exhaustion.note_usage("stub", "alpha", {"share": 0.89, "reset_at": _iso(3600), "type": "seven_day"})
    _peer(c)
    exhaustion.note_usage("stub", "alpha", {"share": 0.92, "reset_at": _iso(3600), "type": "seven_day"})
    _peer(c)
    first, second = _rows(c)
    assert first["model"] == "alpha" and second["model"] == "beta"
    assert second["route"]["substitution"]["reason"] == "share" and second["route"]["substitution"]["share"] == 0.92


def test_a_share_is_no_reason_without_a_level_or_when_every_model_passed_it(tmp_path):
    plain = make(tmp_path / "plain", routes={"peer": PEER})
    exhaustion.note_usage("stub", "alpha", {"share": 0.99, "reset_at": _iso(3600), "type": "seven_day"})
    _peer(plain)
    assert _rows(plain)[0]["model"] == "alpha"
    c = make(tmp_path / "level", routes={"peer": PEER}, limits={"switch_at": 0.9})
    exhaustion.note_usage("stub", "beta", {"share": 0.95, "reset_at": _iso(3600), "type": "seven_day"})
    _peer(c)
    assert _rows(c)[0]["model"] == "alpha"                         # both past the level: the first, until its limit


def test_a_share_whose_window_has_reset_is_forgotten(tmp_path):
    c = make(tmp_path, routes={"peer": PEER}, limits={"switch_at": 0.9})
    exhaustion.note_usage("stub", "alpha", {"share": 0.97, "reset_at": _iso(-5), "type": "seven_day"})
    assert exhaustion.usage("stub", "alpha") is None
    _peer(c)
    assert _rows(c)[0]["model"] == "alpha"


def _claude_event(top, windows):
    return json.dumps({"type": "rate_limit_event", "rate_limit_info": {
        "status": "allowed_warning", "resetsAt": windows["seven_day"][1], "rateLimitType": "seven_day", **top,
        "unifiedWindows": {name: {"utilization": u, "resetsAt": at, "status": "allowed"} for name, (u, at) in windows.items()}}})


def test_the_share_is_that_of_the_window_the_last_event_names():
    soon, late = int(time.time()) + 3600, int(time.time()) + 86400
    stamp = lambda epoch: datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = [_claude_event({}, {"seven_day": (0.2, late), "seven_day_overage_included": (0.3, late)}), "not json",
             _claude_event({"utilization": 0.93}, {"seven_day": (0.93, late), "five_hour": (0.97, soon)})]
    assert transport._provider_usage("claude", lines) == {"share": 0.93, "reset_at": stamp(late), "type": "seven_day"}
    # an event without a share of its own: the window it names, not the fullest (that one may be another model's)
    assert transport._provider_usage("claude", lines[:1]) == {"share": 0.2, "reset_at": stamp(late), "type": "seven_day"}
    assert transport._provider_usage("claude", ["{}"]) is None
    codex = [json.dumps({"type": "token_count", "rate_limits": {
        "primary": {"used_percent": 91.0, "window_minutes": 10080, "resets_at": late}, "secondary": None}})]
    assert transport._provider_usage("codex", codex) == {"share": 0.91, "reset_at": stamp(late), "type": "primary"}


def test_a_receipt_records_the_share_and_the_next_call_knows_it(tmp_path):
    c = make(tmp_path)
    usage = {"share": 0.93, "reset_at": _iso(3600), "type": "seven_day"}
    transport._receipt(c, "Q1P1", "peer", "ada", "alpha", {"outcome": "completed", "provider_usage": usage})
    assert _rows(c)[0]["provider_usage"] == usage
    assert exhaustion.usage("stub", "alpha")["share"] == 0.93


def test_with_every_model_at_its_limit_the_call_ends_at_once_with_the_reset_time(tmp_path):
    c = make(tmp_path, routes={"peer": PEER}, limits={"when_none": "end"})
    _pause("alpha", 7200); late = _pause("beta", 3600)
    start = time.time()
    with pytest.raises(admission.LimitReached, match=late["until"]):   # the earliest reset: when a call can run again
        _peer(c)
    assert time.time() - start < 2 and not c.path("stop.json").exists()
    (row,) = _rows(c)
    assert row["outcome"] == "refused" and "no model of the route" in row["error"]
    assert substitution.ended()["until"] == late["until"]


def test_a_limit_met_with_no_substitute_left_writes_no_stop_marker_when_calls_end(tmp_path, monkeypatch):
    c = make(tmp_path, routes={"peer": PEER}, limits={"when_none": "end"})
    _limits(monkeypatch, "alpha", "beta")
    assert research.run_thread(c, "Q1P1") == "stopped"
    assert [r["model"] for r in _rows(c)] == ["alpha", "beta"] and not c.path("stop.json").exists()
    assert research.status(c, "Q1P1")["status"] == "stopped"       # resumed by the next command after the reset


def test_a_stage_without_substitutes_waits_for_its_own_model(tmp_path):
    c = make(tmp_path, pairs=("Q1P1", "Q1P2"), routes={"peer": PEER, "scan": {"model": "alpha"}},
             limits={"when_none": "end"})
    _pause("alpha")
    scan.run(c)                                                   # scan scores are on one model's scale: no other is tried
    assert all(r["stage"] == "scan" and r["outcome"] == "refused" for r in _rows(c)) and _rows(c)
    assert not c.path("stop.json").exists() and substitution.ended()["model"] == "alpha"


def test_without_the_setting_a_limit_with_no_substitute_left_stops_the_campaign_as_before(tmp_path, monkeypatch):
    c = make(tmp_path, routes={"peer": PEER})
    _limits(monkeypatch, "alpha", "beta")
    r = _peer(c)
    assert r["failure"]["class"] == "quota" and c.path("stop.json").exists()
    assert [x["model"] for x in _rows(c)] == ["alpha", "beta"]


def test_without_the_setting_calls_wait_for_the_model_that_resets_first(tmp_path):
    c = make(tmp_path, routes={"peer": PEER})
    _pause("alpha", 3600); _pause("beta", 2)
    start = time.time()
    assert _peer(c)["outcome"] == "completed"
    assert time.time() - start >= 1.0 and _rows(c)[0]["model"] == "beta"


def test_the_command_ends_with_its_own_status_and_names_the_reset(tmp_path, capsys):
    c = make(tmp_path, routes={"peer": PEER}, limits={"when_none": "end"})
    _pause("alpha", 7200); late = _pause("beta", 3600)
    start = time.time()
    code = cli.main(["--root", str(c.root), "research", "--pairs", "Q1P1"])
    out = capsys.readouterr().out
    assert code == cli.LIMIT_STATUS == 75 and late["until"] in out and time.time() - start < 20
    assert not c.path("stop.json").exists()
    exhaustion.clear("stub@alpha")
    assert cli.main(["--root", str(c.root), "research", "--pairs", "Q1P1"]) == 0     # resumes by itself
    assert research.status(c, "Q1P1")["status"] == "DRAFT"


def test_a_campaign_that_declares_nothing_is_called_as_before(tmp_path):
    c = make(tmp_path, routes={"peer": {"model": "alpha"}})
    assert not substitution.declared(c)
    _pause("alpha", 2)
    start = time.time()
    assert _peer(c)["outcome"] == "completed" and time.time() - start >= 1.0      # admission waits for the reset


@pytest.mark.parametrize("routes, message", [
    ({"peer": {"model": "alpha", "substitutes": {"model": "beta"}}}, "must be a list"),
    ({"peer": {"model": "alpha", "substitutes": [{"model": "beta"}]}}, "backend and model"),
    ({"peer": {"model": "alpha", "substitutes": [{"backend": "stub", "model": "beta", "seats": 2}]}}, "unknown keys"),
    ({"peer": {"model": "alpha", "substitutes": [{"backend": "stub", "model": "alpha"}]}}, "names the route's own model"),
    ({"peer": PEER, "verify": {"model": "gamma", "substitutes": [{"backend": "stub", "model": "beta"}]}}, "independence"),
    ({"peer": {"model": "alpha", "substitutes": [{"backend": "stub", "model": "gamma"}]}, "verify": {"model": "gamma"}},
     "independence"),
    ({"peer": PEER, "build_verify": {"model": "delta", "substitutes": [{"backend": "stub", "model": "alpha"}]}},
     "independence"),                                              # the builder follows peer
])
def test_a_route_s_substitutes_are_checked_when_the_campaign_is_loaded(tmp_path, routes, message):
    with pytest.raises(ValueError, match=message):
        make(tmp_path, routes=routes)


@pytest.mark.parametrize("limits, message", [
    ({"switch_at": 1.5}, "switch_at"), ({"switch_at": True}, "switch_at"), ({"when_none": "stop"}, "when_none"),
    ({"share": 0.9}, "unknown keys"), ([0.9], "must be an object"),
])
def test_the_limits_block_is_checked_too(tmp_path, limits, message):
    with pytest.raises(ValueError, match=message):
        make(tmp_path, limits=limits)


def test_a_verifier_may_have_a_substitute_no_writer_can_run_on(tmp_path, monkeypatch):
    c = make(tmp_path, routes={"peer": PEER, "verify": {"model": "gamma", "substitutes": [{"backend": "stub", "model": "delta"}]}})
    _pause("gamma")
    assert research.run_thread(c, "Q1P1") == "DRAFT"
    assert {r["model"] for r in _rows(c) if r["stage"] == "verify"} == {"delta"}
    assert config.load(c.root).raw["routes"]["verify"]["substitutes"][0]["model"] == "delta"
