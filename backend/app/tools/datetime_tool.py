from datetime import UTC, datetime


def get_current_gmt_time(_: str = "") -> str:
    """Return current GMT time in exact required format."""
    now_utc = datetime.now(UTC)
    return f"GMT:{now_utc.strftime('%Y-%m-%d %H:%M:%S')}"
