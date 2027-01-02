"""Read a minimal projection of a local Token Limits export. No network access."""

from datetime import datetime
import json
import math
import time

MAX_AGE = 600


def _stamp(value):
    if not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value)
        return dt.timestamp() if dt.tzinfo else None
    except (ValueError, OverflowError, OSError):
        return None


def _label(value, fallback):
    if not isinstance(value, str):
        return fallback
    return "".join(c for c in value[:64] if c.isprintable()).strip() or fallback


def _percentage(n):
    if type(n) in (float, int) and 0 <= n <= 100 and math.isfinite(n):
        return round(n, 2)
    return None


def _provider(raw, now, stale, threshold):
    key = _label(raw.get("id"), "")
    if not key:
        raise ValueError("Missing provider identifier")
    windows = []
    blocking = []
    expired = False
    if not isinstance(raw.get("windows", []), list) or len(raw.get("windows", [])) > 32:
        raise ValueError("Unexpected window list")
    for item in raw.get("windows", []):
        if not isinstance(item, dict):
            raise ValueError("Unexpected window")
        used = _percentage(item.get("used_pct"))
        reset = _stamp(item.get("resets_at"))
        if reset and reset <= now:
            used = None
            if item.get("blocking", True) is not False:
                expired = True
        window = dict(
            name=_label(item.get("name"), "Limit"),
            used_pct=used,
            resets_at=reset,
            blocking=item.get("blocking", True) is not False,
        )
        windows.append(window)
        if window["blocking"] and used is not None:
            blocking.append(window)
    peak = max((w["used_pct"] for w in blocking), default=None)
    full = [w for w in blocking if w["used_pct"] >= 100]
    status = raw.get("status")
    if stale or raw.get("stale"):
        status = "stale"
    elif status == "error":
        status = "error"
    elif status == "unknown" or peak is None:
        status = "unknown"
    elif full:
        status = "exhausted"
    elif expired:
        status = "unknown"
    elif peak >= threshold:
        status = "low"
    else:
        status = "ok"
    available = None
    if status == "exhausted" and all(w["resets_at"] for w in full):
        available = max(w["resets_at"] for w in full)
    return dict(
        id=key,
        name=_label(raw.get("name"), key),
        alias=_label(raw.get("alias"), ""),
        status=status,
        windows=windows,
        peak=peak,
        available_at=available,
    )


def read(source, threshold=80, now=None):
    if source is None:
        return dict(status="unconfigured", providers=[], checked_at=None)
    now = time.time() if now is None else now
    try:
        with source.open("rb") as stream:
            payload = stream.read(1024 * 1024 + 1)
        if len(payload) > 1024 * 1024:
            raise ValueError("Export too large")
        data = json.loads(payload.decode("utf-8-sig"))
        if not isinstance(data, dict) or data.get("schema") not in ("api-token-limits/1", "token-limits/1"):
            raise ValueError("Unsupported export")
        stamp = _stamp(data.get("checked_at"))
        providers = data.get("providers")
        if stamp is None or stamp > now + 60 or not isinstance(providers, list) or len(providers) > 64:
            raise ValueError("Invalid snapshot")
        stale = now - stamp > MAX_AGE
        items = [_provider(item, now, stale, threshold) for item in providers if isinstance(item, dict)]
        if len({p["id"] for p in items}) != len(providers):
            raise ValueError("Invalid or duplicate provider")
        return dict(status="stale" if stale else "fresh", checked_at=stamp, providers=items)
    except (ValueError, OSError, TypeError, RecursionError):
        return dict(status="unavailable", providers=[], checked_at=None)


def warnings(snapshot, agents):
    """Match exact profile names first and only unambiguous aliases otherwise."""
    out = []
    for profile in dict.fromkeys(a["profile"] for a in agents):
        key = "codex" if profile == "codex-edit" else profile
        candidates = [p for p in snapshot["providers"] if p["id"] == key]
        if not candidates:
            candidates = [p for p in snapshot["providers"] if p["alias"] == key]
        if len(candidates) == 1 and candidates[0]["status"] != "ok":
            p = candidates[0]
            out.append(dict(profile=profile, status=p["status"], available_at=p["available_at"]))
    return out
