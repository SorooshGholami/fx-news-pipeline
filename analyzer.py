"""
Stage 3: analyze a news article with the OpenAI Chat Completions API and
return a structured verdict (currency pair, summary, direction, impact).

Requires the OPENAI_API_KEY environment variable.
"""

import json
import os
import sys

from openai import OpenAI

DEFAULT_MODEL = "gpt-4o-mini"  # cheap, fast, supports JSON mode

SYSTEM_PROMPT = """You are a financial news analyst specializing in the forex market.
For the news article given to you, respond with ONLY a single JSON object (no markdown
fences, no extra prose) with exactly these fields:

{
  "currency_pair": "e.g. EUR/USD, or 'General' if not pair-specific",
  "title": "short title of the news",
  "summary": "at most 3 sentences summarizing the news",
  "result": "Buy | Sell | Neutral",
  "impact_level": "Very Low | Low | Low to Medium | Medium | Medium to High | High | Very High",
  "confidence": 0.0
}

Rules:
- Base "result" and "impact_level" strictly on the information in the article.
- If there is not enough information to judge direction, use "Neutral".
- "confidence" is your own confidence in this verdict, a float between 0 and 1.
"""

# characters of article text sent to the model; keeps token cost bounded
MAX_INPUT_CHARS = 6000


class Analyzer:
    def __init__(self, api_key: str | None = None, model: str = DEFAULT_MODEL):
        api_key = api_key or os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY is not set (env var or api_key argument).")
        self.client = OpenAI(api_key=api_key)
        self.model = model

    def analyze(self, headline: str, article_text: str) -> dict | None:
        user_content = f"Headline: {headline}\n\nArticle:\n{article_text[:MAX_INPUT_CHARS]}"
        try:
            completion = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_content},
                ],
                temperature=0.2,
                max_tokens=500,
                response_format={"type": "json_object"},
            )
        except Exception as e:
            print(f"[error] OpenAI call failed: {e}", file=sys.stderr)
            return None

        raw = completion.choices[0].message.content
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            print(f"[error] could not parse model output as JSON: {raw[:200]}", file=sys.stderr)
            return None


if __name__ == "__main__":
    # quick manual test with a canned snippet
    sample = (
        "The Federal Reserve held interest rates steady but signaled a possible "
        "cut in September as inflation cooled. The US dollar weakened against the "
        "euro following the announcement."
    )
    analyzer = Analyzer()
    print(json.dumps(analyzer.analyze("Fed holds rates, signals September cut", sample), indent=2))
