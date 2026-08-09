"""
Main orchestrator: RSS headlines -> full article extraction -> OpenAI analysis.

Run:
    export OPENAI_API_KEY="your_key"
    python pipeline.py --limit 5
    python pipeline.py --limit 15 --keyword GBP --output gbp.json
    python pipeline.py --limit 10 --no-analyze --output extracted.json   # stages 1+2 only
"""

import argparse
import json
import sys
import time

from news_source import get_news
from extractor import get_clean_article
from analyzer import Analyzer, DEFAULT_MODEL


def run(limit: int, output_path: str, keyword: str | None,
        analyze: bool, model: str, verbose: bool):
    # ---- stage 1: headlines ------------------------------------------------
    print(f"[1/3] fetching headlines (limit={limit}/feed"
          + (f", keyword='{keyword}'" if keyword else "") + ")...")
    news_items = get_news(limit_per_feed=limit, keyword=keyword)
    print(f"      got {len(news_items)} headlines")

    if not news_items:
        print("No headlines found. Exiting.")
        return

    # analyzer is created lazily so stages 1+2 work without an API key
    analyzer = Analyzer(model=model) if analyze else None

    results = []
    for i, item in enumerate(news_items, start=1):
        print(f"\n[2/3] ({i}/{len(news_items)}) {item['headline'][:70]}")
        print(f"      {item['link']}")

        # ---- stage 2: extraction ------------------------------------------
        article = get_clean_article(item["link"], verbose=verbose)
        if article and article.get("text"):
            body_text = article["text"]
            extraction_source = article["source"]
            print(f"      -> extracted via {extraction_source}, {len(body_text)} chars")
        elif item.get("summary"):
            body_text = item["summary"]
            extraction_source = "rss_summary_only"
            print("      -> full extraction failed, using RSS summary")
        else:
            print("      -> [skip] no text available")
            continue

        record = {
            "source": item["source"],
            "headline": item["headline"],
            "link": item["link"],
            "published": item.get("published", ""),
            "extraction_source": extraction_source,
            "text": body_text,
        }

        # ---- stage 3: analysis --------------------------------------------
        if analyzer:
            print("      -> analyzing with OpenAI...")
            analysis = analyzer.analyze(item["headline"], body_text)
            if analysis is not None:
                record["analysis"] = analysis
            else:
                print("      -> [warn] analysis failed for this item")
            time.sleep(1)  # gentle pacing between API calls

        results.append(record)

    # ---- output ------------------------------------------------------------
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    ok = sum(1 for r in results if r["extraction_source"] != "rss_summary_only")
    print(f"\n[3/3] done. {len(results)} items ({ok} full-text) -> {output_path}")

    if analyze:
        print("\nSummary of verdicts:")
        for r in results:
            a = r.get("analysis")
            if a:
                print(f"  [{a.get('currency_pair')}] {a.get('result')} "
                      f"(impact: {a.get('impact_level')}, conf: {a.get('confidence')}) "
                      f"- {r['headline'][:60]}")


def main():
    parser = argparse.ArgumentParser(description="FX news analysis pipeline.")
    parser.add_argument("--limit", type=int, default=5, help="max headlines per feed")
    parser.add_argument("--keyword", default=None,
                        help="keep only items mentioning this (e.g. GBP, USD/JPY)")
    parser.add_argument("--output", default="analyzed_news.json", help="output JSON path")
    parser.add_argument("--no-analyze", action="store_true",
                        help="run stages 1+2 only, skip the OpenAI analysis")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="OpenAI model to use")
    parser.add_argument("-v", "--verbose", action="store_true", help="verbose fetch logs")
    args = parser.parse_args()

    try:
        run(
            limit=args.limit,
            output_path=args.output,
            keyword=args.keyword,
            analyze=not args.no_analyze,
            model=args.model,
            verbose=args.verbose,
        )
    except RuntimeError as e:
        print(f"[fatal] {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
