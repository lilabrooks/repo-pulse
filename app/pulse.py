"""Compute the pulse verdict from a normalized repository summary."""

from datetime import datetime, timezone

ACTIVE_DAYS = 7
QUIET_DAYS = 90


def _days_since(iso_timestamp: str | None, fetched_at: str | None) -> int | None:
    if not iso_timestamp:
        return None
    pushed = datetime.fromisoformat(iso_timestamp.replace("Z", "+00:00"))
    observed = datetime.fromisoformat(fetched_at) if fetched_at else datetime.now(timezone.utc)
    return (observed - pushed).days


def verdict(summary: dict) -> dict:
    """Return {"verdict": ..., "reasons": [...]} per docs/specs/api.md."""
    reasons: list[str] = []

    if summary["repo"]["archived"]:
        return {
            "verdict": "archived",
            "reasons": ["repository is archived and read-only"],
        }

    activity = summary["activity"]
    days = _days_since(activity["last_push"], summary.get("fetched_at"))
    commits = activity["commits_last_30d"]

    if days is None:
        reasons.append("no recorded pushes")
        result = "dormant"
    elif days < 0:
        reasons.append("last push timestamp is in the future")
        result = "unknown"
    else:
        age = "less than a day" if days == 0 else f"{days} {'day' if days == 1 else 'days'}"
        reasons.append(f"last push {age} ago")
        if days <= ACTIVE_DAYS:
            result = "active"
        elif days <= QUIET_DAYS:
            result = "quiet"
        else:
            result = "dormant"

    if activity.get("commits_undated"):
        reasons.append("GitHub returned undated commits in the 30-day query")
    truncated = activity.get("commits_truncated")
    if not commits and (activity.get("commits_excluded") or truncated):
        reasons.append("30-day commit count unavailable")
    else:
        suffix = "+" if truncated else ""
        noun = "commit" if commits == 1 and not suffix else "commits"
        reasons.append(f"{commits}{suffix} {noun} in the last 30 days")
    return {"verdict": result, "reasons": reasons}
