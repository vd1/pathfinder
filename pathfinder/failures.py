"""Failure classes for model calls, from the transport outcome and the error parsed out of the
provider's structured events (turn.failed, error, result with is_error). Never from the stderr of a
running agent or its message text: those carry tool output and research prose, which mention
capacity, authentication and limits for reasons of their own.

scope says how far a failure reaches: "call" (retrying later may work), "pair" (this pair's content is
the problem) or "campaign" (every further call will fail the same way until something outside the
engine changes: a usage limit resets, a key is replaced, a CLI is repaired)."""
from __future__ import annotations
import re
from dataclasses import dataclass

SCOPES = {
    "quota": ("campaign", False), "auth": ("campaign", False), "launch": ("call", True),
    "refusal": ("pair", False), "input_too_large": ("call", False),
    "rate": ("call", True), "no_session": ("call", True), "timeout": ("call", True),
    "server": ("call", True),          # the provider dropped the reply on its side and asks for the request again
    "undiagnosed": ("call", False),
    "contract": ("call", False),       # a readable reply that still breaks its declared schema after one repair turn
}
CLASSES = tuple(SCOPES)
TRANSPORT_CLASSES = tuple(c for c in CLASSES if c != "contract")   # contract comes from reading a reply, not from a call

RULES = (
    ("quota", re.compile(r"usage limit|session limit|hit your (?:[\w.\-]+ ){0,3}limit|usage_limit_reached|insufficient_quota|"
                         r"quota exceeded|credit balance", re.I)),
    ("auth", re.compile(r"\b401\b|unauthori[sz]ed|incorrect api key|invalid api key|authentication failed|missing environment variable", re.I)),
    ("input_too_large", re.compile(r"input_too_large|input too large|exceeds the maximum length|context length|prompt is too long", re.I)),
    ("rate", re.compile(r"\b429\b|rate limit|too many requests|at capacity|overloaded|\b503\b|service unavailable", re.I)),
    ("refusal", re.compile(r"flagged for possible|safeguards flagged|content filter|usage polic", re.I)),
    ("server", re.compile(r"stream disconnected before completion|error occurred while processing your request|"
                          r"internal server error|bad gateway|gateway timeout", re.I)),
    ("timeout", re.compile(r"\brequest timed out\b|\brequest timeout\b", re.I)),
)
OVERSIZE = RULES[2][1]
LAUNCH_REPEAT = 3                 # consecutive launch failures that make a launch problem campaign-wide
RESET = re.compile(r"try again at ([^\n]+?)\.?\s*$|resets? (?:at )?([0-9][^\n,.]*)", re.I | re.M)
OUTCOMES = {"launch failed": "launch", "no session": "no_session", "timeout": "timeout"}
LIMIT_OF = re.compile(r"hit your ([\w.\-]+) limit", re.I)


def limited_model(error: str | None, model: str | None) -> str | None:
    """The call's model when the limit message names it ("You've hit your Fable limit" on claude-fable-5-2):
    the limit is that model's, and other models of the provider go on. None for a limit on the subscription
    ("usage limit", "weekly limit") or on a model other than the call's."""
    found = LIMIT_OF.search(error or "")
    if not found or not model:
        return None
    return model if found.group(1).lower() in re.split(r"[^a-z0-9.]+", model.lower()) else None


@dataclass(frozen=True)
class Failure:
    cls: str
    scope: str
    retry: bool
    reset_at: str | None = None

    def record(self) -> dict:
        return {"class": self.cls, "scope": self.scope, "retry": self.retry, "reset_at": self.reset_at}


def classify(outcome: str | None, error: str | None, extra_rules=(), provider=None) -> Failure | None:
    """The failure a receipt records, or None for a completed call or an ordinary admission refusal.
    extra_rules, a deployment's (class, compiled pattern) pairs, are tried before the built-in rules."""
    for name, _ in extra_rules:
        if name not in TRANSPORT_CLASSES:
            raise ValueError(f"unknown failure class {name!r}; expected one of {', '.join(TRANSPORT_CLASSES)}")
    message = error or ""
    if outcome in (None, "completed") and not message:
        return None
    # Provider metadata takes precedence over a generic HTTP/message fallback.
    if isinstance(provider, dict) and provider and outcome not in (None, "completed", "refused"):
        from .provider_evidence import QUOTA_CODES
        code, status = provider.get("code"), provider.get("status")
        code = code if isinstance(code, str) else None
        status = status if type(status) is int else None
        cls = ("quota" if code in QUOTA_CODES else "auth" if status in (401, 403)
               else "rate" if code in ("server_is_overloaded", "slow_down", "rate_limit_exceeded")
               else "rate" if status in (429, 503) else "server" if status in (500, 502, 504) else None)
        if cls:
            scope, retry = SCOPES[cls]
            return Failure(cls, scope, retry)
    rules = (*extra_rules, *RULES)
    if outcome == "refused":
        if not OVERSIZE.search(message):
            return None
        cls = "input_too_large"
    elif outcome == "launch failed" and message.startswith("launch failed:"):
        return Failure("launch", "campaign", False)       # the executable itself could not be started
    elif outcome == "launch failed":
        cls = next((name for name, pattern in rules if pattern.search(message)), "launch")
    elif outcome in OUTCOMES:
        cls = OUTCOMES[outcome]
    else:
        cls = next((name for name, pattern in rules if pattern.search(message)), "undiagnosed")
    scope, retry = SCOPES[cls]
    reset = None
    if cls == "quota":
        match = RESET.search(message)
        reset = (match.group(1) or match.group(2)).strip() if match else None
    return Failure(cls, scope, retry, reset)


def rules_for(campaign) -> tuple:
    """A deployment's own failure rules, compiled and checked, or () when the campaign names none."""
    from . import extensions
    spec = extensions.load(campaign, "failure_rules")
    if spec is None:
        return ()
    compiled = tuple((name, re.compile(pattern, re.I)) for name, pattern in spec)
    for name, _ in compiled:
        if name not in TRANSPORT_CLASSES:
            raise ValueError(f"unknown failure class {name!r} in failure_rules; expected one of {', '.join(TRANSPORT_CLASSES)}")
    return compiled


def stop_for(campaign, failure: Failure | None, error: str | None):
    """A campaign-scoped failure stops the campaign and, under a coordinator, its parent, so no further
    call is launched into the same wall. The first stop marker is kept: its reason is the root cause."""
    import json, time
    from pathlib import Path
    if failure is not None and failure.cls == "launch" and failure.scope != "campaign" and _launch_streak(campaign):
        failure = Failure("launch", "campaign", False)
        error = f"{LAUNCH_REPEAT} consecutive launch failures; last: {error}"
    if failure is None or failure.scope != "campaign":
        return
    reason = f"{failure.cls}: {(error or '').strip()[:300]}"
    record = {"reason": reason, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "failure": failure.record()}
    roots = [Path(campaign.root)]
    parent = (campaign.raw or {}).get("parent")
    if parent:
        roots.append((Path(campaign.root) / parent).resolve())
    for root in roots:
        marker = root / "stop.json"
        if not marker.exists():
            marker.write_text(json.dumps(record))
            from . import events
            events.emit(campaign, "stop_requested", reason=reason, failure_class=failure.cls,
                        scope="campaign" if root == Path(campaign.root) else "parent")


def _launch_streak(campaign) -> bool:
    """True when the last LAUNCH_REPEAT receipts are all launch failures."""
    import json
    path = campaign.path("receipts.jsonl")
    if not path.exists():
        return False
    tail = [line for line in path.read_text().splitlines() if line.strip()][-LAUNCH_REPEAT:]
    try:
        classes = [(json.loads(line).get("failure") or {}).get("class") for line in tail]
    except ValueError:
        return False
    return len(classes) == LAUNCH_REPEAT and all(name == "launch" for name in classes)
