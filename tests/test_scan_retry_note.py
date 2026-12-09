"""A retry that carries the operator's note (10 December 2026). Nagoya's judge failed its contract on twenty
pairs for reasons a sentence would have prevented; `scan --retry-failed` resends the same prompt, so the
deployment called the engine's internals to add a reminder. `--note FILE` appends the operator's text to the
prompt of each pair being retried, keeps the text, and records its digest on the row."""
import hashlib
import pytest
from pathfinder import cli, scan, stub
from stubcampaign import make

NOTE = "Reminder: give every source a locator.\n"
SHA = hashlib.sha256(NOTE.encode()).hexdigest()


def _failed_once(tmp_path, monkeypatch, pairs=("Q1P1", "Q1P2"), failing="Q1P2"):
    """A campaign whose scan has one failed pair; returns it with the list that collects later requests."""
    c = make(tmp_path, pairs=pairs)
    real, seen = stub.reply, []
    monkeypatch.setattr(stub, "reply", lambda campaign, request:
                        "no json here" if request.thread == failing else real(campaign, request))
    scan.run(c)
    monkeypatch.setattr(stub, "reply", lambda campaign, request: (seen.append(request), real(campaign, request))[1])
    return c, seen


def test_the_note_ends_the_prompt_of_a_retried_pair_and_is_recorded(tmp_path, monkeypatch):
    c, seen = _failed_once(tmp_path, monkeypatch)
    scan.run(c, retry_failed=True, note=NOTE)
    (request,) = seen                                             # the scored pair is not asked again
    assert request.thread == "Q1P2" and request.prompt.rstrip().endswith(NOTE.strip())
    row = scan.history(c, "Q1P2")[-1]
    assert row["error"] is None and row["retry_note_sha256"] == SHA
    assert c.path(f"scan-notes/{SHA}.md").read_text() == NOTE
    assert "retry_note_sha256" not in scan.history(c, "Q1P1")[-1]


def test_a_pair_never_tried_gets_the_plain_prompt(tmp_path, monkeypatch):
    c, seen = _failed_once(tmp_path, monkeypatch)
    rows = c.path("scan.jsonl").read_text().splitlines()
    c.path("scan.jsonl").write_text(rows[1] + "\n")               # as if the scan stopped before Q1P1
    scan.run(c, retry_failed=True, note=NOTE)
    by_pair = {r.thread: r for r in seen}
    assert NOTE.strip() not in by_pair["Q1P1"].prompt and NOTE.strip() in by_pair["Q1P2"].prompt
    assert "retry_note_sha256" not in scan.history(c, "Q1P1")[-1]


def test_without_a_note_a_retry_is_as_before(tmp_path, monkeypatch):
    c, seen = _failed_once(tmp_path, monkeypatch)
    scan.run(c, retry_failed=True)
    assert "retry_note_sha256" not in scan.history(c, "Q1P2")[-1] and not c.path("scan-notes").exists()


def test_the_command_reads_the_note_from_a_file(tmp_path, monkeypatch):
    c, seen = _failed_once(tmp_path / "c", monkeypatch)
    note = tmp_path / "note.md"
    note.write_text(NOTE)
    cli.main(["--root", str(c.root), "scan", "--retry-failed", "--note", str(note)])
    assert scan.history(c, "Q1P2")[-1]["retry_note_sha256"] == SHA


def test_a_note_is_refused_where_it_cannot_apply(tmp_path, monkeypatch):
    c, seen = _failed_once(tmp_path / "c", monkeypatch)
    empty = tmp_path / "empty.md"
    empty.write_text("  \n")
    with pytest.raises(ValueError, match="--note goes with --retry-failed"):
        cli.main(["--root", str(c.root), "scan", "--note", str(empty)])
    with pytest.raises(ValueError, match="is empty"):
        cli.main(["--root", str(c.root), "scan", "--retry-failed", "--note", str(empty)])
    with pytest.raises(ValueError, match="cannot be read"):
        cli.main(["--root", str(c.root), "scan", "--retry-failed", "--note", str(tmp_path / "absent.md")])
    assert seen == []
