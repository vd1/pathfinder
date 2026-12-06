"""A scan judge that may search the web (7 December 2026). A usefulness census needs each pair judged against
public sources the two items do not contain. "scan": {"search": true} makes the by-pair judge a reader with web
search: it may read and search, never write. Without the setting the judge has no tools, as before."""
import json
import pytest
from pathfinder import config, scan, stub, transport
from pathfinder.config import Campaign
from stubcampaign import make

OWN_PROMPT = "Judge {{Q_TITLE}} against {{P_TITLE}} from public sources.\n{{Q_BODY}}\n{{P_BODY}}\n"
CONTRACT = {"name": "usefulness/1", "fields": {"sources": {"type": "array", "items": {"type": "string"}}}}


def _campaign(tmp_path, prompt=OWN_PROMPT, **overrides):
    c = make(tmp_path, **overrides)
    if prompt is not None:
        c.path("prompts").mkdir(exist_ok=True)
        c.path("prompts/scan.md").write_text(prompt)
    return c


def _seen(monkeypatch, extra=None):
    seen = []

    def reply(campaign, request):
        seen.append(request)
        out = {"feasibility": 50, "gain": 50, "connexion": "c", "rationale": "r"}
        if extra is not None:
            out["extra"] = extra if ":contract-repair" in request.identity else {"sources": "not a list"}
        return json.dumps(out)

    monkeypatch.setattr(stub, "reply", reply)
    return seen


def _rows(c):
    return [json.loads(line) for line in c.path("scan.jsonl").read_text().splitlines() if line.strip()]


def test_without_the_setting_the_judge_has_no_tools_and_the_row_is_unchanged(tmp_path, monkeypatch):
    c = _campaign(tmp_path, prompt=None)
    seen = _seen(monkeypatch)
    scan.run(c)
    (request,) = seen
    assert (request.tools, request.search, request.reads) == (False, False, False)
    (row,) = _rows(c)
    assert "search" not in row and "tool_calls" not in row


def test_with_the_setting_the_judge_is_a_reader_with_web_search(tmp_path, monkeypatch):
    c = _campaign(tmp_path, scan={"search": True})
    seen = _seen(monkeypatch)
    scan.run(c)
    (request,) = seen
    assert (request.tools, request.search, request.reads) == (True, True, True)
    (row,) = _rows(c)
    assert row["search"] is True and row["tool_calls"] == 0 and row["error"] is None   # the stub searches nothing


def test_the_repair_turn_of_a_searching_judge_has_no_tools(tmp_path, monkeypatch):
    c = _campaign(tmp_path, scan={"search": True}, scan_contract=CONTRACT)
    seen = _seen(monkeypatch, extra={"sources": ["https://example.org/a"]})
    scan.run(c)
    first, repair = seen
    assert first.tools and first.search and ":contract-repair" in repair.identity
    assert (repair.tools, repair.search, repair.reads) == (False, False, False)
    assert _rows(c)[0]["extra"] == {"sources": ["https://example.org/a"]}


def test_a_searching_scan_needs_the_campaign_s_own_prompt(tmp_path, monkeypatch):
    c = _campaign(tmp_path, prompt=None, scan={"search": True})     # the engine's prompt tells the judge not to browse
    seen = _seen(monkeypatch)
    with pytest.raises(ValueError, match="prompts/scan.md"):
        scan.run(c)
    assert seen == [] and not c.path("scan.jsonl").exists()


@pytest.mark.parametrize("settings, message", [
    ({"scan": {"search": "yes"}}, "scan.search must be true or false"),
    ({"scan": {"search": True, "mode": "row"}}, "scan.search applies to a scan by pair"),
    ({"scan": {"search": True}, "restricted_collection": {"manifest": "m.json", "sha256": "0" * 64}},
     "restricted collection"),
])
def test_malformed_or_contradictory_settings_fail_when_the_campaign_loads(tmp_path, settings, message):
    with pytest.raises(ValueError, match=message):
        make(tmp_path, **settings)


def _real(tmp_path, backend):
    return Campaign(root=tmp_path, backend=backend, model="m", scan_model="m", peer_search=True, seats=1, cut=1,
                    rounds=1, allowances={}, budget_usd=9, prices={}, scan_fulltext=None, raw={})


def test_a_claude_reader_with_search_can_read_and_search_and_nothing_else(tmp_path):
    cmd = transport._command(_real(tmp_path, "claude"), "m", tools=True, search=True, cwd=tmp_path, reads=True)
    assert cmd[cmd.index("--tools") + 1] == "Read,Glob,Grep,WebSearch,WebFetch"


def test_a_codex_reader_with_search_keeps_the_read_only_sandbox(tmp_path):
    cmd = transport._command(_real(tmp_path, "codex"), "m", tools=True, search=True, cwd=tmp_path, reads=True)
    assert "--search" in cmd and cmd[cmd.index("--sandbox") + 1] == "read-only"
    assert "sandbox_workspace_write.network_access=true" not in cmd


def test_a_searching_judge_is_not_given_the_paper_pool_rule(tmp_path):
    """Nagoya, 7 December 2026: the rule named the shared pool and said to report missing papers rather than
    fetch them, so the judge went to the shell first and was told not to look anything up."""
    c = _campaign(tmp_path, scan={"search": True})
    judge = transport.request("p", model="m", tools=True, search=True, reads=True, cwd=c.root, timeout=10,
                              thread="Q1P1", stage="scan", actor="judge")
    reviewer = transport.request("p", model="m", tools=True, search=True, reads=True, cwd=c.root, timeout=10,
                                 thread="Q1P1", stage="paper_review", actor="reviewer")
    assert transport.pool_rule(c, judge) == ""
    assert "Shared pool" in transport.pool_rule(c, reviewer)          # other readers keep it
