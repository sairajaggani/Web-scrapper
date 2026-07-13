"""
Filtering logic applied to job stubs returned by search_jobs(), before we
spend a get-job call on them.
"""
import time
import config


def is_allowed_contract(contract: str | None) -> bool:
    """
    Allowlist approach: only C2C / C2H pass. Anything else (W2, Full-Time,
    unspecified, or unexpected new values from the API) is excluded by
    default. This is deliberately safer than a denylist — a new contract
    value the API starts returning tomorrow won't silently leak through.
    """
    if not contract:
        return False
    return contract.strip().lower() in config.ALLOWED_CONTRACTS


def is_recent(ts: int | None, max_age_hours: int = config.MAX_AGE_HOURS) -> bool:
    """ts is a Unix timestamp (seconds). Confirmed field from live capture."""
    if ts is None:
        return False
    age_seconds = time.time() - ts
    return 0 <= age_seconds <= max_age_hours * 3600


def passes_filters(stub: dict) -> tuple[bool, str]:
    """
    Returns (passed, reason). reason is only meaningful when passed=False,
    useful for debug logging without spamming info-level logs.
    """
    if not is_allowed_contract(stub.get("contract")):
        return False, f"contract={stub.get('contract')!r} not in allowlist"
    if not is_recent(stub.get("ts")):
        return False, f"stale posting, ts={stub.get('ts')!r}"
    if not stub.get("id"):
        return False, "missing id"
    return True, ""
