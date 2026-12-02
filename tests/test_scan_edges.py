"""A declared edge list replaces the full product of the two corpora as the scan's candidate pairs."""
import json
import pytest
from pathfinder import provenance, scan, select
from scancampaign import jsonl, numbered, scan_calls


def _ids(c):
    return [r["pair_id"] for r in jsonl(c.path("scan.jsonl"))]


def test_a_by_pair_scan_covers_the_declared_pairs_only(tmp_path):
    c = numbered(tmp_path, edges={"pairs": ["Q003-P001", "Q001-P004", "Q001-P002"]})
    assert scan.expected(c) == 3
    scan.run(c)
    assert _ids(c) == ["Q001-P002", "Q001-P004", "Q003-P001"]            # in corpus order, whatever the file's
    assert len(scan_calls(c)) == 3
    row = jsonl(c.path("scan.jsonl"))[0]
    assert (row["q"], row["p"], row["feasibility"]) == ("c1", "s2", 50) and "mode" not in row


def test_partners_per_item_declare_the_same_list(tmp_path):
    c = numbered(tmp_path, edges={"partners": {"1": [2, 4], "3": [1]}})
    assert [pid for pid, _, _ in scan.pairs(c)] == ["Q001-P002", "Q001-P004", "Q003-P001"]


def test_without_an_edge_list_the_scan_is_the_full_product(tmp_path):
    c = numbered(tmp_path)
    assert scan.expected(c) == 12


def test_a_pair_added_to_the_list_is_the_only_one_scanned_next(tmp_path):
    c = numbered(tmp_path, edges={"pairs": ["Q001-P002"]})
    scan.run(c)
    c.path("scan-edges.json").write_text(json.dumps({"pairs": ["Q001-P002", "Q002-P003"]}))
    scan.run(c)
    assert _ids(c) == ["Q001-P002", "Q002-P003"] and len(scan_calls(c)) == 2


def test_selection_takes_a_scan_of_the_declared_pairs_as_complete(tmp_path):
    c = numbered(tmp_path, edges={"pairs": ["Q001-P002", "Q002-P003"]})
    scan.run(c)
    out = select.run(c, 100, False, None, None)
    assert out["n_scored"] == 2 and [p["pair_id"] for p in out["pairs"]] == ["Q001-P002", "Q002-P003"]


def test_a_pair_outside_the_list_is_not_a_pair_of_the_campaign(tmp_path):
    c = numbered(tmp_path, edges={"pairs": ["Q001-P002"]})
    (tmp_path / "scan-context.json").write_text(json.dumps({"revision": "r1", "text": "state"}))
    with pytest.raises(ValueError, match="not pairs of this campaign"):
        scan.rescan(c, ["Q002-P002"])


@pytest.mark.parametrize("edges, message", [
    ({"pairs": ["Q009-P001"]}, "Q009"),                                   # no such item
    ({"pairs": ["Q001-P009"]}, "P009"),
    ({"pairs": ["Q001-P002", "Q1P2"]}, "more than once"),                 # the same pair, written two ways
    ({"pairs": ["first-second"]}, "not a pair id"),
    ({"pairs": []}, "declares no pair"),
    ({"pairs": ["Q001-P002"], "partners": {"1": [2]}}, "exactly one of"),
    ({"partners": {"one": [2]}}, "item numbers"),
    ({"partners": {"1": [2, 2]}}, "more than once"),
    ({"edges": ["Q001-P002"]}, "exactly one of"),
    (["Q001-P002"], "exactly one of"),
])
def test_a_malformed_edge_list_is_refused_before_any_call(tmp_path, edges, message):
    c = numbered(tmp_path, edges=edges)
    with pytest.raises(ValueError, match=message):
        scan.run(c)
    assert scan_calls(c) == []


def test_a_named_edge_list_that_is_missing_is_refused(tmp_path):
    c = numbered(tmp_path, edges={"pairs": ["Q001-P002"]})
    c.path("scan-edges.json").unlink()
    with pytest.raises(ValueError, match="cannot be read"):
        scan.pairs(c)


def test_an_edge_list_needs_permanent_numbers_on_every_item(tmp_path):
    c = numbered(tmp_path, edges={"pairs": ["Q001-P002"]})
    rows = jsonl(c.path("P.jsonl"))
    rows[1].pop("n")
    c.path("P.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    with pytest.raises(ValueError, match="permanent number"):
        scan.pairs(c)
    rows[1]["n"] = 1                                                      # a number used twice
    c.path("P.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    with pytest.raises(ValueError, match="P.jsonl.*twice"):
        scan.pairs(c)


@pytest.mark.parametrize("setting", ["../edges.json", "/etc/edges.json", 3])
def test_the_edge_list_is_a_file_inside_the_campaign(tmp_path, setting):
    with pytest.raises(ValueError, match="edges"):
        numbered(tmp_path, scan={"edges": setting})


def test_in_one_corpus_an_edge_is_one_unordered_pair(tmp_path):
    c = numbered(tmp_path, q=(1, 2, 3, 4), same=True, edges={"pairs": ["Q003-P001", "Q002-P004"]})
    assert [pid for pid, _, _ in scan.pairs(c)] == ["Q001-P003", "Q002-P004"]     # the lower number on the Q side
    both = numbered(tmp_path / "b", q=(1, 2, 3), same=True, edges={"partners": {"1": [3], "3": [1]}})
    assert [pid for pid, _, _ in scan.pairs(both)] == ["Q001-P003"]               # named from both ends: once
    selfed = numbered(tmp_path / "s", q=(1, 2), same=True, edges={"pairs": ["Q002-P002"]})
    with pytest.raises(ValueError, match="with itself"):
        scan.pairs(selfed)


def test_the_edge_list_is_part_of_what_a_run_is_compared_on(tmp_path):
    c = numbered(tmp_path, edges={"pairs": ["Q001-P002"]})
    first = provenance.components(provenance.record(c, "r1"))
    c.path("scan-edges.json").write_text(json.dumps({"pairs": ["Q001-P002", "Q002-P003"]}))
    second = provenance.components(provenance.record(c, "r2"))
    assert first["corpus"]["edges"] != second["corpus"]["edges"]
    plain = numbered(tmp_path / "plain")
    assert set(provenance.components(provenance.record(plain, "r1"))["corpus"]) == {"Q", "P"}
