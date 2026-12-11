"""Pipeline calls on the Claude backend run without the operator's own configuration (statarb OBS-09,
11 December 2026). Each `claude -p` started with the user's hooks, plugins, skills and instruction files:
about 16,000 tokens a call that the campaign had not written, in a varying order, so that two scans of one
paper shared almost nothing in the cache, and every agent received orders meant for interactive sessions
together with the names of the operator's repositories. Codex already ran with --ignore-user-config. The
login is kept. `"claude": {"user_config": true}` restores the former command for a deployment that needs it."""
import pytest
from pathfinder import transport
from pathfinder.config import Campaign

ISOLATED = ["--safe-mode", "--strict-mcp-config", "--disable-slash-commands"]


def _campaign(tmp_path, **claude):
    return Campaign(root=tmp_path, backend="claude", model="m", scan_model="m", peer_search=True, seats=1, cut=1,
                    rounds=1, allowances={}, budget_usd=9, prices={}, scan_fulltext=None, raw={"claude": claude})


@pytest.mark.parametrize("tools, reads", [(False, False), (True, False), (True, True)])
def test_every_kind_of_call_leaves_the_user_s_configuration_out(tmp_path, tools, reads):
    cmd = transport._command(_campaign(tmp_path), "m", tools, True, tmp_path, reads)
    assert all(flag in cmd for flag in ISOLATED)
    assert "--bare" not in cmd                                    # that mode reads no login: subscription calls would fail


def test_the_switches_come_before_what_varies_from_call_to_call(tmp_path):
    cmd = transport._command(_campaign(tmp_path, effort="high"), "m", True, True, tmp_path)
    assert max(cmd.index(flag) for flag in ISOLATED) < cmd.index("--tools") < cmd.index("--effort")


def test_a_deployment_may_keep_the_user_s_configuration(tmp_path):
    cmd = transport._command(_campaign(tmp_path, user_config=True), "m", False, False, tmp_path)
    assert not any(flag in cmd for flag in ISOLATED)
