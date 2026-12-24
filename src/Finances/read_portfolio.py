from importlib.metadata import files
import pathlib
import pandas as pd
import numpy as np
import csv
import datetime as dt
from sqlalchemy import create_engine, text
import os
from dotenv import load_dotenv
from Finances.fx_provider import FXProvider
from typing import Literal
load_dotenv()

class PortfolioReader:
    def __init__(self):
        self.directory = pathlib.Path(
            r"C:\Users\ammar\OneDrive\Documents\TFSA_Portfolios"
        )
        self.engine = create_engine(
            os.environ["JARVIS_PORTFOLIO_DB_URL"]
        )
        self.fx_provider = FXProvider()

    def save_to_db(self, data: pd.DataFrame) -> None:
        data = data.copy()

        if data.empty:
            raise ValueError("Cannot save an empty portfolio.")

        if data["Date"].isna().any() or data["Date"].nunique() != 1:
            raise ValueError("Expected exactly one report date.")

        report_date = data["Date"].iloc[0]

        for column in ("Shares", "Quote", "Book Value"):
            data[column] = pd.to_numeric(
                data[column],
                errors="raise",
            )

        if not np.isfinite(data[["Shares", "Quote"]]).all().all():
            raise ValueError("Invalid quantities or prices.")

        for column in ("Ticker", "Currency"):
            if data[column].isna().any() or data[column].astype(
                str
            ).str.strip().eq("").any():
                raise ValueError(f"Missing portfolio field: {column}")

        with self.engine.begin() as connection:
            connection.execute(
                text("""
                    DELETE FROM portfolio_history_v2
                    WHERE `Date` = :report_date
                """),
                {"report_date": report_date},
            )

            data.to_sql(
                name="portfolio_history_v2",
                con=connection,
                if_exists="append",
                index=False,
            )

        print(
            f"Saved {len(data)} positions for {report_date}."
        )

    def read_portfolio(self,save: bool = False, file_path: pathlib.Path | None = None) -> pd.DataFrame:
        if file_path is not None:
            latest_file = pathlib.Path(file_path)

        if not latest_file.is_file():
            raise FileNotFoundError(latest_file)

        else:
            files = list(
                self.directory.glob("holdings-report-*.csv")
            )

        if not files:
            raise FileNotFoundError(
                f"No holdings reports found in {self.directory}"
            )

        latest_file = max(
            files,
            key=lambda file: dt.date.fromisoformat(
                file.stem.removeprefix("holdings-report-")
            ),
        )

        try:
            columns = [
            "Symbol",
            "Market Price Currency",
            "Quantity",
            "Market Price",
            "Book Value (CAD)",
            "MIC",
            ]

            data = pd.read_csv(
                latest_file,
                keep_default_na=False,
            )

            data = data.replace(r"^\s*$", np.nan, regex=True)

            print(f"Rows before filtering: {len(data)}")

            # Identify rows with no investment information
            account_columns = [
                "Account Name",
                "Account Type",
                "Account Classification",
                "Account Number",
            ]

            holding_columns = [
                column for column in data.columns
                if column not in account_columns
            ]
            data = data.dropna(
                subset=holding_columns,
                how="all",
            ).copy()

            print(f"Rows after filtering: {len(data)}")

            if data.empty:
                raise ValueError(
                    f"No holdings found in {latest_file.name}"
                )

            data = data[columns].copy()
            data = data.rename(
                columns={
                    "Symbol": "Ticker",
                    "MIC": "MIC",
                    "Quantity": "Shares",
                    "Market Price": "Quote",
                    "Market Price Currency": "Currency",
                    "Book Value (CAD)": "Book Value",
                }
            )

            
            report_date = dt.datetime.strptime(
                latest_file.stem.replace("holdings-report-", ""),
                "%Y-%m-%d"
            ).date()
            
            data["Date"] = report_date
            data = data[
    [
        "Ticker",
        "MIC",
        "Shares",
        "Quote",
        "Currency",
        "Book Value",
        "Date",
    ]
].copy()
            if save:
                self.save_to_db(data)
            return data

        except Exception as e:
            raise ValueError(
                f"An error occurred while reading {latest_file}: {e}"
            ) from e

    def _get_positions(self) -> pd.DataFrame:
        query = text("""
            SELECT
                `Date`,
                Ticker,
                MIC,
                Currency,
                SUM(Shares) AS Shares,
                SUM(Shares * Quote) AS Value,
                CASE
                    WHEN COUNT(`Book Value`) = COUNT(*)
                    THEN SUM(`Book Value`)
                    ELSE NULL
                END AS BookValueCAD
            FROM latest_portfolio_v2
            GROUP BY
                `Date`,
                Ticker,
                MIC,
                Currency
        """.replace("\\`", "`"))

        with self.engine.connect() as connection:
            positions = pd.read_sql(query, connection)

        if positions.empty:
            raise ValueError("No portfolio data available.")

        return positions

    def get_portfolio_value(self) -> dict:
        positions = self._get_enriched_positions()

        investments = positions[~positions["IsCash"]]
        cash = positions[positions["IsCash"]]

        total_value = positions["MarketValueCAD"].sum()
        invested_value = investments["MarketValueCAD"].sum()
        cash_value = cash["MarketValueCAD"].sum()

        book_value = investments["BookValueCAD"].sum(
            min_count=len(investments) or 1
        )

        valid = pd.notna(book_value) and np.isfinite(book_value)

        pnl = (
            invested_value - book_value
            if valid
            else None
        )

        return_pct = (
            pnl / book_value * 100
            if valid and book_value > 0
            else None
        )

        return {
            "report_date": positions["Date"].iloc[0].isoformat(),
            "positions": len(investments),
            "market_value_cad": round(float(total_value), 2),
            "invested_value_cad": round(float(invested_value), 2),
            "cash_cad": round(float(cash_value), 2),
            "book_value_cad": (
                round(float(book_value), 2) if valid else None
            ),
            "unrealized_pnl_cad": (
                round(float(pnl), 2) if pnl is not None else None
            ),
            "unrealized_return_pct": (
                round(float(return_pct), 2)
                if return_pct is not None
                else None
            ),
        }
    def get_position(self, ticker: str) -> dict:
        positions = self._get_enriched_positions()

        ticker = ticker.strip().upper()

        matches = positions[
            positions["Ticker"] == ticker
        ]

        if matches.empty:
            return {
                "ticker": ticker,
                "found": False,
            }

        columns = [
            "MIC",
            "Currency",
            "Shares",
            "FXRate",
            "MarketValueCAD",
            "BookValueCAD",
            "UnrealizedPnL",
            "ReturnPct",
            "WeightPct",
            "IsCash",
        ]

        holdings = matches[columns].round({
            "MarketValueCAD": 2,
            "BookValueCAD": 2,
            "UnrealizedPnL": 2,
            "ReturnPct": 2,
            "WeightPct": 2,
        })

        holdings = holdings.astype(object).where(
            holdings.notna(),
            None,
        )

        return {
            "ticker": ticker,
            "found": True,
            "report_date": positions["Date"].iloc[0].isoformat(),
            "holdings": holdings.to_dict(orient="records"),
        }
    def get_portfolio_allocation(self) -> dict:
        positions = self._get_enriched_positions()

        allocation = positions[
            [
                "Ticker",
                "Currency",
                "MarketValueCAD",
                "WeightPct",
                "IsCash",
            ]
        ].copy()

        allocation = allocation.sort_values(
            "WeightPct",
            ascending=False,
        )

        return {
            "report_date": positions["Date"].iloc[0].isoformat(),
            "allocation": allocation.round(2).to_dict(
                orient="records"
            ),
        }
    def import_historical_portfolios(
    self,
    save: bool = False,
) -> None:
        files = sorted(
            self.directory.glob("holdings-report-*.csv")
        )

        if not files:
            raise FileNotFoundError("No portfolio reports found.")

        successful = 0
        failed = 0

        for file in files:
            try:
                data = self.read_portfolio(
                    file_path=file,
                    save=save,
                )

                print(
                    f"[OK] {file.name} | "
                    f"{len(data)} holdings"
                )

                successful += 1

            except Exception as error:
                print(f"[FAILED] {file.name} | {error}")
                failed += 1

        print("\nIMPORT SUMMARY")
        print(f"Total files: {len(files)}")
        print(f"Successful: {successful}")
        print(f"Failed: {failed}")
        print(f"Save enabled: {save}")

    def get_available_dates(self) -> list[str]:
        query = text("""
            SELECT DISTINCT `Date`
            FROM portfolio_history_v2
            ORDER BY `Date` DESC
        """)

        with self.engine.connect() as connection:
            dates = connection.execute(query).scalars().all()

        return [date.isoformat() for date in dates]

    def _get_enriched_positions(self) -> pd.DataFrame:

        positions = self._get_positions().copy()

        report_date = positions["Date"].iloc[0]

        if isinstance(report_date, dt.datetime):
            report_date = report_date.date()

        rates = {
            currency: self.fx_provider.get_rate(
                source=currency,
                target="CAD",
                date=report_date,
            )
            for currency in positions["Currency"].unique()
        }

        positions["FXRate"] = positions["Currency"].map(rates)

        positions["MarketValueCAD"] = (
            positions["Value"] * positions["FXRate"]
        )

        positions["UnrealizedPnL"] = (
            positions["MarketValueCAD"]
            - positions["BookValueCAD"]
        )

        positions["ReturnPct"] = (
            positions["UnrealizedPnL"]
            / positions["BookValueCAD"].replace(0, np.nan)
            * 100
        )

        total_value = positions["MarketValueCAD"].sum()

        if total_value <= 0:
            raise ValueError("Invalid total portfolio value.")

        positions["WeightPct"] = (
            positions["MarketValueCAD"]
            / total_value
            * 100
        )

        positions["IsCash"] = (
            positions["Ticker"].eq(positions["Currency"])
            & positions["MIC"].fillna("").eq("")
        )

        positions.loc[
            positions["IsCash"],
            ["ReturnPct", "UnrealizedPnL"],
        ] = np.nan

        return positions.sort_values(
            "MarketValueCAD",
            ascending=False,
        )

    def get_top_performers(
    self,
    limit: int = 3,
    direction: Literal["best", "worst"] = "best",
    metric: Literal["percentage", "absolute"] = "percentage",
) -> dict:

        if limit < 1:
            raise ValueError("Limit must be positive.")

        if direction not in ("best", "worst"):
            raise ValueError("Invalid direction.")

        positions = self._get_enriched_positions()

        investments = positions[
            ~positions["IsCash"]
        ].copy()

        sort_column = {
            "percentage": "ReturnPct",
            "absolute": "UnrealizedPnL",
        }[metric]

        investments = investments.dropna(
            subset=[sort_column]
        )

        performers = investments.sort_values(
            sort_column,
            ascending=direction == "worst",
        ).head(limit)

        result = performers[
            [
                "Ticker",
                "MarketValueCAD",
                "UnrealizedPnL",
                "ReturnPct",
                "WeightPct",
            ]
        ].round(2)

        result = result.astype(object).where(
            result.notna(),
            None,
        )

        return {
            "report_date": positions["Date"].iloc[0].isoformat(),
            "direction": direction,
            "metric": metric,
            "performers": result.to_dict(orient="records"),
        }

    def get_currency_exposure(self) -> dict:
        positions = self._get_enriched_positions()

        exposure = (
            positions.groupby("Currency", as_index=False)[
                ["MarketValueCAD", "WeightPct"]
            ]
            .sum()
            .sort_values("WeightPct", ascending=False)
        )

        return {
            "report_date": positions["Date"].iloc[0].isoformat(),
            "exposure": exposure.round(2).to_dict(
                orient="records"
            ),
        }