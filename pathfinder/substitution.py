"""A change of model when a subscription's usage runs out (statarb OBS-10, December 2026).

    "routes": {"peer": {"backend": "codex", "model": "gpt-6.3-astra", "effort": "high",
                        "substitutes": [{"backend": "claude", "model": "claude-fable-5-2", "effort": "high"}]}},
    "limits": {"switch_at": 0.9, "when_none": "end"}

A route's substitutes are tried in order. Before each call the engine takes the first model of the route that
is not at a usage limit (a pause of pathfinder.exhaustion) and, when "switch_at" is set, has not used that
share of its window (the share its last call's stream reported); when every model without a limit is past the
level, the first of them. The choice is made between two calls, never inside one: a call that meets the limit
is run again on the next model, and its failed receipt stays. Once a model's reset time has passed its pause
and its share are forgotten, so the next call takes it again. A stage whose route declares no substitute keeps
its model (scan scores of two models are not on one scale).

When no model of the route can serve a call: with "when_none": "wait" (the default, the engine's behaviour
before this module) the call waits in admission for the model that resets first, and a limit met with no
substitute left stops the campaign; with "end" the call is refused at once (admission.LimitReached, a stop of
the unit, not a failure), no stop marker is written, and the command ends with cli.LIMIT_STATUS and the reset
time, so the next command after the reset resumes by itself.

Independence is checked when the campaign is loaded: a substitute of a verifying stage may not be a model its
writers can run on, nor a writer's substitute the verifier's own model."""
from __future__ import annotations
import copy, threading

MODES = ("wait", "end")
CHECKS = {"verify": ("peer", "consolidate"), "build_verify": ("build", "build_brief")}     # checker: the stages it checks
_ended: dict = {}
_lock = threading.Lock()


def settings(campaign) -> dict:
    block = (getattr(campaign, "raw", None) or {}).get("limits") or {}
    return {"switch_at": block.get("switch_at"), "when_none": block.get("when_none", "wait")}


def declared(campaign) -> bool:
    raw = getattr(campaign, "raw", None) or {}
    return bool(raw.get("limits")) or any(isinstance(r, dict) and r.get("substitutes") for r in (raw.get("routes") or {}).values())


def validate(raw: dict) -> None:
    block = raw.get("limits")
    if block is not None:
        if not isinstance(block, dict):
            raise ValueError(f"limits must be an object with switch_at and when_none, got {block!r}")
        if set(block) - {"switch_at", "when_none"}:
            raise ValueError(f"limits has unknown keys {sorted(set(block) - {'switch_at', 'when_none'})}")
        level = block.get("switch_at")
        if level is not None and (isinstance(level, bool) or not isinstance(level, (int, float)) or not 0 < level <= 1):
            raise ValueError(f"limits.switch_at must be a share of the window above 0 and at most 1, got {level!r}")
        if block.get("when_none", "wait") not in MODES:
            raise ValueError(f"limits.when_none must be one of {', '.join(MODES)}, got {block['when_none']!r}")
    for checker, writers in CHECKS.items():
        own, spare = _models(raw, checker)
        for writer in writers:
            theirs, their_spare = _models(raw, writer)
            clash = (spare & (theirs | their_spare)) | (their_spare & own)
            if clash:
                raise ValueError(f"routes: independence: {checker} and {writer} could both run on {sorted(clash)[0]!r} "
                                 f"through a substitute; a verifier never checks its own model's work")


def _models(raw: dict, stage: str) -> tuple[set, set]:
    """(the models a stage's routes name first, the models of their substitutes); a stage with no route of its
    own follows the one it inherits from, and a route that names no model runs on the campaign's."""
    from .routing import INHERITS
    routes = {k: r for k, r in (raw.get("routes") or {}).items() if isinstance(r, dict)}
    mine = [r for k, r in routes.items() if k.partition("/")[0] == stage]
    if stage not in routes and stage in INHERITS:
        mine += [r for k, r in routes.items() if k.partition("/")[0] == INHERITS[stage]]
    first = {r.get("model") or raw.get("model") for r in mine} or {raw.get("model")}
    return first, {s["model"] for r in mine for s in (r.get("substitutes") or ())}


def candidates(campaign, request) -> list:
    """The (campaign, request) pairs a call may run on: its route first, then the route's substitutes."""
    from . import routing
    routed, req = routing.apply(campaign, request)
    found = routing.resolve(campaign, request.stage, request.actor)
    first = {"backend": routed.backend, "model": req.model}
    out = [(routed, req)]
    for sub in ((found[1].get("substitutes") or ()) if found else ()):
        out.append(routing.over(routed, req, sub, {"key": found[0], "substituted_for": first}))
    return out


def _key(option) -> tuple:
    return option[0].backend, option[1].model


def _state(option) -> tuple:
    from . import exhaustion
    return exhaustion.active(*_key(option)), exhaustion.usage(*_key(option))


def choose(options: list, conf: dict, failed: set):
    """(index, why) of the model the next call runs on, or None when every one is at its limit. `why` is None
    for the route's first model, else {reason: "limit" or "share", share, reset_at} of the first model."""
    states = [_state(o) for o in options]
    free = [i for i, o in enumerate(options) if not states[i][0] and _key(o) not in failed]
    if not free:
        return None
    level = conf["switch_at"]
    below = [i for i in free if not (level and states[i][1] and states[i][1]["share"] >= level)]
    pick = (below or free)[0]
    if pick == 0:
        return 0, None
    pause, used = states[0]
    limited = bool(pause) or _key(options[0]) in failed
    return pick, {"reason": "limit" if limited else "share", "share": (used or {}).get("share"),
                  "reset_at": (pause or {}).get("until") or (used or {}).get("reset_at")}


def _soonest(options: list, failed: set = frozenset()):
    """(option, its pause) of the model whose limit resets first; a model with no pause on record comes last."""
    from . import exhaustion
    ranked = sorted(((exhaustion.active(*_key(o)) or {}).get("until") or "9", i) for i, o in enumerate(options)
                    if _key(o) not in failed)
    if not ranked:
        return None, None
    option = options[ranked[0][1]]
    return option, exhaustion.active(*_key(option))


def ended(campaign=None) -> dict | None:
    """The limit that last ended a call of this process without waiting, in this campaign or, with none given,
    in any: {until, backend, model, stage, reason}."""
    with _lock:
        if campaign is not None:
            return _ended.get(str(campaign.root))
        return next(reversed(_ended.values()), None)


def reset(campaign=None) -> None:
    """Forget it: a new command, or a new run of one campaign, starts with no limit met."""
    with _lock:
        _ended.clear() if campaign is None else _ended.pop(str(campaign.root), None)


def _end(campaign, request, options, receipt: bool):
    from . import admission, events
    option, pause = _soonest(options)
    until = (pause or {}).get("until")
    names = ", ".join("/".join(_key(o)) for o in options)
    reason = (f"usage limit: no model of the route for {request.stage} can serve the call"
              f" until {until or 'a time the provider did not give'} ({names}); the call ended without waiting")
    with _lock:
        _ended.pop(str(campaign.root), None)
        _ended[str(campaign.root)] = {"until": until, "backend": option[0].backend, "model": option[1].model,
                                      "stage": request.stage, "reason": reason}
    events.emit(campaign, "limit_ended_call", unit=request.thread, stage=request.stage, actor=request.actor,
                reason=reason, until=until)
    if receipt:
        admission._refuse(options[0][0], request.thread, request.stage, request.actor, options[0][1].model, reason,
                          error=admission.LimitReached)
    raise admission.LimitReached(reason)


def run(campaign, request):
    """transport.execute for a campaign that declares substitutes or limits."""
    from . import admission, events, transport
    conf, failed, last, started = settings(campaign), set(), None, False
    while True:
        options = candidates(campaign, request)
        found = choose(options, conf, failed)
        if found is None:
            if conf["when_none"] == "end":
                _end(campaign, request, options, receipt=not started)
            option, _ = _soonest(options, failed)          # wait, as before: admission holds the call until the reset
            if option is None:
                return last
            index, why = options.index(option), None
        else:
            index, why = found
        routed, req = options[index]
        if why is not None:
            routed = copy.copy(routed)
            routed.route = {**routed.route, "substitution": why}
            first = routed.route["substituted_for"]
            events.emit(campaign, "model_substituted", unit=request.thread, stage=request.stage, actor=request.actor,
                        model=req.model, backend=routed.backend, substituted_for=f"{first['backend']}/{first['model']}", **why)
        try:
            result = transport._run(routed, req)
        except admission.LimitReached:                     # another process recorded the limit since the choice
            failed.add(_key((routed, req))); started = True
            continue
        started = True
        if (result.get("failure") or {}).get("class") == "quota" and result.get("outcome") != "refused":
            failed.add(_key((routed, req))); last = result
            continue                                       # the limit itself: the same call, on the next model
        return result


def keeps_running(campaign, stage: str, actor: str | None, model: str | None) -> bool:
    """After a usage limit on (campaign.backend, model): True when the campaign must not be stopped for it, since
    calls end without waiting, or another model of the route has no limit on record."""
    from . import exhaustion, routing
    if not declared(campaign):
        return False
    if settings(campaign)["when_none"] == "end":
        return True
    found = routing.resolve(campaign, stage, actor)
    members = [(s["backend"], s["model"]) for s in ((found[1].get("substitutes") or ()) if found else ())]
    first = (getattr(campaign, "route", None) or {}).get("substituted_for")
    if first:
        members.append((first["backend"], first["model"]))
    if campaign.backend == "stub":                         # a stub campaign's routes stay on the stub
        members = [("stub", m) for _, m in members]
    return any(member != (campaign.backend, model) and not exhaustion.active(*member) for member in members)
