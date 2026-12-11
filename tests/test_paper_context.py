"""An entry per Q paper in the state of play (statarb, 11 December 2026). A scan of one paper against several
strategies has context that depends on the paper and not on the strategy; it was either repeated in every
pair's entry, written to the cache in each message and never read, or left out. scan-context.json may hold
"papers": {Q paper id: text}. Every pair of that paper reads it after the shared text; under shared_head it
sits in the system text, which the paper's pairs share, and each pair's own entry stays in the message. A
change of a paper's entry makes that paper's pairs stale, and no other."""
import json
import pytest
from pathfinder import scan, scan_rows, stub
from scancampaign import numbered


def _context(c, papers=None, pairs=None, text="Desk-wide finding."):
    doc = {"revision": "r1", "text": text}
    if papers is not None:
        doc["papers"] = papers
    if pairs is not None:
        doc["pairs"] = pairs
    c.path("scan-context.json").write_text(json.dumps(doc))


def _seen(monkeypatch):
    real, seen = stub.reply, {}
    monkeypatch.setattr(stub, "reply", lambda campaign, request: (
        seen.__setitem__(request.thread, request), real(campaign, request))[1])
    return seen


def test_every_pair_of_the_paper_reads_its_entry_and_no_other_paper_s_pair_does(tmp_path, monkeypatch):
    c = numbered(tmp_path, q=(1, 2), p=(1, 2))
    _context(c, papers={"c1": "Read in March: its data ends in 2019."}, pairs={"Q001-P002": "Tried; refused."})
    seen = _seen(monkeypatch)
    scan.run(c)
    a, b, other = seen["Q001-P001"].prompt, seen["Q001-P002"].prompt, seen["Q002-P001"].prompt
    assert "its data ends in 2019" in a and "its data ends in 2019" in b and "its data ends in 2019" not in other
    assert "What is known about this paper (c1)" in a and scan.PAPER_RULE in a and scan.PAPER_RULE not in other
    assert b.index("Desk-wide finding") < b.index("its data ends in 2019") < b.index("Tried; refused.")


def test_under_shared_head_it_is_in_the_system_text_and_the_pair_s_entry_in_the_message(tmp_path, monkeypatch):
    c = numbered(tmp_path, q=(1, 2), p=(1, 2), scan={"shared_head": True})
    _context(c, papers={"c1": "Read in March: its data ends in 2019."}, pairs={"Q001-P002": "Tried; refused."})
    seen = _seen(monkeypatch)
    scan.run(c)
    a, b, other = seen["Q001-P001"], seen["Q001-P002"], seen["Q002-P001"]
    assert a.system == b.system and "its data ends in 2019" in a.system and "its data ends in 2019" not in a.prompt
    assert "Tried; refused." in b.prompt and "Tried; refused." not in b.system
    assert "its data ends in 2019" not in other.system + other.prompt


def test_a_change_of_a_paper_s_entry_makes_its_pairs_stale_and_no_others(tmp_path):
    c = numbered(tmp_path, q=(1, 2), p=(1, 2))
    _context(c, papers={"c1": "First reading."})
    scan.run(c)
    rows = {r["pair_id"]: r for r in scan.current(c)}
    assert not any(r["stale"] for r in rows.values())
    assert rows["Q001-P001"]["context_sha256"] == rows["Q001-P002"]["context_sha256"] != rows["Q002-P001"]["context_sha256"]
    kept = scan.archived(c, rows["Q001-P001"]["context_sha256"])
    assert (kept["paper_id"], kept["paper_entry"]) == ("c1", "First reading.")
    _context(c, papers={"c1": "Second reading."})
    assert {r["pair_id"] for r in scan.current(c) if r["stale"]} == {"Q001-P001", "Q001-P002"}
    scan.rescan(c, ["Q001-P001"])
    assert {r["pair_id"] for r in scan.current(c) if r["stale"]} == {"Q001-P002"}


def test_a_context_without_paper_entries_keeps_its_digests(tmp_path):
    c = numbered(tmp_path, q=(1,), p=(1,))
    _context(c)
    before = scan.for_pair(scan.context_of(c), "Q001-P001", "c1")["sha256"]
    _context(c, papers={"c9": "Another paper's entry."})
    assert scan.for_pair(scan.context_of(c), "Q001-P001", "c1")["sha256"] == before


def test_research_starts_from_the_paper_s_entry_too(tmp_path):
    from pathfinder import thread
    c = numbered(tmp_path, q=(1,), p=(1, 2))
    _context(c, papers={"c1": "Read in March."}, pairs={"Q001-P001": "Tried; refused."})
    scan.run(c)
    both = (thread.prepare(c, "Q001-P001") / "inputs" / thread.PAIR_CONTEXT).read_text()
    assert "Read in March." in both and "Tried; refused." in both and both.index("Read in March.") < both.index("Tried; refused.")
    alone = (thread.prepare(c, "Q001-P002") / "inputs" / thread.PAIR_CONTEXT).read_text()
    assert "Read in March." in alone and "Tried" not in alone


@pytest.mark.parametrize("papers", [["c1"], {"c1": ""}, {"c1": 3}])
def test_malformed_paper_entries_are_refused(tmp_path, papers):
    c = numbered(tmp_path, q=(1,), p=(1,))
    _context(c, papers=papers)
    with pytest.raises(ValueError, match="papers"):
        scan.run(c)


def test_an_entry_for_no_paper_of_the_corpus_is_refused(tmp_path):
    c = numbered(tmp_path, q=(1,), p=(1,))
    _context(c, papers={"Q001": "Keyed by the pair's label, not by the paper's id."})
    with pytest.raises(ValueError, match="Q001"):
        scan.run(c)


def test_a_scan_by_row_refuses_paper_entries(tmp_path):
    c = numbered(tmp_path, q=(1,), p=(1, 2), scan={"mode": "row"})
    _context(c, papers={"c1": "Read in March."})
    with pytest.raises(ValueError, match="scan by pair"):
        scan_rows.run(c)
