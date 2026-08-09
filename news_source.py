"""
Stage 1: fetch FX news headlines from a small, curated set of RSS feeds.

Using fixed, trusted feeds instead of scraping a search engine means:
- no anti-bot / 403 problems (feeds are meant to be machine-read)
- higher, more consistent data quality
- one-time, low maintenance cost

Note: an RSS feed only holds its most recent items (typically ~20-30), so a
very large --limit will not return more than the feed currently publishes.
"""

import feedparser

# Curated feeds. Add or remove entries here; the rest of the pipeline adapts.
FEEDS = {
    "ForexLive": "https://www.forexlive.com/feed",
    "ForexLive-CentralBanks": "https://www.forexlive.com/feed/centralbank",
    "ForexLive-Technical": "https://www.forexlive.com/feed/technicalanalysis",
    # "FXStreet": "https://www.fxstreet.com/rss/news",  # failed to parse in
    # testing (redirect / UA block); re-add and debug if you need it.
}


def get_news(limit_per_feed: int = 10, keyword: str | None = None) -> list[dict]:
    """
    Fetch the latest entries from every feed in FEEDS.

    Args:
        limit_per_feed: max items to take from each feed.
        keyword: if given (e.g. "GBP", "USD/JPY"), keep only items whose
                 headline or summary contains it (case-insensitive). This
                 filters what the feeds already published; it is NOT a web
                 search across historical articles.

    Returns:
        list of dicts: {source, headline, link, summary, published}
    """
    news: list[dict] = []
    kw = keyword.lower() if keyword else None

    for source, url in FEEDS.items():
        parsed = feedparser.parse(url)
        if parsed.bozo:
            print(f"[warning] failed to parse feed for {source}: {parsed.bozo_exception}")
            continue

        for entry in parsed.entries[:limit_per_feed]:
            headline = entry.get("title", "").strip()
            summary = entry.get("summary", "").strip()

            if kw and kw not in headline.lower() and kw not in summary.lower():
                continue

            news.append({
                "source": source,
                "headline": headline,
                "link": entry.get("link", "").strip(),
                "summary": summary,
                "published": entry.get("published", ""),
            })

    return news


if __name__ == "__main__":
    # quick manual test
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--keyword", default=None)
    args = parser.parse_args()

    for i, item in enumerate(get_news(args.limit, args.keyword), start=1):
        print(f"[{i}] ({item['source']}) {item['headline']}")
        print(f"    {item['link']}")
