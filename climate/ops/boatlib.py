"""Boat transport and included-plan checks. Never persist provider output."""
from __future__ import annotations

import datetime as dt
import json
import math
from pathlib import Path
import re
import subprocess as sp
import time

SEEDS = (76, 77, 78, 79, 80)
PROBE = 903
ARM_ORDER = ("loop1_fast", "loop1_slow", "loop2_fast", "loop2_slow",
             "loop3_fast", "loop3_slow", "none", "fixed69")
LOCAL_ARM_ORDER = ("local1_fast", "local1_slow", "local2_fast", "local2_slow",
                   "local3_fast", "local3_slow", "none", "fixed69")
ARM_ORDERS = {"climate": ARM_ORDER, "local": LOCAL_ARM_ORDER}
LARGE_MULT = 2
# Reserve the entire 12-hour lifetime for either variant. Even 1.5 times
# the climate runtime fits well inside the runner's 12-hour deadline cap.
TTL_SECONDS = 43200
PILOT_HOURS = TTL_SECONDS * LARGE_MULT / 3600
FLOOR_HOURS = len(SEEDS) * PILOT_HOURS
FAST_CPU = (26, 2)
WORK = "/home/user/work"


class OpsError(RuntimeError):
    """Fixed diagnostic. Never include provider messages or exception text."""


def save(path, data):
    with path.open("x") as f:
        json.dump(data, f, sort_keys=True, indent=2, allow_nan=False)
        f.write("\n")


def _run(argv, timeout=120):
    try:
        return sp.run([str(Path.home() / "bin/boat-run"), *argv], capture_output=True,
                      text=True, errors="replace", timeout=timeout, stdin=sp.DEVNULL)
    except (OSError, sp.TimeoutExpired):
        raise OpsError("transport failure") from None


def _unique(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("duplicate key")
    return result


def decode(data):
    def reject_constant(_):
        raise ValueError("nonfinite constant")
    return json.loads(data, object_pairs_hook=_unique, parse_constant=reject_constant)


def last_json(text):
    # The wrapper may prepend notices. Ignore stderr even if it looks like JSON.
    try:
        obj = decode(text)
    except ValueError:
        try:
            obj = decode(text.strip().splitlines()[-1])
        except (ValueError, IndexError):
            return {}
    return obj if isinstance(obj, dict) else {}


def limits():
    p = _run(["limits", "--json"], 60)
    obj = last_json(p.stdout)
    if p.returncode or not obj:
        raise OpsError("limits unavailable")
    return obj


def machines():
    p = _run(["list", "--all", "--json"], 60)
    obj = last_json(p.stdout)
    boxes, page = obj.get("sandboxes"), obj.get("pageInfo")
    if (p.returncode or not isinstance(boxes, list) or not isinstance(page, dict)
            or any(page.get(k) for k in ("hasMore", "hasNextPage", "hasNext", "nextCursor", "nextPage"))
            or page.get("total", len(boxes)) != len(boxes)
            or not all(isinstance(b, dict) and isinstance(b.get("id"), str)
                       and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,127}", b["id"]) for b in boxes)
            or len({b["id"] for b in boxes}) != len(boxes)):
        raise OpsError("incomplete sandbox inventory")
    return boxes


def timestamp(value):
    date = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not date.tzinfo:
        raise ValueError("timestamp needs timezone")
    return date.timestamp()


def number(value):
    return type(value) in (float, int) and math.isfinite(value)


def active(boxes):
    return [b for b in boxes if str(b.get("state")).lower() not in
            ("deleted", "archived", "stopped")]


def inventory():
    """Some list views omit timer or multiplier. Require evidence for each live ID."""
    boxes = machines()
    for box in active(boxes):
        if not all(box.get(key) for key in ("state", "archiveAfter", "billingMultiplier")):
            info = box_info(box["id"])
            if not info:
                raise OpsError("inventory changed")
            box.update(info)
    return boxes


def analyse_limits(lim, boxes, now=None, *, pilot=False):
    now = time.time() if now is None else now
    live = active(boxes)
    count = lim.get("activeSandboxes")
    reasons = []
    if type(count) is not int or count != len(live):
        reasons.append("active count mismatch")
    reserved = 0.0
    for b in live:
        try:
            remaining = timestamp(b["archiveAfter"]) - now
            mult = b["billingMultiplier"]
            if (not b.get("state") or remaining <= 0 or not number(mult) or mult <= 0
                    or (b.get("type") == "large" and mult != LARGE_MULT)):
                raise ValueError
            reserved += remaining * mult / 3600
        except (KeyError, AttributeError, TypeError, ValueError, OverflowError):
            reasons.append("unknown reservation")
    floor = PILOT_HOURS if pilot else FLOOR_HOURS
    required = floor + reserved
    included = lim.get("planIncluded")
    plan = included.get("vmHoursRemaining") if isinstance(included, dict) else None
    balance = lim.get("creditBalanceHours", 0)
    if not number(plan) or plan < required:
        reasons.append("insufficient included hours")
    if not number(balance) or balance < 0:
        reasons.append("credit debt or invalid balance")
    extra = lim.get("keepGoing") or {}
    price = lim.get("nextStartDollars")
    if not number(price) or price != 0 or lim.get("canStart") is not True:
        reasons.append("free start unavailable")
    if (not isinstance(extra, dict) or extra.get("enabled") is not False
            or extra.get("extraStarts", 0) != 0 or lim.get("extraStarts", 0) != 0):
        reasons.append("keepGoing not disabled")
    return dict(ok=not reasons, reasons=reasons, active_sandboxes=count if type(count) is int else None,
                available_hours=plan if number(plan) else None, outstanding=reserved,
                required=required, planned_floor_hours=floor,
                next_start_dollars=price if number(price) else None,
                can_start=lim.get("canStart") is True,
                keep_going_disabled=isinstance(extra, dict) and extra.get("enabled") is False)


check_allowance = analyse_limits


def check_capacity(lim):
    types = lim.get("machineTypes") or []
    if not isinstance(types, list):
        return {"ok": False}
    large = [t for t in types if isinstance(t, dict) and t.get("type") == "large"]
    return {"ok": len(large) == 1 and large[0].get("available") is True
            and large[0].get("reason") is None
            and large[0].get("billingMultiplier", LARGE_MULT) == LARGE_MULT}


def exec_box(bid, command, timeout=75):
    p = _run(["exec", "--timeout", str(timeout - 15), bid, "--", "bash", "-lc", command],
             timeout=timeout)
    obj = last_json(p.stdout)
    rc = obj.get("exitCode")
    if (p.returncode or type(rc) is not int or rc or obj.get("success", True) is not True
            or not isinstance(obj.get("stdout"), str)):
        raise OpsError("remote command failed")
    return obj["stdout"]


def box_info(bid):
    p = _run(["info", bid, "--json"], 45)
    if p.returncode:
        if re.search(r'(?im)(?:^\s*|\b(?:http(?:/\d\.\d)?|status(?:code)?|error|code)["\s:=()]+)404\b'
                     r'|\b404\s+not found\b|\(404\)', p.stderr + "\n" + p.stdout):
            return None
        raise OpsError("info unavailable")
    box = last_json(p.stdout).get("sandbox")
    if not isinstance(box, dict) or box.get("id") != bid:
        raise OpsError("invalid info identity")
    return box


def retry(operation, attempts=3, wait=4):
    for i in range(attempts):
        try:
            return operation()
        except OpsError:
            if i == attempts - 1:
                raise
            time.sleep(wait)
