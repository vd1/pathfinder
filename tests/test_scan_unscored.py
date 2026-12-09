"""A scan whose judgement is all in the deployment's fields (10 December 2026). Nagoya's merged usefulness scan
put every answer in "extra" and told the judge to write zero for feasibility and gain; four of twenty contract
failures were only a judge that did not. "scan_contract": {"scores": false} says the engine's two scores are
not asked for: the reply needs neither, a judged row holds none, and nothing ranks the campaign."""
import json
import pytest
from pathfinder import campaign_state, cli, scan, select, stub
from stubcampaign import make

OWN_PROMPT = "Judge {{Q_TITLE}} against {{P_TITLE}}.\n{{Q_BODY}}\n{{P_BODY}}\n"
CONTRACT = {"name": "usefulness/1", "scores": False, "fields": {"verdict": {"type": "string"}}}


def _campaign(tmp_path, prompt=OWN_PROMPT, **overrides):
    c = make(tmp_path, **{"scan_contract": CONTRACT, **overrides})
    if prompt is not None:
        c.path("prompts").mkdir(exist_ok=True)
        c.path("prompts/scan.md").write_text(prompt)
    return c


def _judge(monkeypatch, reply=None):
    seen = []

    def answer(campaign, request):
        seen.append(request)
        return json.dumps(reply or {"connexion": "c", "rationale": "r", "extra": {"verdict": "useful"}})

    monkeypatch.setattr(stub, "reply", answer)
    return seen


def test_a_reply_without_scores_is_a_judged_row(tmp_path, monkeypatch):
    c = _campaign(tmp_path)
    seen = _judge(monkeypatch)
    scan.run(c)
    assert len(seen) == 1                                         # accepted as it came: no repair turn
    (row,) = scan.rows(c)
    assert row["error"] is None and row["scores"] is False and row["extra"] == {"verdict": "useful"}
    assert row["feasibility"] is None and row["gain"] is None
    assert "feasibility" not in seen[0].schema["properties"] and "feasibility" not in seen[0].schema["required"]


def test_a_judged_row_is_not_asked_again_even_on_retry(tmp_path, monkeypatch):
    c = _campaign(tmp_path)
    seen = _judge(monkeypatch)
    scan.run(c)
    scan.run(c)
    scan.run(c, retry_failed=True)
    assert len(seen) == 1
    doc = campaign_state.scan_document(c)                         # the operator page lists it, unranked, with no error
    assert [dict(zip(doc["columns"], r))["error"] for r in doc["rows"]] == [None] and len(doc["rows"]) == 1


def test_a_failed_row_of_such_a_scan_is_retried(tmp_path, monkeypatch):
    c = _campaign(tmp_path)
    monkeypatch.setattr(stub, "reply", lambda campaign, request: "no json here")
    scan.run(c)
    assert scan.rows(c)[0]["error"]
    seen = _judge(monkeypatch)
    scan.run(c, retry_failed=True)
    assert len(seen) == 1 and scan.current(c)[0]["error"] is None


def test_nothing_ranks_a_campaign_without_scores(tmp_path, monkeypatch, capsys):
    c = _campaign(tmp_path)
    _judge(monkeypatch)
    scan.run(c)
    with pytest.raises(ValueError, match="no scores to rank"):
        select.run(c, 50, False, None, None)
    with pytest.raises(ValueError, match="no scores to rank"):
        cli.main(["--root", str(c.root), "research"])


def test_it_needs_the_campaign_s_own_prompt(tmp_path, monkeypatch):
    c = _campaign(tmp_path, prompt=None)                          # the engine's prompt asks for the two scores
    seen = _judge(monkeypatch)
    with pytest.raises(ValueError, match="prompts/scan.md"):
        scan.run(c)
    assert seen == []


@pytest.mark.parametrize("settings, message", [
    ({"scan_contract": {**CONTRACT, "scores": "no"}}, "scan_contract.scores must be true or false"),
    ({"scan_contract": CONTRACT, "scan": {"mode": "row"}}, "a scan by row ranks the partners"),
])
def test_malformed_or_contradictory_settings_fail_when_the_campaign_loads(tmp_path, settings, message):
    with pytest.raises(ValueError, match=message):
        make(tmp_path, **settings)


def test_with_scores_true_or_absent_the_contract_is_as_before(tmp_path, monkeypatch):
    c = make(tmp_path, scan_contract={**CONTRACT, "scores": True})
    seen = _judge(monkeypatch, {"feasibility": 40, "gain": 60, "extra": {"verdict": "useful"}})
    scan.run(c)
    (row,) = scan.rows(c)
    assert (row["feasibility"], row["gain"]) == (40, 60) and "scores" not in row
    assert "feasibility" in seen[0].schema["required"]
