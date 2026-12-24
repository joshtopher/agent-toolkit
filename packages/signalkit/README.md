# signalkit

Outside data for anything that studies the past: each value is dated by the day it became
**public**, so a test on old data never sees something before the world could.

| Collector | What it measures | History | Key |
| --- | --- | --- | --- |
| `WikipediaViews` | Daily views of each symbol's Wikipedia article: public attention | from 2015 | none |
| `PolymarketFed` | [Polymarket](https://polymarket.com) odds that the Fed cuts or raises rates at its next meeting | from late 2022 | none |
| `CongressTrades` | Stock trades US House members filed in the last 30 days | from 2020 | none |
| `PizzaIndex` | How busy pizza places near the Pentagon are | whatever you save yourself | the feed now charges |

```python
from pathlib import Path

from signalkit import CongressTrades, WikipediaViews, collect, columns_for, load

collectors = {"wiki": WikipediaViews({"NVDA": "Nvidia"}), "congress": CongressTrades()}
print(collect(["wiki", "congress"], collectors, ["NVDA"]))  # saves signals/wiki.csv and so on

rows = load(["wiki", "congress"])
table = columns_for("NVDA", rows, my_dates)  # sig_wiki_views, sig_congress_buys_30d, ...
```

- On each date, a column holds the newest value published on or before that date.
- If a download fails, the saved file stays as it was.
- A new source is one small class: a name, its fields in plain words, and `fetch()`.
