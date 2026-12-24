"""Outside data as dated signals: public attention, betting odds, disclosures and more.

A collector is plain code that downloads one source into rows of date, symbol, field, value.
`date` is the day the information became PUBLIC, not the day it happened, so anything tested on
it never sees something before the world could. `symbol` is a ticker, or "*" for data about
everything.
"""

from signalkit.base import COLUMNS, SIGNALS_DIR, Collector, columns_for, load, load_raw, merge, save
from signalkit.collect import collect, describe, has_enough_history
from signalkit.congress import CongressTrades
from signalkit.pizza import PizzaIndex
from signalkit.polymarket import PolymarketFed
from signalkit.wikipedia import WikipediaViews

__all__ = [
    "COLUMNS",
    "SIGNALS_DIR",
    "Collector",
    "CongressTrades",
    "PizzaIndex",
    "PolymarketFed",
    "WikipediaViews",
    "collect",
    "columns_for",
    "describe",
    "has_enough_history",
    "load",
    "load_raw",
    "merge",
    "save",
]
__version__ = "0.1.0"
