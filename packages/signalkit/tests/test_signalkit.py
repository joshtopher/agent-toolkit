import pandas as pd
from signalkit import base, collect, describe
from signalkit.wikipedia import WikipediaViews, parse

ARTICLES = {"NVDA": "Nvidia", "AAPL": "Apple_Inc."}
PAYLOAD = {
    "items": [
        {"timestamp": "2020010100", "views": 100},
        {"timestamp": "2020010200", "views": 300},
    ]
}


def test_wikipedia_rows_use_the_next_day_as_public_date():
    rows = parse("NVDA", PAYLOAD)
    assert list(rows["date"]) == [pd.Timestamp("2020-01-02"), pd.Timestamp("2020-01-03")]
    assert list(rows["value"]) == [100.0, 300.0]


def test_collector_builds_urls_per_symbol_and_skips_unknown():
    urls = []

    def fake_get(url):
        urls.append(url)
        return PAYLOAD

    rows = WikipediaViews(ARTICLES, get=fake_get).fetch(
        pd.Timestamp("2010-01-01").date(), pd.Timestamp("2020-01-05").date(), ["NVDA", "ZZZ"]
    )
    assert len(urls) == 1 and "/Nvidia/daily/20150701" in urls[0]
    assert set(rows["symbol"]) == {"NVDA"}


def test_columns_only_show_what_was_public_by_each_day():
    rows = pd.DataFrame(
        {
            "date": pd.to_datetime(["2020-01-02", "2020-01-06", "2020-01-03"]),
            "symbol": ["AAA", "AAA", "*"],
            "field": ["sig_x_views", "sig_x_views", "sig_y_level"],
            "value": [1.0, 2.0, 9.0],
        }
    )
    index = pd.bdate_range("2020-01-01", "2020-01-07")
    cols = base.columns_for("AAA", rows, index)
    assert cols["sig_x_views"].isna().iloc[0]
    assert cols.loc["2020-01-03", "sig_x_views"] == 1.0
    assert cols.loc["2020-01-06", "sig_x_views"] == 2.0
    assert cols.loc["2020-01-07", "sig_y_level"] == 9.0
    assert "sig_x_views" not in base.columns_for("BBB", rows, index)


def test_one_missing_article_does_not_lose_the_others():
    def flaky(url):
        if "Nvidia" in url:
            raise OSError("HTTP Error 404: Not Found")
        return PAYLOAD

    c = WikipediaViews(ARTICLES, get=flaky)
    rows = c.fetch(
        pd.Timestamp("2020-01-01").date(), pd.Timestamp("2020-01-05").date(), ["NVDA", "AAPL"]
    )
    assert set(rows["symbol"]) == {"AAPL"} and "NVDA" in c.errors[0]


def test_saved_rows_stay_when_a_symbol_fails_today():
    old = pd.DataFrame(
        {
            "date": pd.to_datetime(["2020-01-02", "2020-01-02"]),
            "symbol": ["AAPL", "NVDA"],
            "field": ["views", "views"],
            "value": [1.0, 2.0],
        }
    )
    new = pd.DataFrame(
        {
            "date": pd.to_datetime(["2020-01-02", "2020-01-03"]),
            "symbol": ["NVDA", "NVDA"],
            "field": ["views", "views"],
            "value": [5.0, 6.0],
        }
    )
    merged = base.merge(old, new).sort_values(["symbol", "date"])
    assert list(merged["symbol"]) == ["AAPL", "NVDA", "NVDA"]
    assert list(merged["value"]) == [1.0, 5.0, 6.0]


def test_wikipedia_pauses_between_articles_and_retries_when_told_to_wait(monkeypatch):
    import urllib.error

    from signalkit import wikipedia

    waits = []
    rows = WikipediaViews(ARTICLES, get=lambda url: PAYLOAD, sleep=waits.append).fetch(
        pd.Timestamp("2020-01-01").date(), pd.Timestamp("2020-01-05").date(), ["NVDA", "AAPL"]
    )
    assert waits == [wikipedia.PAUSE_S] and set(rows["symbol"]) == {"NVDA", "AAPL"}

    calls = []

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b'{"items": []}'

    def fake_open(request, timeout):
        calls.append(1)
        if len(calls) < 3:
            raise urllib.error.HTTPError("u", 429, "Too Many Requests", {}, None)
        return Response()

    monkeypatch.setattr(wikipedia.urllib.request, "urlopen", fake_open)
    slept = []
    assert wikipedia._get("https://x", sleep=slept.append) == {"items": []}
    assert slept == [5, 15]


def test_unknown_names_are_skipped_and_columns_described(tmp_path):
    collectors = {"wiki": WikipediaViews(ARTICLES)}
    assert collect(["nope"], collectors, ["NVDA"], tmp_path) == ["nope: no such collector, skipped"]
    assert describe(["wiki", "nope"], collectors)[0].startswith("sig_wiki_views")


def test_failed_download_keeps_saved_data(tmp_path):
    base.save("wiki", parse("NVDA", PAYLOAD), tmp_path)

    def broken(url):
        raise OSError("down")

    lines = collect(["wiki"], {"wiki": WikipediaViews(ARTICLES, get=broken)}, ["NVDA"], tmp_path)
    assert "kept the saved data" in lines[0]
    assert len(pd.read_csv(tmp_path / "signals/wiki.csv")) == 2


def test_a_young_source_is_left_out_until_it_has_history(tmp_path):
    c = WikipediaViews(ARTICLES)
    base.save("wiki", parse("NVDA", PAYLOAD), tmp_path)
    assert describe(["wiki"], {"wiki": c}, tmp_path, still_collecting={"wiki"}) == []
    days = pd.date_range("2027-01-01", periods=200, freq="D")
    rows = pd.DataFrame({"date": days, "symbol": "*", "field": "views", "value": 1.0})
    base.save("wiki", rows, tmp_path)
    assert describe(["wiki"], {"wiki": c}, tmp_path, still_collecting={"wiki"})
