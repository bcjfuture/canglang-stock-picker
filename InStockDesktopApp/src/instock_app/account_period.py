"""Return since a fixed closing valuation, independent of the full-history simulation."""
from math import isfinite

# Keep the same trading date across application restarts and simulation rebuilds.
RETURN_START = "2026-12-15"


def account_nav(account):
    """Rebase the active simulation's curve without mutating the ledger or the stored curve."""
    rows = [r for r in account["curve"] if r["day"] >= RETURN_START]
    if not rows or rows[0]["day"] != RETURN_START:
        return []
    base = rows[0]["value"]
    if not base or base <= 0 or not isfinite(base):
        return []
    return [r["value"] / base for r in rows]


def account_return_text(account):
    series = account_nav(account)
    if not series:
        return "—"
    change = series[-1] - 1
    return f"{change:+.2%}" if round(change * 100, 2) else "0.00%"
