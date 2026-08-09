"""
Report generator: turn the pipeline's JSON output into user-facing views.

Produces:
  - an HTML dashboard (self-contained, no external assets) with one card per
    news item, colour-coded by verdict;
  - a PNG summary image (a clean table plus a verdict-count bar) for sharing
    where HTML isn't convenient.

HTML needs no extra dependencies. PNG needs matplotlib (optional):
    pip install matplotlib

Usage:
    python report.py analyzed_news.json
    python report.py analyzed_news.json --html report.html --png report.png
    python report.py analyzed_news.json --no-png       # HTML only
"""

import argparse
import html
import json
import sys
from datetime import datetime

# ---------------------------------------------------------------------------
# shared styling
# ---------------------------------------------------------------------------

RESULT_COLORS = {
    "Buy": "#1a9850",
    "Sell": "#d73027",
    "Neutral": "#8a8a8a",
}

# impact -> 0..1 intensity, used for the impact chip shading
IMPACT_RANK = {
    "Very Low": 1, "Low": 2, "Low to Medium": 3, "Medium": 4,
    "Medium to High": 5, "High": 6, "Very High": 7,
}


def _load(path: str) -> list[dict]:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, list):
        raise ValueError("Expected a JSON array at the top level.")
    return data


# ---------------------------------------------------------------------------
# HTML dashboard
# ---------------------------------------------------------------------------

def build_html(records: list[dict]) -> str:
    generated = datetime.now().strftime("%Y-%m-%d %H:%M")
    analysed = [r for r in records if r.get("analysis")]

    counts = {"Buy": 0, "Sell": 0, "Neutral": 0}
    for r in analysed:
        res = r["analysis"].get("result", "Neutral")
        counts[res] = counts.get(res, 0) + 1

    cards = []
    for r in records:
        a = r.get("analysis") or {}
        result = a.get("result", "N/A")
        color = RESULT_COLORS.get(result, "#8a8a8a")
        pair = html.escape(str(a.get("currency_pair", "—")))
        title = html.escape(str(a.get("title") or r.get("headline", "")))
        summary = html.escape(str(a.get("summary", "")))
        impact = html.escape(str(a.get("impact_level", "—")))
        conf = a.get("confidence")
        conf_str = f"{conf:.0%}" if isinstance(conf, (int, float)) else "—"
        src = html.escape(str(r.get("source", "")))
        link = html.escape(str(r.get("link", "#")))
        ext = html.escape(str(r.get("extraction_source", "")))

        cards.append(f"""
        <div class="card" style="border-left:6px solid {color}">
          <div class="card-top">
            <span class="pair">{pair}</span>
            <span class="verdict" style="background:{color}">{html.escape(result)}</span>
          </div>
          <h3 class="title"><a href="{link}" target="_blank" rel="noopener">{title}</a></h3>
          <p class="summary">{summary}</p>
          <div class="meta">
            <span class="chip">Impact: {impact}</span>
            <span class="chip">Confidence: {conf_str}</span>
            <span class="chip src">{src}</span>
            <span class="chip ext">{ext}</span>
          </div>
        </div>""")

    cards_html = "\n".join(cards) if cards else "<p>No records.</p>"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>FX News Analysis</title>
<style>
  :root {{ color-scheme: light dark; }}
  * {{ box-sizing: border-box; }}
  body {{
    font-family: -apple-system, Segoe UI, Roboto, Helvetica, Arial, sans-serif;
    margin: 0; background: #0f1115; color: #e6e6e6; line-height: 1.5;
  }}
  header {{
    padding: 28px 32px; border-bottom: 1px solid #222;
    display: flex; align-items: baseline; justify-content: space-between; flex-wrap: wrap; gap: 12px;
  }}
  header h1 {{ margin: 0; font-size: 22px; letter-spacing: .3px; }}
  header .gen {{ color: #888; font-size: 13px; }}
  .totals {{ display: flex; gap: 10px; padding: 20px 32px 4px; flex-wrap: wrap; }}
  .total {{ padding: 8px 14px; border-radius: 10px; font-size: 14px; font-weight: 600; color: #fff; }}
  .grid {{
    display: grid; gap: 16px; padding: 20px 32px 40px;
    grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  }}
  .card {{
    background: #171a21; border-radius: 12px; padding: 16px 18px;
    box-shadow: 0 1px 3px rgba(0,0,0,.4);
  }}
  .card-top {{ display: flex; align-items: center; justify-content: space-between; }}
  .pair {{ font-weight: 700; font-size: 15px; letter-spacing: .4px; }}
  .verdict {{ color: #fff; font-size: 12px; font-weight: 700; padding: 3px 10px; border-radius: 20px; }}
  .title {{ font-size: 15px; margin: 10px 0 6px; }}
  .title a {{ color: #cfe3ff; text-decoration: none; }}
  .title a:hover {{ text-decoration: underline; }}
  .summary {{ font-size: 13.5px; color: #c2c2c2; margin: 0 0 12px; }}
  .meta {{ display: flex; flex-wrap: wrap; gap: 6px; }}
  .chip {{ font-size: 11.5px; color: #cfcfcf; background: #232833; padding: 3px 9px; border-radius: 14px; }}
  .chip.src {{ color: #9ad; }}
  .chip.ext {{ color: #9a9; }}
  footer {{ padding: 20px 32px 40px; color: #666; font-size: 12px; }}
</style>
</head>
<body>
  <header>
    <h1>FX News Analysis</h1>
    <span class="gen">generated {generated} · {len(records)} items</span>
  </header>
  <div class="totals">
    <span class="total" style="background:{RESULT_COLORS['Buy']}">Buy: {counts['Buy']}</span>
    <span class="total" style="background:{RESULT_COLORS['Sell']}">Sell: {counts['Sell']}</span>
    <span class="total" style="background:{RESULT_COLORS['Neutral']}">Neutral: {counts['Neutral']}</span>
  </div>
  <div class="grid">
    {cards_html}
  </div>
  <footer>
    Prototype output — verdicts are model-generated and unvalidated. Not trading advice.
  </footer>
</body>
</html>"""


# ---------------------------------------------------------------------------
# PNG summary
# ---------------------------------------------------------------------------

def build_png(records: list[dict], out_path: str) -> bool:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.patches import Patch
    except ImportError:
        print("[warning] matplotlib not installed; skipping PNG. "
              "Install with: pip install matplotlib", file=sys.stderr)
        return False

    analysed = [r for r in records if r.get("analysis")]
    counts = {"Buy": 0, "Sell": 0, "Neutral": 0}
    for r in analysed:
        counts[r["analysis"].get("result", "Neutral")] = \
            counts.get(r["analysis"].get("result", "Neutral"), 0) + 1

    n_rows = len(records)
    fig_h = 2.4 + 0.55 * max(n_rows, 1)
    fig, (ax_bar, ax_tbl) = plt.subplots(
        2, 1, figsize=(11, fig_h),
        gridspec_kw={"height_ratios": [1, max(n_rows, 1) * 0.55 + 1]},
    )
    fig.patch.set_facecolor("#0f1115")

    # --- verdict bar ---
    labels = ["Buy", "Sell", "Neutral"]
    vals = [counts.get(l, 0) for l in labels]
    colors = [RESULT_COLORS[l] for l in labels]
    ax_bar.bar(labels, vals, color=colors)
    ax_bar.set_title("Verdict distribution", color="#e6e6e6", fontsize=13, pad=8)
    ax_bar.set_facecolor("#0f1115")
    for spine in ax_bar.spines.values():
        spine.set_color("#333")
    ax_bar.tick_params(colors="#bbb")
    for i, v in enumerate(vals):
        ax_bar.text(i, v + 0.02 * (max(vals) or 1), str(v),
                    ha="center", color="#e6e6e6", fontsize=11)
    ax_bar.set_ylim(0, (max(vals) or 1) * 1.25)

    # --- table ---
    ax_tbl.axis("off")
    header = ["Pair", "Verdict", "Impact", "Conf.", "Headline"]
    rows, cell_colors = [], []
    for r in records:
        a = r.get("analysis") or {}
        result = a.get("result", "N/A")
        conf = a.get("confidence")
        conf_str = f"{conf:.0%}" if isinstance(conf, (int, float)) else "—"
        headline = (r.get("headline", "") or "")[:60]
        rows.append([
            a.get("currency_pair", "—"),
            result,
            a.get("impact_level", "—"),
            conf_str,
            headline,
        ])
        rc = RESULT_COLORS.get(result, "#8a8a8a")
        cell_colors.append(["#171a21", rc, "#171a21", "#171a21", "#171a21"])

    if rows:
        tbl = ax_tbl.table(
            cellText=rows, colLabels=header, cellColours=cell_colors,
            colColours=["#232833"] * len(header),
            cellLoc="left", loc="center",
            colWidths=[0.11, 0.11, 0.15, 0.08, 0.55],
        )
        tbl.auto_set_font_size(False)
        tbl.set_fontsize(9.5)
        tbl.scale(1, 1.5)
        for (row, _col), cell in tbl.get_celld().items():
            cell.set_edgecolor("#2a2f3a")
            cell.get_text().set_color("#ffffff" if row == 0 else "#e6e6e6")
            if row == 0:
                cell.get_text().set_fontweight("bold")

    fig.suptitle("FX News Analysis — summary", color="#e6e6e6", fontsize=15, y=0.99)
    fig.text(0.5, 0.01,
             "Prototype output — model-generated, unvalidated. Not trading advice.",
             ha="center", color="#666", fontsize=8)
    fig.tight_layout(rect=[0, 0.02, 1, 0.97])
    fig.savefig(out_path, dpi=150, facecolor=fig.get_facecolor())
    plt.close(fig)
    return True


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Build HTML/PNG report from pipeline JSON.")
    parser.add_argument("input", help="path to the pipeline JSON output")
    parser.add_argument("--html", default="report.html", help="output HTML path")
    parser.add_argument("--png", default="report.png", help="output PNG path")
    parser.add_argument("--no-html", action="store_true", help="skip HTML output")
    parser.add_argument("--no-png", action="store_true", help="skip PNG output")
    args = parser.parse_args()

    records = _load(args.input)

    if not args.no_html:
        with open(args.html, "w", encoding="utf-8") as f:
            f.write(build_html(records))
        print(f"HTML dashboard -> {args.html}")

    if not args.no_png:
        if build_png(records, args.png):
            print(f"PNG summary    -> {args.png}")


if __name__ == "__main__":
    main()
