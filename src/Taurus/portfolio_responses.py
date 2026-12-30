def number(value, suffix=""):
    if value is None:
        return "unavailable"

    return f"{value:,.2f}{suffix}"


METRICS = {
    "value": ("Market value", "MarketValueCAD", " CAD"),
    "book_value": ("Book value", "BookValueCAD", " CAD"),
    "return_pct": ("Unrealized return", "ReturnPct", "%"),
    "weight": ("Portfolio weight", "WeightPct", "%"),
}


def holding_text(ticker, holding, field):
    if field in METRICS:
        label, key, suffix = METRICS[field]

        return (
            f"{ticker} — {label}: "
            f"{number(holding.get(key), suffix)}"
        )

    shares = holding["Shares"]
    units = "unit" if shares == 1 else "units"

    if field == "shares":
        return (
            f"You own {shares:,.10g} "
            f"{units} of {ticker}."
        )

    pnl = number(holding.get("UnrealizedPnL"), " CAD")
    pct = number(holding.get("ReturnPct"), "%")

    if field == "pnl":
        return (
            f"{ticker} — Unrealized P&L: "
            f"{pnl} ({pct})."
        )

    return (
        f"You own {shares:,.10g} {units} of {ticker}, worth "
        f"{number(holding['MarketValueCAD'], ' CAD')}.\n"
        f"Unrealized P&L: {pnl} ({pct}).\n"
        f"Portfolio weight: "
        f"{number(holding.get('WeightPct'), '%')}."
    )


def portfolio_reply(reader, action, *, memory=None) -> str:
    name = action.action

    facts = memory.facts if memory is not None else {}

    # --------------------
    # Individual position
    # --------------------

    if name == "get_position":
        data = reader.get_position(action.ticker)

        if not data["found"] or not data["holdings"]:
            return (
                f"I couldn't find {action.ticker} "
                "in your latest portfolio report."
            )

        ticker = data["ticker"]

        facts["ticker"] = ticker

        lines = [
            holding_text(
                ticker,
                holding,
                facts.get("field"),
            )
            for holding in data["holdings"]
        ]

    # --------------------
    # Best / worst performers
    # --------------------

    elif name == "get_top_performers":
        data = reader.get_top_performers(
            limit=action.limit,
            direction=action.direction,
            metric=action.metric,
        )

        rows = data["performers"]

        facts["tickers"] = [
            row["Ticker"]
            for row in rows
        ]

        metric = (
            "percentage return"
            if action.metric == "percentage"
            else "dollar profit or loss"
        )

        lines = [
            f"{action.direction.title()} "
            f"performers by {metric}:"
        ]

        for index, row in enumerate(rows, 1):
            lines.append(
                f"{index}. {row['Ticker']} — "
                f"{number(row['ReturnPct'], '%')} | "
                f"{number(row['UnrealizedPnL'], ' CAD')}"
            )

        if not rows:
            lines.append("No eligible holdings.")

    # --------------------
    # Allocation and exposure
    # --------------------

    elif name in {
        "get_portfolio_allocation",
        "get_currency_exposure",
    }:
        if name == "get_portfolio_allocation":
            data = reader.get_portfolio_allocation()

            rows = data["allocation"]
            key = "Ticker"

            facts["tickers"] = [
                row[key]
                for row in rows
            ]

        else:
            data = reader.get_currency_exposure()

            rows = data["exposure"]
            key = "Currency"

        lines = [
            (
                f"{row[key]} — "
                f"{number(row['WeightPct'], '%')} | "
                f"{number(row['MarketValueCAD'], ' CAD')}"
            )
            for row in rows
        ]

    # --------------------
    # Portfolio summary
    # --------------------

    elif name in {
        "get_portfolio_value",
        "get_portfolio_returns",
        "get_cash_balance",
    }:
        data = reader.get_portfolio_value()

        if name == "get_portfolio_returns":
            pnl = number(
                data["unrealized_pnl_cad"],
                " CAD",
            )

            pct = number(
                data["unrealized_return_pct"],
                "%",
            )

            lines = [
                f"Your unrealized P&L is {pnl} ({pct})."
            ]

        elif name == "get_cash_balance":
            cash = number(data["cash_cad"], " CAD")

            lines = [
                f"Your cash balance is {cash}."
            ]

        else:
            value = number(
                data["market_value_cad"],
                " CAD",
            )

            cash = number(data["cash_cad"], " CAD")

            lines = [
                f"Your portfolio is worth {value}, "
                f"including {cash} in cash."
            ]

    else:
        raise ValueError(
            f"Unsupported portfolio action: {name}"
        )

    return "\n".join([
        f"As of {data['report_date']}",
        *lines,
    ])