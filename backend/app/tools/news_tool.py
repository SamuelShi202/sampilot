import re
import httpx
import logging
from langchain_core.tools import tool

logger = logging.getLogger(__name__)

@tool("get_latest_hot_news")
def get_latest_hot_news(_: str = "") -> str:
    """Return latest 5 hot world news from China Daily with link and summary.hot news|latest hot news|what is the latest hot news"""
    logger.debug("get_latest_hot_news called")
    try:
        with httpx.Client(timeout=15.0, follow_redirects=True) as client:
            logger.debug("Fetching China Daily world page")
            resp = client.get("https://www.chinadaily.com.cn/world")
            resp.raise_for_status()
            html = resp.text
    except Exception as exc:  # noqa: BLE001
        logger.debug("Failed to fetch hot news", extra={"error": str(exc)})
        return f"Failed to fetch hot news: {exc}"

    links = re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', html, flags=re.IGNORECASE | re.DOTALL)

    news_items: list[tuple[str, str]] = []
    seen = set()
    for href, raw_title in links:
        title = re.sub(r"<[^>]+>", "", raw_title)
        title = re.sub(r"\s+", " ", title).strip()
        if len(title) < 24:
            continue
        if "javascript:" in href.lower() or href.startswith("#"):
            continue

        if href.startswith("//"):
            full_link = f"https:{href}"
        elif href.startswith("http://") or href.startswith("https://"):
            full_link = href
        else:
            full_link = "https://www.chinadaily.com.cn/world" + (href if href.startswith("/") else f"/{href}")

        key = (title.lower(), full_link)
        if key in seen:
            continue
        seen.add(key)

        short_desc = title[:120]
        news_items.append((full_link, short_desc))
        if len(news_items) == 5:
            break

    if not news_items:
        logger.debug("No hot news parsed")
        return "No hot news items were parsed from China Daily World page."

    lines = ["Latest 5 hot news from China Daily World:"]
    for idx, (link, desc) in enumerate(news_items, start=1):
        lines.append(f"{idx}. {desc} | Link: {link}")
    logger.debug("Hot news parsed", extra={"items_count": len(news_items)})
    return "\n".join(lines)
