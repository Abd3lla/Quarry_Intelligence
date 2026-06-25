import requests
import time
import random
import logging
import io
import hashlib
import ipaddress
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser
from bs4 import BeautifulSoup
from pypdf import PdfReader

logger = logging.getLogger(__name__)

USER_AGENT = "QuarryExtractionPipeline/2.0"
MAX_DOWNLOAD_BYTES = 3_000_000
MAX_EXTRACTED_CHARS = 12000


def is_safe_url(url: str) -> bool:
    """Reject non-HTTPS, local, and private-network targets before fetching."""
    try:
        parsed = urlparse(url)
        if parsed.scheme != "https" or not parsed.netloc:
            return False

        host = parsed.hostname or ""
        if host.lower() in {"localhost", "127.0.0.1", "::1"}:
            return False

        try:
            ip = ipaddress.ip_address(host)
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                return False
        except ValueError:
            pass

        return True
    except Exception:
        return False


def determine_trust_tier(url: str) -> str:
    """Classifies a URL into the JSON Schema trust tiers."""
    domain = urlparse(url).netloc.lower()

    if any(ext in domain for ext in [".gov", ".gouv.fr", ".edu", "developpement-durable", "data.gouv", "brgm"]):
        return "official"
    if any(ext in domain for ext in ["directory", "pagesjaunes", "kompass", "infobel", "openstreetmap", "yellowpages"]):
        return "directory"
    if any(ext in domain for ext in ["news", "journal", "presse", "gazette", "media", "article"]):
        return "news"
    if any(ext in domain for ext in [".org", "group", "groupe", "corporate"]):
        return "unknown"

    return "unknown"


def get_trust_modifier(tier: str) -> float:
    """Returns a confidence modifier based on trust tier."""
    modifiers = {
        "official": 0.15,
        "directory": 0.03,
        "news": 0.0,
        "unknown": -0.05,
    }
    return modifiers.get(tier, 0.0)


ROBOTS_TIMEOUT = 2


def can_fetch(url: str) -> bool:
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    rp = RobotFileParser()
    rp.set_url(robots_url)
    try:
        response = requests.get(
            robots_url,
            headers={"User-Agent": USER_AGENT},
            timeout=ROBOTS_TIMEOUT,
            allow_redirects=True,
        )
        if not is_safe_url(response.url):
            logger.debug(f"robots.txt redirect resolved to unsafe URL: {response.url}, defaulting to disallowed.")
            return False
        if not _same_host(robots_url, response.url):
            logger.debug(f"robots.txt cross-host redirect blocked: {robots_url} -> {response.url}, defaulting to disallowed.")
            return False
        if response.status_code == 200:
            rp.parse(response.text.splitlines())
        elif response.status_code in (401, 403):
            # Treat as fully restricted
            logger.debug(f"robots.txt returned {response.status_code} for {parsed.netloc}, defaulting to disallowed.")
            return False
        else:
            # 404, 5xx, etc. — assume allowed
            logger.debug(f"robots.txt returned {response.status_code} for {parsed.netloc}, defaulting to allowed.")
            return True
    except requests.exceptions.Timeout:
        logger.debug(f"robots.txt timed out after {ROBOTS_TIMEOUT}s for {parsed.netloc}, defaulting to allowed.")
        return True
    except Exception as e:
        logger.debug(f"Could not fetch robots.txt for {parsed.netloc}, defaulting to allowed. Error: {e}")
        return True

    allowed = rp.can_fetch(USER_AGENT, url)
    if not allowed:
        logger.debug(f"robots.txt disallowed scraping for {url}")
    return allowed


def _same_host(original_url: str, final_url: str) -> bool:
    original = urlparse(original_url).hostname or ""
    final = urlparse(final_url).hostname or ""
    return original.lower() == final.lower()


def _read_limited_response(response: requests.Response) -> bytes:
    raw_content = response.raw.read(MAX_DOWNLOAD_BYTES + 1, decode_content=True)
    if len(raw_content) > MAX_DOWNLOAD_BYTES:
        raise ValueError("content_too_large")
    return raw_content


def safe_scrape(url: str) -> dict:
    """Safely fetches webpage or PDF content with robots, redirect, and size checks."""
    if not is_safe_url(url):
        logger.warning(f"Unsafe URL detected: {url}")
        return {"error": "unsafe_url", "content": None}

    if not can_fetch(url):
        return {"error": "robots_txt_disallowed", "content": None}

    jitter = random.uniform(0.1, 0.5)
    logger.debug(f"Sleeping for {jitter:.2f}s before fetching {url}")
    time.sleep(jitter)

    session = requests.Session()
    session.max_redirects = 3

    try:
        response = session.get(
            url,
            headers={"User-Agent": USER_AGENT},
            timeout=15,
            allow_redirects=True,
            stream=True,
        )
        
        response.raise_for_status()

        if not is_safe_url(response.url):
            logger.warning(f"Redirect resolved to unsafe URL: {response.url}")
            return {"error": "unsafe_redirect", "content": None}
        if not _same_host(url, response.url):
            logger.warning(f"Cross-host redirect blocked: {url} -> {response.url}")
            return {"error": "cross_host_redirect", "content": None}

        if "Retry-After" in response.headers:
            retry_after = int(response.headers["Retry-After"])
            logger.warning(f"Received Retry-After header. Sleeping for {retry_after}s.")
            time.sleep(min(retry_after, 60) + random.uniform(0.5, 2.0))
            response = session.get(url, headers={"User-Agent": USER_AGENT}, timeout=15, stream=True)
            response.raise_for_status()

        content_length = int(response.headers.get("Content-Length") or 0)
        if content_length > MAX_DOWNLOAD_BYTES:
            return {"error": "content_too_large", "content": None}

        raw_content = _read_limited_response(response)
        content_type = response.headers.get("Content-Type", "").lower()
        is_pdf = "application/pdf" in content_type or response.url.lower().endswith(".pdf")

        if is_pdf:
            logger.debug(f"PDF detected for URL: {url}. Initiating PDF extraction.")
            text = ""
            try:
                reader = PdfReader(io.BytesIO(raw_content))
                for page in reader.pages[:25]:
                    extracted = page.extract_text()
                    if extracted:
                        text += extracted + "\n"
            except Exception as pdf_err:
                logger.error(f"Failed to parse PDF content: {pdf_err}")
                return {"error": "pdf_parsing_failed", "content": None}
        else:
            logger.debug(f"HTML detected for URL: {url}. Initiating BeautifulSoup extraction.")
            soup = BeautifulSoup(raw_content, "html.parser")
            for tag in soup(["script", "style", "nav", "footer", "header", "aside", "noscript"]):
                tag.extract()
            text = soup.get_text(separator=" ", strip=True)

        text = " ".join(text.split())[:MAX_EXTRACTED_CHARS]
        if not text:
            logger.warning(f"Extraction resulted in empty text for {url}.")
            return {"error": "empty_content", "content": None}

        content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
        logger.debug(f"Fetch successful. Final text length: {len(text)} characters.")

        return {
            "content": text,
            "content_hash": f"sha256:{content_hash}",
            "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "url": response.url,
        }

    except ValueError as e:
        return {"error": str(e), "content": None}
    except requests.exceptions.TooManyRedirects:
        logger.warning(f"Too many redirects for {url}")
        return {"error": "too_many_redirects", "content": None}
    except requests.exceptions.RequestException as e:
        logger.error(f"Network error while fetching {url}: {e}")
        return {"error": str(e), "content": None}
    except Exception as e:
        logger.error(f"Unexpected error processing {url}: {e}")
        return {"error": str(e), "content": None}