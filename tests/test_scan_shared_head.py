"""What consecutive scans share goes where the cache can read it (statarb, 11 December 2026). The provider's
cache reads a prefix only up to the end of the system prompt or the end of the whole message, so six pairs of
one paper, whose prompts began with the same instructions and the same paper, shared nothing: each wrote
about 8,400 tokens. "scan": {"shared_head": true} sends the instructions, the state of play common to all
pairs and the Q paper as text appended to the system prompt, and only the P paper and the pair's own entry as
the message. Off by default: the judge then reads its task as system text, which may move scores."""
import json
import pytest
from pathfinder import scan, stub, transport
from pathfinder.config import Campaign
from stubcampaign import make
from scancampaign import numbered, scan_calls


def _seen(monkeypatch):
    real, seen = stub.reply, []
    monkeypatch.setattr(stub, "reply", lambda campaign, request: (seen.append(request), real(campaign, request))[1])
    return seen


def _context(c, pairs=None):
    c.path("scan-context.json").write_text(json.dumps(
        {"revision": "r1", "text": "Desk-wide finding: costs dominate.", "pairs": pairs or {}}))


def test_pairs_of_one_paper_share_their_system_text_and_differ_in_the_message(tmp_path, monkeypatch):
    c = numbered(tmp_path, q=(1, 2), p=(1, 2), scan={"shared_head": True})
    _context(c, {"Q001-P002": "Tried in March; refused on costs."})
    seen = _seen(monkeypatch)
    scan.run(c)
    by = {r.thread: r for r in seen}
    a, b, other = by["Q001-P001"], by["Q001-P002"], by["Q002-P001"]
    assert a.system == b.system != other.system
    assert "Abstract of c1." in a.system and "Desk-wide finding" in a.system and "feasibility" in a.system
    assert "Abstract of s1." not in a.system and "Abstract of s2." not in a.system
    assert "S item 1" in a.prompt and "Abstract of s1." in a.prompt and "Abstract of c1." not in a.prompt
    assert "Tried in March" in b.prompt and scan.ENTRY_RULE in b.prompt and "Tried in March" not in b.system
    assert "Tried in March" not in a.prompt
    rows = {r["pair_id"]: r for r in scan.current(c)}
    assert all(r["shared_head"] is True and r["error"] is None for r in rows.values())
    assert rows["Q001-P002"]["context_sha256"] != rows["Q001-P001"]["context_sha256"]


def test_without_the_setting_the_prompt_is_one_message_as_before(tmp_path, monkeypatch):
    c = numbered(tmp_path, q=(1,), p=(1,))
    seen = _seen(monkeypatch)
    scan.run(c)
    assert seen[0].system is None and "Abstract of c1." in seen[0].prompt and "Abstract of s1." in seen[0].prompt
    assert "shared_head" not in scan.current(c)[0]


def test_the_two_parts_together_carry_what_the_single_prompt_carried(tmp_path):
    c = numbered(tmp_path, q=(1,), p=(1,), scan={"shared_head": True})
    _context(c, {"Q001-P001": "An entry."})
    (pid, q, p), = scan.pairs(c)
    pctx = scan.for_pair(scan.context_of(c), pid)
    system, message = scan.render_parts(c, q, p, pctx)
    whole = scan.render(c, q, p, pctx)
    for piece in ("Abstract of c1.", "Abstract of s1.", "C item 1", "S item 1", "Desk-wide finding", "An entry.",
                  scan.ENTRY_RULE, "Output exactly one JSON object"):
        assert piece in whole and piece in system + message


def test_the_retry_note_goes_in_the_message(tmp_path, monkeypatch):
    c = numbered(tmp_path, q=(1,), p=(1,), scan={"shared_head": True})
    real = stub.reply
    monkeypatch.setattr(stub, "reply", lambda campaign, request: "no json here")
    scan.run(c)
    monkeypatch.setattr(stub, "reply", real)
    seen = _seen(monkeypatch)
    scan.run(c, retry_failed=True, note="Reminder: one object only.\n")
    assert seen[0].prompt.rstrip().endswith("Reminder: one object only.") and "Reminder" not in seen[0].system


def test_the_budget_counts_both_parts(tmp_path):
    c = numbered(tmp_path, q=(1,), p=(1,), scan={"shared_head": True}, prompt_budgets={"scan": 400})
    (pid, q, p), = scan.pairs(c)
    with pytest.raises(transport.PromptTooLarge):
        scan.render_parts(c, q, p, None)


def test_the_receipt_counts_both_parts(tmp_path):
    c = numbered(tmp_path, q=(1,), p=(1,), scan={"shared_head": True})
    scan.run(c)
    (call,) = scan_calls(c)
    assert call["system_chars"] > 500 and call["prompt_chars"] > call["system_chars"]


@pytest.mark.parametrize("settings, message", [
    ({"shared_head": "yes"}, "scan.shared_head must be true or false"),
    ({"shared_head": True, "mode": "row"}, "scan by pair"),
])
def test_a_setting_the_engine_cannot_serve_fails_when_the_campaign_loads(tmp_path, settings, message):
    with pytest.raises(ValueError, match=message):
        make(tmp_path, scan=settings)


def _claude(tmp_path, backend="claude"):
    return Campaign(root=tmp_path, backend=backend, model="m", scan_model="m", peer_search=True, seats=1, cut=1,
                    rounds=1, allowances={}, budget_usd=9, prices={}, scan_fulltext=None, raw={})


def _request(**more):
    return transport.ModelRequest(identity="i", prompt="the pair", model="m", tools=False, search=False, timeout=9,
                                  thread="T", stage="scan", actor="judge", **more)


def test_claude_receives_the_system_text_from_a_file_and_the_message_alone(tmp_path):
    c = _claude(tmp_path)
    prompt, cmd = transport._dispatch(c, _request(system="the task"), tmp_path, "a" * 32)
    assert prompt == "the pair"
    path = cmd[cmd.index("--append-system-prompt-file") + 1]
    assert open(path).read() == "the task" and cmd.index("--append-system-prompt-file") > cmd.index("--tools")


def test_a_backend_without_a_system_slot_receives_one_prompt(tmp_path):
    prompt, cmd = transport._dispatch(_claude(tmp_path, "codex"), _request(system="the task"), tmp_path, "a" * 32)
    assert prompt == "the task\n\nthe pair" and "--append-system-prompt-file" not in cmd


def test_a_request_without_system_text_is_sent_as_before(tmp_path):
    prompt, cmd = transport._dispatch(_claude(tmp_path), _request(), tmp_path, "a" * 32)
    assert prompt == "the pair" and "--append-system-prompt-file" not in cmd
