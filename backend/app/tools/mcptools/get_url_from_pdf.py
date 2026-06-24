from collections.abc import Iterable
from pathlib import Path
import re
import sys
from urllib import error, request
from urllib.parse import urlsplit, urlunsplit

try:
    from mcp.server.fastmcp import FastMCP
except ModuleNotFoundError as exc:
    if exc.name == "mcp":
        raise SystemExit(
            "Missing dependency 'mcp'. Run this script with the project virtual environment, for example: "
            ".venv\\Scripts\\python.exe backend\\app\\tools\\mcptools\\get_url_from_pdf.py"
        ) from exc
    raise

from pypdf import PdfReader


URL_PATTERN = re.compile(r"https?://[^\s<>()\[\]{}\"']+", re.IGNORECASE)
TRAILING_PUNCTUATION = ".,;:!?)]}>'\""

mcp = FastMCP("pdf-url-extractor")


def _is_url_network_available(url: str, timeout_seconds: float = 20.0) -> bool:
    headers = {"User-Agent": "DocPilot-URL-Checker/1.0"}
    for method in ("HEAD", "GET"):
        req = request.Request(url=url, headers=headers, method=method)
        try:
            with request.urlopen(req, timeout=timeout_seconds):
                # Reaching the server means the URL is network-accessible,
                # regardless of the HTTP status code returned.
                return True
        except error.HTTPError:
            # The server responded (even with an error status), so it is reachable.
            return True
        except Exception:  # noqa: BLE001
            if method == "HEAD":
                continue
            return False

    return False


def _normalize_url(url: str) -> str:
    cleaned = url.strip().rstrip(TRAILING_PUNCTUATION)
    if not cleaned:
        return ""

    parts = urlsplit(cleaned)
    # A real public URL needs an http(s) scheme and a host with a dot (TLD).
    # This drops extraction fragments such as "https://alb" left over when a
    # long URL is wrapped across two lines, plus mailto:, tel:, ftp:, etc.
    if parts.scheme in {"http", "https"} and parts.hostname and "." in parts.hostname:
        normalized_path = parts.path.rstrip("/")
        return urlunsplit(
            (
                parts.scheme.lower(),
                parts.netloc.lower(),
                normalized_path,
                parts.query,
                parts.fragment,
            )
        )

    return ""


def _join_wrapped_urls(text: str) -> str:
    """Rejoin http(s) URLs that PDF text extraction split across lines.

    A long URL can be wrapped onto the next line with no trailing space. When a
    line ends in the middle of a URL and the next line continues immediately
    (no leading whitespace), the two fragments are merged so the full URL is
    captured. Runs iteratively to handle URLs split across several lines.
    """
    pattern = re.compile(
        r"(https?://[^\s<>()\[\]{}\"']+)\r?\n([^\s<>()\[\]{}\"']+)"
    )
    previous: str | None = None
    while previous != text:
        previous = text
        text = pattern.sub(r"\1\2", text)
    return text


def _iter_text_urls(text: str) -> Iterable[str]:
    for match in URL_PATTERN.finditer(text or ""):
        normalized = _normalize_url(match.group(0))
        if normalized:
            yield normalized


def _iter_annotation_urls(page) -> Iterable[str]:
    annotations = page.get("/Annots") or []
    for annotation in annotations:
        annotation_object = annotation.get_object()
        action = annotation_object.get("/A") or {}
        candidates = (
            action.get("/URI"),
            annotation_object.get("/URI"),
        )
        for candidate in candidates:
            if isinstance(candidate, str):
                normalized = _normalize_url(candidate)
                if normalized:
                    yield normalized


def get_urls(file_path: str) -> dict[str, list[dict[str, str | bool]]]:
    """Extract unique URLs and include network availability for each URL."""
    pdf_path = Path(file_path).expanduser()
    if not pdf_path.is_file():
        raise FileNotFoundError(f"PDF file not found: {pdf_path}")

    reader = PdfReader(str(pdf_path))
    discovered_urls: list[str] = []
    seen_urls: set[str] = set()

    for page in reader.pages:
        page_text = _join_wrapped_urls(page.extract_text() or "")
        for url in _iter_text_urls(page_text):
            if url not in seen_urls:
                seen_urls.add(url)
                discovered_urls.append(url)
                #print(f"Found URL in text: {url}")

        for url in _iter_annotation_urls(page):
            if url not in seen_urls:
                seen_urls.add(url)
                discovered_urls.append(url)
                #print(f"Found URL in annotation: {url}")
    
    urls_with_availability = [
        {"url": url, "available": _is_url_network_available(url)}
        for url in discovered_urls
    ]

    return {"urls": urls_with_availability}


@mcp.tool()
def get_urls_tool(file_path: str) -> dict[str, list[dict[str, str | bool]]]:
    """Return unique URLs and their network availability from a PDF file."""
    return get_urls(file_path)


if __name__ == "__main__":
    mcp.run()
    #response = get_urls("C:\\Users\\sashi\\29329-i00.pdf")
    #response = get_urls("C:\\Users\\sashi\\A_Resume_Of_SamuelShi.pdf")
    #print(response)
