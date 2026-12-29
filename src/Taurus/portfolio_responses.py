def number(value, suffix=""):
    if value is None:
        return "unavailable"

    return f"{value:,.2f}{suffix}"


def portfolio_reply(reader, action, *,memory=None,) -> str:
    name = action.action

    if name == "get_position":
        data = reader.get_position(action.ticker)
        if memory is not None:
            memory.facts["ticker"] = data["ticker"]

            field = memory.facts.get("field")

            if field and len(data["holdings"]) == 1:
                holding = data["holdings"][0]

                label = (
                    f"As of {data['report_date']} · "
                    f"{data['ticker']}"
                )

                if (
                    field == "weight"
                    and holding.get("WeightPct") is not None
                ):
                    return (
                        f"{label} weighs "
                        f"{holding['WeightPct']:.2f}% "
                        "of your portfolio."
                    )

                if (
                    field == "pnl"
                    and holding.get("UnrealizedPnL") is not None
                ):
                    pct = holding.get("ReturnPct")

                    suffix = (
                        ""
                        if pct is None
                        else f" ({pct:+.2f}%)"
                    )

                    return (
                        f"{label} unrealized P&L is "
                        f"{holding['UnrealizedPnL']:+,.2f} CAD"
                        f"{suffix}."
                    )
        if not data["found"]:
            return (
                f"I couldn't find {action.ticker} "
                "in your latest portfolio report."
            )

        lines = [
            (
                f"You own {holding['Shares']:g} units "
                f"of {data['ticker']}, worth "
                f"{number(holding['MarketValueCAD'], ' CAD')}.\n"
                f"Unrealized P&L: "
                f"{number(holding['UnrealizedPnL'], ' CAD')} "
                f"({number(holding['ReturnPct'], '%')}).\n"
                f"Portfolio weight: "
                f"{number(holding['WeightPct'], '%')}."
            )
            for holding in data["holdings"]
        ]

    elif name == "get_top_performers":
        data = reader.get_top_performers(
            limit=action.limit,
            direction=action.direction,
            metric=action.metric,
        )
        if memory is not None:
            memory.facts["tickers"] = [
                position["Ticker"]
                for position in data["performers"][:10]
            ]

        lines = [
            (
                f"{position['Ticker']} — "
                f"{number(position['ReturnPct'], '%')} | "
                f"{number(position['UnrealizedPnL'], ' CAD')}"
            )
            for position in data["performers"]
        ]

        metric = (
            "percentage return"
            if action.metric == "percentage"
            else "dollar profit or loss"
        )

        lines.insert(
            0,
            f"{action.direction.title()} performers by {metric}:",
        )

        if not data["performers"]:
            lines.append("No eligible holdings.")

    elif name == "get_portfolio_allocation":
        data = reader.get_portfolio_allocation()

        lines = [
            (
                f"{position['Ticker']} — "
                f"{position['WeightPct']:.2f}% | "
                f"{position['MarketValueCAD']:,.2f} CAD"
            )
            for position in data["allocation"]
        ]

    elif name == "get_currency_exposure":
        data = reader.get_currency_exposure()

        lines = [
            (
                f"{position['Currency']} — "
                f"{position['WeightPct']:.2f}% | "
                f"{position['MarketValueCAD']:,.2f} CAD"
            )
            for position in data["exposure"]
        ]

    elif name in {
        "get_portfolio_value",
        "get_portfolio_returns",
        "get_cash_balance",
    }:
        data = reader.get_portfolio_value()

        cash = number(data["cash_cad"], " CAD")
        pnl = number(data["unrealized_pnl_cad"], " CAD")
        pct = number(data["unrealized_return_pct"], "%")

        responses = {
            "get_cash_balance": (
                f"Your cash balance is {cash}."
            ),
            "get_portfolio_returns": (
                f"Your unrealized P&L is {pnl} ({pct})."
            ),
            "get_portfolio_value": (
                f"Your portfolio is worth "
                f"{data['market_value_cad']:,.2f} CAD, "
                f"including {cash} in cash."
            ),
        }

        lines = [responses[name]]

    else:
        raise ValueError(
            f"Unsupported portfolio action: {name}"
        )

    return "\n".join([
        f"As of {data['report_date']}",
        *lines,
    ])