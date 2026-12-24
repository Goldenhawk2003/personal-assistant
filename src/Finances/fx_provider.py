import datetime as dt
import math

import yfinance as yf

from functools import lru_cache


class FXProvider:

    TICKERS = {
        ("USD", "CAD"): "CAD=X",
    }

    @lru_cache(maxsize=128)
    def get_rate(
        self,
        source: str,
        target: str,
        date: dt.date,
    ) -> float:

        source = source.upper()
        target = target.upper()

        if source == target:
            return 1.0

        ticker = self.TICKERS.get((source, target))

        if ticker is None:
            raise ValueError(
                f"Unsupported currency pair: {source}/{target}"
            )

        history = yf.Ticker(ticker).history(
            start=date - dt.timedelta(days=7),
            end=date + dt.timedelta(days=1),
            interval="1d",
            auto_adjust=False,
        )

        if history.empty:
            raise ValueError(
                f"No FX data available for {source}/{target}"
            )

        prices = history["Close"].dropna()
        prices = prices[prices.index.date <= date]

        if prices.empty:
            raise ValueError(
                f"No valid FX rate available for {date}"
            )

        rate = float(prices.iloc[-1])

        if not math.isfinite(rate) or rate <= 0:
            raise ValueError("Invalid FX rate.")

        return rate