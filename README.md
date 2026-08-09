# FX News Analysis Pipeline

A pipeline that pulls forex news from curated RSS feeds, extracts clean article
text, produces a structured trading verdict with the OpenAI API, and renders the
result as an HTML dashboard and a PNG summary.

```
RSS feeds  ->  clean article text  ->  OpenAI analysis  ->  JSON  ->  HTML + PNG
(stage 1)      (stage 2)               (stage 3)                    (report)
```

![Sample PNG report](report_sample.png)

## Why this design

The original version scraped Bing News search results. That approach hit two
walls: every result came from a different domain with its own HTML structure and
anti-bot protection (frequent 403s), and search-engine results mix in
low-quality sources. This version instead:

- pulls from a **small, fixed set of trusted FX feeds** (RSS is meant to be
  machine-read, so no 403s and consistent structure);
- only fetches the **full page** when the RSS summary isn't enough, using
  `trafilatura` (best-in-class boilerplate removal) with an `r.jina.ai`
  fallback for sites that block direct fetches;
- sends bounded, cleaned text to OpenAI with **JSON mode** for reliable,
  parseable output;
- turns that JSON into user-facing **HTML and PNG** reports.

## Files

| File | Role |
|------|------|
| `news_source.py` | Stage 1 — fetch headlines from RSS feeds, optional keyword filter |
| `extractor.py`   | Stage 2 — URL -> clean article text (trafilatura + jina fallback) |
| `analyzer.py`    | Stage 3 — article text -> structured verdict via OpenAI |
| `pipeline.py`    | Orchestrator that wires the three stages together |
| `report.py`      | Build an HTML dashboard and PNG summary from the JSON output |
| `sample_analyzed_news.json` | Example output, for trying `report.py` without running the pipeline |
| `requirements.txt` | Dependencies |
| `.env.example`   | Template for the required API key |

Each stage module is runnable on its own for testing (`python news_source.py`,
`python extractor.py <url>`, `python analyzer.py`).

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env      # then put your real key in .env, or:
export OPENAI_API_KEY="sk-your-key"
```

## Usage

### Run the pipeline

```bash
# full pipeline, 5 items per feed
python pipeline.py --limit 5

# only news mentioning GBP, 15 items per feed, custom output file
python pipeline.py --limit 15 --keyword GBP --output gbp.json

# stages 1+2 only (no API key needed) to inspect extraction quality
python pipeline.py --limit 10 --no-analyze --output extracted.json

# verbose fetch logs (shows HTTP status, when the jina fallback kicks in)
python pipeline.py --limit 5 -v
```

### Build reports from the output

```bash
# both HTML and PNG
python report.py analyzed_news.json --html report.html --png report.png

# HTML only (no matplotlib needed)
python report.py analyzed_news.json --no-png

# try it without running the pipeline, using the bundled sample
python report.py sample_analyzed_news.json
```

### Pipeline CLI options

| Flag | Default | Meaning |
|------|---------|---------|
| `--limit` | 5 | max headlines per feed |
| `--keyword` | none | keep only items whose headline/summary contains this string |
| `--output` | `analyzed_news.json` | output file path |
| `--no-analyze` | off | skip stage 3 (OpenAI) |
| `--model` | `gpt-4o-mini` | OpenAI model |
| `-v` / `--verbose` | off | verbose fetch logging |

## Output format

A JSON array; each item looks like:

```json
{
  "source": "ForexLive",
  "headline": "...",
  "link": "https://...",
  "published": "...",
  "extraction_source": "direct",
  "text": "clean article text...",
  "analysis": {
    "currency_pair": "EUR/USD",
    "title": "...",
    "summary": "...",
    "result": "Buy",
    "impact_level": "Medium",
    "confidence": 0.7
  }
}
```

`extraction_source` is one of `direct`, `jina_fallback`, or `rss_summary_only`
(when full-page extraction failed and only the RSS summary was available).

## Configuration notes

- **Feeds** live in the `FEEDS` dict in `news_source.py`. Add or remove entries
  there; the rest of the pipeline adapts automatically. Two of the three
  ForexLive sub-feeds (`centralbank`, `technicalanalysis`) were inferred from
  the main feed's URL pattern and not verified against the live site — if you
  see a parse warning for them, grab the exact URL from
  `https://www.forexlive.com/rss/` and replace it.
- **RSS feeds only hold their most recent items** (~20-30). A large `--limit`
  will not return more than the feed currently publishes. To accumulate more
  history, run the pipeline on a schedule and dedupe by `link` into a store.
- **`--keyword` filters, it does not search.** It only matches against items the
  feeds already published. For true symbol-based historical search you'd need a
  news API with a `symbol`/`query` parameter (e.g. Finnhub, Marketaux) — a
  separate integration.

## Important caveats

This is a **news-to-signal prototype, not a trading system.** Before relying on
any verdict:

- LLM sentiment on raw headlines is noisy; the market reacts to *surprises*
  vs. consensus, which the model doesn't see here.
- There is latency between publication, extraction, analysis, and any action.
- Nothing is backtested. To evaluate whether the verdicts have any edge, log
  each prediction alongside the actual price at prediction time and some hours
  later, then measure hit rate over weeks. Without that, the output is
  plausible-sounding but unvalidated.

## Security

- The API key is read from the environment, never hard-coded.
- `.env` is gitignored. If you ever committed a key or proxy credential to a
  file (the original scripts did), **rotate it** — assume anything committed is
  compromised.

## License

MIT — see `LICENSE`.
