"""Daily Wikipedia page views for each symbol's article: a measure of public attention."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from datetime import date, timedelta

import pandas as pd

from signalkit.base import Collector

API = (
    "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/"
    "all-access/user/{article}/daily/{start}00/{end}00"
)
USER_AGENT = "signalkit/0.1"
FIRST_DAY = date(2015, 7, 1)  # the API's daily data starts here
PAUSE_S = 1.0  # between articles, so Wikimedia doesn't turn us away
RETRY_WAITS_S = (5, 15, 45)  # waits after "too many requests"


def _get(url: str, sleep=time.sleep) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for wait in (*RETRY_WAITS_S, None):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code != 429 or wait is None:
                raise
            sleep(wait)
    raise RuntimeError("unreachable")


def parse(symbol: str, payload: dict) -> pd.DataFrame:
    """Views for day d count once day d is over, so the public date is d + 1."""
    rows = []
    for item in payload.get("items", []):
        day = pd.Timestamp(item["timestamp"][:8])
        rows.append(
            {
                "date": day + timedelta(days=1),
                "symbol": symbol,
                "field": "views",
                "value": float(item["views"]),
            }
        )
    return pd.DataFrame(rows, columns=["date", "symbol", "field", "value"])


class WikipediaViews(Collector):
    """articles: {symbol: article title as it appears in the page's address}."""

    def __init__(self, articles: dict[str, str], get=_get, pause=PAUSE_S, sleep=time.sleep):
        super().__init__(
            name="wiki",
            description="daily English Wikipedia page views of the company's article",
            history="from July 2015, free, no key",
            fields={"views": "page views on the previous day (attention, not sentiment)"},
        )
        self.articles = articles
        self._get = get
        self._pause = pause
        self._sleep = sleep

    def fetch(self, start: date, end: date, symbols: list[str]) -> pd.DataFrame:
        start = max(start, FIRST_DAY)
        frames, self.errors = [], []
        first = True
        for symbol in symbols:
            article = self.articles.get(symbol)
            if not article:
                continue
            if not first:
                self._sleep(self._pause)
            first = False
            url = API.format(
                article=article, start=start.strftime("%Y%m%d"), end=end.strftime("%Y%m%d")
            )
            try:
                frames.append(parse(symbol, self._get(url)))
            except Exception as exc:  # one missing article shouldn't lose the others
                self.errors.append(f"{symbol} ({article}): {str(exc)[:80]}")
        if not frames and self.errors:
            raise RuntimeError("; ".join(self.errors))
        return pd.concat(frames, ignore_index=True) if frames else parse("", {})
