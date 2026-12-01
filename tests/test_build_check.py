"""The build stage's gate material: the candidate's hash over the files a deployment declares, and the record of
its check's results (plans/2026-12-01-build-stage.md)."""
import json, sys
import pytest
from pathfinder import build
from stubcampaign import make

PASS = "def check(campaign, unit, product):\n    return {'passed': True, 'summary': 'ok', 'inputs': {'window': '2026-11'}}\n"


def _campaign(tmp_path, body=PASS, product=("rule.py", "feeds/*.json"), **section):
    c = make(tmp_path, extensions={"path": "deploy", "build_check": "check_mod:check"},
             build={"product": list(product), **section})
    (tmp_path / "deploy").mkdir(exist_ok=True)
    (tmp_path / "deploy" / "check_mod.py").write_text(body)
    sys.modules.pop("check_mod", None)
    return c


def _product(c, **files):
    d = build.product_dir(c, "Q1P1"); d.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        f = d / name.replace("__", "/"); f.parent.mkdir(parents=True, exist_ok=True); f.write_text(text)
    return d


def _records(c):
    return [json.loads(line) for line in (c.thread_dir("Q1P1") / "build" / "checks.jsonl").read_text().splitlines()]


def test_the_stage_is_off_without_a_build_section_or_without_a_check(tmp_path):
    assert build.enabled(make(tmp_path / "a")) is False
    assert build.enabled(make(tmp_path / "b", build={"product": ["rule.py"]})) is False
    assert build.enabled(_campaign(tmp_path / "c")) is True


def test_the_hash_covers_the_declared_files_and_nothing_else(tmp_path):
    c = _campaign(tmp_path)
    d = _product(c, **{"rule.py": "x = 1", "feeds__a.json": "[]"})
    first = build.candidate(c, "Q1P1")
    (d / "notes.txt").write_text("scratch")                # not declared: the candidate is the same
    assert build.candidate(c, "Q1P1") == first
    (d / "feeds" / "a.json").write_text('["BTC"]')         # a declared feed list changed: another candidate
    assert build.candidate(c, "Q1P1") != first
    (d / "feeds" / "a.json").write_text("[]")
    assert build.candidate(c, "Q1P1") == first
    (d / "feeds" / "b.json").write_text("[]")              # one more file under a declared pattern
    assert build.candidate(c, "Q1P1") != first


def test_a_candidate_with_a_declared_file_missing_has_no_hash_and_is_not_checked(tmp_path):
    c = _campaign(tmp_path)
    _product(c, **{"rule.py": "x = 1"})                    # no feed list
    assert build.candidate(c, "Q1P1") is None
    with pytest.raises(build.Incomplete) as incomplete:
        build.run_check(c, "Q1P1", 1)
    assert "feeds/*.json" in str(incomplete.value)
    assert not (c.thread_dir("Q1P1") / "build" / "checks.jsonl").exists()


@pytest.mark.parametrize("declared", ["../status.json", "/etc/hosts", ""])
def test_a_declared_file_outside_the_product_folder_is_refused(tmp_path, declared):
    c = _campaign(tmp_path, product=(declared,))
    _product(c, **{"rule.py": "x = 1"})
    with pytest.raises(ValueError):
        build.candidate(c, "Q1P1")


def test_a_check_result_is_recorded_against_the_candidate_it_ran_on(tmp_path):
    c = _campaign(tmp_path)
    _product(c, **{"rule.py": "x = 1", "feeds__a.json": "[]"})
    result = build.run_check(c, "Q1P1", 2)
    (row,) = _records(c)
    assert row == result
    assert row["candidate_sha256"] == build.candidate(c, "Q1P1") and row["round"] == 2
    assert row["passed"] is True and row["final"] is False
    assert row["summary"] == "ok" and row["inputs"] == {"window": "2026-11"} and row["at"].endswith("Z")


def test_the_latest_result_for_a_hash_is_the_one_that_counts(tmp_path):
    c = _campaign(tmp_path, "import json\n"
                            "def check(campaign, unit, product):\n"
                            "    return {'passed': json.loads((product / 'feeds' / 'a.json').read_text()) == [],\n"
                            "            'summary': 'feeds', 'inputs': {}}\n")
    d = _product(c, **{"rule.py": "x = 1", "feeds__a.json": "[]"})
    good = build.candidate(c, "Q1P1")
    assert build.run_check(c, "Q1P1", 1)["passed"] is True
    (d / "feeds" / "a.json").write_text('["BNotebook"]')
    bad = build.candidate(c, "Q1P1")
    assert build.run_check(c, "Q1P1", 2)["passed"] is False
    assert build.latest(c, "Q1P1", good)["passed"] is True and build.latest(c, "Q1P1", bad)["passed"] is False
    assert build.latest(c, "Q1P1", "0" * 64) is None
    # the same candidate checked again later, against live data that moved: the later result replaces the earlier
    (c.root / "deploy" / "check_mod.py").write_text("def check(campaign, unit, product):\n    return {'passed': True, 'summary': 'now fine'}\n")
    sys.modules.pop("check_mod", None)
    build.run_check(c, "Q1P1", 3)
    assert build.latest(c, "Q1P1", bad)["passed"] is True and build.latest(c, "Q1P1", bad)["round"] == 3


def test_final_marks_a_failure_only(tmp_path):
    c = _campaign(tmp_path, "def check(campaign, unit, product):\n    return {'passed': False, 'final': True, 'summary': 'lost 3%'}\n")
    _product(c, **{"rule.py": "x = 1", "feeds__a.json": "[]"})
    assert build.run_check(c, "Q1P1", 1)["final"] is True
    c = _campaign(tmp_path, "def check(campaign, unit, product):\n    return {'passed': True, 'final': True, 'summary': 'won'}\n")
    assert build.run_check(c, "Q1P1", 1)["final"] is False       # a pass always goes on to the verifier


def test_a_check_that_raises_is_an_operational_failure_and_records_no_result(tmp_path):
    c = _campaign(tmp_path, "def check(campaign, unit, product):\n    raise RuntimeError('HTTP 500 from the feed host')\n")
    _product(c, **{"rule.py": "x = 1", "feeds__a.json": "[]"})
    with pytest.raises(build.CheckFailed) as failed:
        build.run_check(c, "Q1P1", 1)
    assert "HTTP 500" in str(failed.value)
    assert not (c.thread_dir("Q1P1") / "build" / "checks.jsonl").exists()


@pytest.mark.parametrize("returned", ["None", "{'summary': 'no verdict'}", "{'passed': 'yes', 'summary': 's'}",
                                      "{'passed': True}", "{'passed': True, 'summary': 's', 'inputs': [1]}"])
def test_a_result_that_breaks_the_contract_is_an_operational_failure(tmp_path, returned):
    c = _campaign(tmp_path, f"def check(campaign, unit, product):\n    return {returned}\n")
    _product(c, **{"rule.py": "x = 1", "feeds__a.json": "[]"})
    with pytest.raises(build.CheckFailed):
        build.run_check(c, "Q1P1", 1)
    assert not (c.thread_dir("Q1P1") / "build" / "checks.jsonl").exists()


def test_a_check_that_changes_the_candidate_is_an_operational_failure(tmp_path):
    c = _campaign(tmp_path, "def check(campaign, unit, product):\n"
                            "    (product / 'rule.py').write_text('x = 2')\n"
                            "    return {'passed': True, 'summary': 'ok'}\n")
    _product(c, **{"rule.py": "x = 1", "feeds__a.json": "[]"})
    with pytest.raises(build.CheckFailed) as failed:
        build.run_check(c, "Q1P1", 1)
    assert "changed the candidate" in str(failed.value)


def test_details_must_stay_inside_the_stage_folder(tmp_path):
    c = _campaign(tmp_path, "def check(campaign, unit, product):\n"
                            "    (product.parent / 'check-1.log').write_text('61 feeds, 1 failed')\n"
                            "    return {'passed': False, 'summary': 'one feed failed', 'details': 'check-1.log'}\n")
    _product(c, **{"rule.py": "x = 1", "feeds__a.json": "[]"})
    assert build.run_check(c, "Q1P1", 1)["details"] == "check-1.log"
    c = _campaign(tmp_path, "def check(campaign, unit, product):\n    return {'passed': False, 'summary': 's', 'details': '../status.json'}\n")
    with pytest.raises(build.CheckFailed):
        build.run_check(c, "Q1P1", 1)


def test_each_check_is_an_event(tmp_path):
    c = _campaign(tmp_path)
    _product(c, **{"rule.py": "x = 1", "feeds__a.json": "[]"})
    build.run_check(c, "Q1P1", 1)
    rows = [json.loads(line) for line in c.path("events.jsonl").read_text().splitlines()]
    (event,) = [r for r in rows if r["kind"] == "build_check"]
    assert event["unit"] == "Q1P1" and event["passed"] is True and event["final"] is False
    assert event["candidate_sha256"] == build.candidate(c, "Q1P1")
