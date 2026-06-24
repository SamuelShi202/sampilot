from datetime import UTC, datetime
from langchain_core.tools import tool

@tool("current_gmt_time")
def get_current_gmt_time(_: str = "") -> str:
    """Return current GMT time in exact required format.time now|current_gmt_time|what is the current time"""
    now_utc = datetime.now(UTC)
    return f"GMT:{now_utc.strftime('%Y-%m-%d %H:%M:%S')}"
