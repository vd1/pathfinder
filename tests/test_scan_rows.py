"""Scan by row: one call per focal item with its candidate partners in view, returning only the pairs worth
keeping. Kept pairs are ordinary scan rows marked "mode": "row"; the others are absent, and scan-rows.jsonl
says what each call was shown."""
import json
import pytest
from pathfinder import campaign_state, cli, scan, select, stub
from scancampaign import jsonl, numbered, scan_calls


def _row(tmp_path, stub_settings=None, **kw):
    kw["scan"] = {"mode": "row", **kw.pop("scan", {})}
    return numbered(tmp_path, stub=stub_settings or {}, **kw)


def _records(c):
    return jsonl(c.path("scan-rows.jsonl"))


def _edges(c):
    return jsonl(c.path("scan.jsonl"))


def test_a_row_is_one_call_for_a_focal_item_and_the_whole_other_side(tmp_path):
    c = _row(tmp_path)
    scan.run(c)
    assert len(scan_calls(c)) == 3                                        # one per Q item, not twelve
    records = _records(c)
    assert [r["row"] for r in records] == ["Q001#1", "Q002#1", "Q003#1"]
    first = records[0]
    assert first["focal"] == {"side": "Q", "n": 1, "id": "c1", "sha256": None}
    assert [p["n"] for p in first["partners"]] == [1, 2, 3, 4]            # in corpus order
    assert first["partners"][1] == {"side": "P", "n": 2, "id": "s2", "label": "P002", "pair_id": "Q001-P002", "sha256": None}
    assert first["chunk"] == {"index": 1, "of": 1} and first["row_digest"] is None and first["error"] is None
    assert {"cost", "seconds", "model", "at"} <= set(first)
    assert [k["pair_id"] for k in first["kept"]] == ["Q001-P001", "Q001-P002", "Q001-P003", "Q001-P004"]
    assert len(_edges(c)) == 12


def test_kept_pairs_are_ordinary_scan_rows_marked_as_scored_by_row(tmp_path):
    c = _row(tmp_path, {"scan_row_keep": ["P002"]})
    scan.run(c)
    edges = _edges(c)
    assert [e["pair_id"] for e in edges] == ["Q001-P002", "Q002-P002", "Q003-P002"]   # the others are absent, not zero
    e = edges[0]
    assert (e["q"], e["p"], e["mode"], e["row"]) == ("c1", "s2", "row", "Q001#1")
    assert e["feasibility"] == 50 and e["gain"] == 50 and e["connexion"] and e["error"] is None
    assert [r["pair_id"] for r in scan.current(c)] == [x["pair_id"] for x in edges]
    out = select.run(c, 100, False, None, None)
    assert out["n_selected"] == 3


def test_a_row_shows_only_the_declared_partners(tmp_path):
    c = _row(tmp_path, edges={"partners": {"1": [2, 4], "3": [1]}})
    scan.run(c)
    records = _records(c)
    assert [(r["row"], [p["n"] for p in r["partners"]]) for r in records] == [("Q001#1", [2, 4]), ("Q003#1", [1])]
    assert len(scan_calls(c)) == 2                                        # an item with no partner gets no call


def test_a_long_row_is_cut_into_chunks_the_same_way_every_time(tmp_path):
    c = _row(tmp_path, p=(1, 2, 3, 4, 5), q=(1,), scan={"row_max": 2})
    scan.run(c)
    assert [(r["row"], r["chunk"], [p["n"] for p in r["partners"]]) for r in _records(c)] == [
        ("Q001#1", {"index": 1, "of": 3}, [1, 2]), ("Q001#2", {"index": 2, "of": 3}, [3, 4]),
        ("Q001#3", {"index": 3, "of": 3}, [5])]
    assert len(scan_calls(c)) == 3 and len(_edges(c)) == 5


def test_a_row_too_large_for_the_prompt_budget_is_cut_by_size(tmp_path):
    c = _row(tmp_path, q=(1,), p=(1, 2, 3, 4), prompt_budgets={"scan": 100_000})
    rows = jsonl(c.path("P.jsonl"))
    for r in rows:
        r["abstract"] = "x" * 40_000
    c.path("P.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    scan.run(c)
    assert [[p["n"] for p in r["partners"]] for r in _records(c)] == [[1, 2], [3, 4]]
    assert all(r["error"] is None for r in _records(c))


def test_the_prompt_names_the_focal_item_and_each_partner_by_its_label(tmp_path, monkeypatch):
    c = _row(tmp_path, q=(7,), p=(3, 12))
    seen = []
    real = stub.reply
    monkeypatch.setattr(stub, "reply", lambda campaign, request: (seen.append(request), real(campaign, request))[1])
    scan.run(c)
    (request,) = seen
    assert request.actor == "row-judge" and not request.tools
    for text in ("Focal item Q007: C item 7", "Abstract of c7.", "### P003: S item 3", "### P012: S item 12", "Abstract of s12."):
        assert text in request.prompt


@pytest.mark.parametrize("bad, problem", [
    ({"edges": [{"partner": "P009", "feasibility": 50, "gain": 50}]}, "P009 was not shown"),
    ({"edges": [{"partner": "P001", "feasibility": 50, "gain": 50}, {"partner": "P001", "feasibility": 9, "gain": 9}]},
     "P001 is listed more than once"),
    ({"edges": [{"partner": "P001", "feasibility": 150, "gain": 50}]}, "150"),
    ({"kept": []}, "missing edges"),
])
def test_a_reply_that_breaks_the_row_contract_keeps_nothing_and_the_row_is_asked_again(tmp_path, monkeypatch, bad, problem):
    c = _row(tmp_path, q=(1,))
    real = stub.reply
    monkeypatch.setattr(stub, "reply", lambda campaign, request: json.dumps(bad))
    scan.run(c)
    (record,) = _records(c)
    assert problem in record["error"] and record["kept"] == [] and _edges(c) == []
    monkeypatch.setattr(stub, "reply", real)
    scan.run(c)                                                           # the failed row is not done
    assert _records(c)[-1]["error"] is None and len(_edges(c)) == 4


def test_a_finished_row_is_not_asked_again(tmp_path):
    c = _row(tmp_path)
    scan.run(c)
    calls = len(scan_calls(c))
    scan.run(c)
    assert len(scan_calls(c)) == calls and len(_records(c)) == 3
    assert scan.progress(c) == {"unit": "rows", "done": 3, "total": 3}


def test_a_stop_leaves_the_remaining_rows_for_the_next_run(tmp_path):
    c = _row(tmp_path, seats=1)
    scan.run(c, stop=lambda: len(_records(c)) >= 1)
    assert len(_records(c)) == 1 and scan.progress(c) == {"unit": "rows", "done": 1, "total": 3}
    with pytest.raises(SystemExit, match="1 of 3 rows"):
        select.run(c, 100, False, None, None)
    scan.run(c)
    assert [r["row"] for r in _records(c)] == ["Q001#1", "Q002#1", "Q003#1"]


def test_a_changed_edge_list_asks_again_only_the_rows_it_changed(tmp_path):
    c = _row(tmp_path, edges={"partners": {"1": [2, 4], "3": [1]}})
    scan.run(c)
    c.path("scan-edges.json").write_text(json.dumps({"partners": {"1": [2, 4], "3": [1, 2], "2": [3]}}))
    scan.run(c)
    assert [(r["row"], [p["n"] for p in r["partners"]]) for r in _records(c)[2:]] == [("Q002#1", [3]), ("Q003#1", [1, 2])]
    assert len(scan_calls(c)) == 4


def test_in_one_corpus_every_item_is_a_focal_item_and_either_row_can_keep_a_pair(tmp_path):
    c = _row(tmp_path, {"scan_row_keep": ["P001"]}, q=(1, 2, 3), same=True)
    scan.run(c)
    records = _records(c)
    assert [(r["row"], [p["n"] for p in r["partners"]]) for r in records] == [
        ("Q001#1", [2, 3]), ("Q002#1", [1, 3]), ("Q003#1", [1, 2])]
    assert records[1]["partners"][0]["pair_id"] == "Q001-P002"            # the lower number on the Q side
    assert sorted(e["pair_id"] for e in _edges(c)) == ["Q001-P002", "Q001-P003"]   # kept from the other end
    assert all((e["q"], e["p"][0]) == ("c1", "c") for e in _edges(c))


def test_one_corpus_rows_follow_a_declared_edge_list(tmp_path):
    c = _row(tmp_path, q=(1, 2, 3, 4), same=True, edges={"pairs": ["Q001-P003", "Q002-P003"]})
    scan.run(c)
    assert [(r["row"], [p["n"] for p in r["partners"]]) for r in _records(c)] == [
        ("Q001#1", [3]), ("Q002#1", [3]), ("Q003#1", [1, 2])]


def test_a_deployments_fields_and_check_apply_to_each_kept_pair(tmp_path):
    c = _row(tmp_path, q=(1,), p=(1, 2), scan_contract={"name": "review", "fields": {"kind": {"enum": ["supports", "contradicts"]}},
                                                        "check": "rowcheck:check"},
             extensions={"path": "deploy"}, stub_settings={"scan_row_extra": {"kind": "supports"}})
    (tmp_path / "deploy").mkdir()
    (tmp_path / "deploy" / "rowcheck.py").write_text(
        "def check(campaign, value, context):\n    if value['extra']['kind'] != 'supports':\n        raise ValueError('wrong kind')\n")
    scan.run(c)
    assert [e["extra"] for e in _edges(c)] == [{"kind": "supports"}] * 2 and _edges(c)[0]["contract"]["name"] == "review"


def test_rescanning_named_pairs_is_refused_in_row_mode(tmp_path):
    c = _row(tmp_path)
    (tmp_path / "scan-context.json").write_text(json.dumps({"revision": "r1", "text": "state"}))
    with pytest.raises(ValueError, match="row"):
        scan.rescan(c, ["Q001-P001"])


def test_kept_pairs_carry_the_state_of_play_they_were_scored_against(tmp_path):
    c = _row(tmp_path, q=(1,), p=(1, 2))
    (tmp_path / "scan-context.json").write_text(json.dumps({"revision": "r1", "text": "the state", "pairs": {"Q001-P002": "known"}}))
    scan.run(c)
    a, b = scan.current(c)
    assert a["revision"] == "r1" and a["context_sha256"] != b["context_sha256"] and not a["stale"] and not b["stale"]


def test_the_state_document_counts_rows(tmp_path):
    c = _row(tmp_path, {"scan_row_keep": ["P002"]})
    scan.run(c)
    summary = campaign_state.build(c)["scan"]
    assert (summary["unit"], summary["done"], summary["total"], summary["kept"]) == ("rows", 3, 3, 3)
    pair = numbered(tmp_path / "pair")
    scan.run(pair)
    assert "unit" not in campaign_state.build(pair)["scan"]


@pytest.mark.parametrize("settings", [{"mode": "column"}, {"mode": "row", "row_max": 0}, {"mode": "row", "row_max": "many"}])
def test_malformed_scan_settings_fail_when_the_campaign_loads(tmp_path, settings):
    with pytest.raises(ValueError, match="scan"):
        numbered(tmp_path, scan=settings)


def test_the_scan_command_runs_rows(tmp_path, capsys):
    c = _row(tmp_path)
    cli.main(["--root", str(c.root), "scan"])
    assert len(_records(c)) == 3 and "Q001#1" in capsys.readouterr().out


def test_a_pair_kept_by_a_row_goes_on_to_research_like_any_other(tmp_path):
    from pathfinder import edit, research
    c = _row(tmp_path, {"scan_row_keep": ["P002"]}, edges={"partners": {"1": [2, 4], "3": [2]}})
    scan.run(c)
    out = select.run(c, 100, False, None, None)
    assert [p["pair_id"] for p in out["pairs"]] == ["Q001-P002", "Q003-P002"]
    assert research.run_thread(c, "Q003-P002") == "DRAFT" and edit.run(c, "Q003-P002") == "done"
    assert json.loads((c.thread_dir("Q003-P002") / "inputs" / "Q.json").read_text())["id"] == "c3"
