"""
Stage 2: turn an article URL into clean, analysis-ready text.

Strategy:
1. direct fetch with browser-like headers + HTTP/2, extract main text with
   trafilatura (strips nav, ads, comments, related-link boilerplate).
2. if that is blocked (403 / anti-bot) or yields too little text, fall back
   to the r.jina.ai reader proxy, which fetches and cleans server-side.
"""

import random
import sys
import time

import httpx
import trafilatura

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
]

BROWSER_HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Upgrade-Insecure-Requests": "1",
}

JINA_READER_PREFIX = "https://r.jina.ai/"
MIN_TEXT_LEN = 200  # below this we treat extraction as failed


def _extract_text(html: str) -> str | None:
    text = trafilatura.extract(
        html,
        output_format="txt",     # use "markdown" to keep paragraph/heading structure
        include_comments=False,
        include_tables=False,
        favor_precision=True,    # prioritize clean output over max coverage
        deduplicate=True,
    )
    if not text or len(text.strip()) < MIN_TEXT_LEN:
        return None
    return text.strip()


def _fetch_direct(url: str, timeout: int) -> httpx.Response | None:
    headers = {"User-Agent": random.choice(USER_AGENTS), **BROWSER_HEADERS}
    try:
        with httpx.Client(http2=True, follow_redirects=True, timeout=timeout) as client:
            return client.get(url, headers=headers)
    except httpx.RequestError as e:
        print(f"[error] direct request failed: {e}", file=sys.stderr)
        return None


def _fetch_via_jina(url: str, timeout: int) -> str | None:
    """Fallback: r.jina.ai fetches + renders the page server-side and returns
    clean markdown. Bypasses many origin-site blocks since the request does
    not come from your IP."""
    try:
        with httpx.Client(follow_redirects=True, timeout=timeout) as client:
            resp = client.get(f"{JINA_READER_PREFIX}{url}")
    except httpx.RequestError as e:
        print(f"[error] jina fallback failed: {e}", file=sys.stderr)
        return None
    if resp.status_code != 200 or not resp.text:
        print(f"[error] jina fallback status_code={resp.status_code}", file=sys.stderr)
        return None
    return resp.text.strip()


def get_clean_article(url: str, timeout: int = 15, verbose: bool = False) -> dict | None:
    """
    Fetch and extract the main article text for a URL.

    Returns a dict {url, title, author, date, text, source} where source is
    'direct' or 'jina_fallback', or None if both methods fail.
    """
    time.sleep(random.uniform(0.5, 1.5))  # small delay, more human-like

    resp = _fetch_direct(url, timeout)

    if resp is not None:
        if verbose:
            print(f"[debug] direct fetch status={resp.status_code}", file=sys.stderr)
        if resp.status_code == 200 and resp.text:
            text = _extract_text(resp.text)
            if text:
                meta = trafilatura.extract_metadata(resp.text)
                return {
                    "url": url,
                    "title": meta.title if meta else None,
                    "author": meta.author if meta else None,
                    "date": meta.date if meta else None,
                    "text": text,
                    "source": "direct",
                }
        elif resp.status_code == 403 and verbose:
            print("[debug] 403 -> likely WAF/anti-bot or IP block, trying jina fallback",
                  file=sys.stderr)

    # fallback
    jina_text = _fetch_via_jina(url, timeout=timeout + 15)
    if jina_text and len(jina_text) > MIN_TEXT_LEN:
        return {
            "url": url,
            "title": None,
            "author": None,
            "date": None,
            "text": jina_text,
            "source": "jina_fallback",
        }

    print(
        "[warning] extraction failed on both direct fetch and jina fallback "
        "(likely paywall, login wall, or aggressive bot protection).",
        file=sys.stderr,
    )
    return None


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("url")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    result = get_clean_article(args.url, verbose=args.verbose)
    if result is None:
        print("Extraction failed.")
        sys.exit(1)

    print(f"Source : {result['source']}")
    print(f"Title  : {result['title']}")
    print("=" * 70)
    print(result["text"])
    print("=" * 70)
    print(f"[text length: {len(result['text'])} chars]")
