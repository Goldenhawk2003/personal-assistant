import re

from datetime import date
from io import BytesIO
from pathlib import Path

import numpy as np
import pandas as pd

from sqlalchemy import text


FIELDS = {
    "Symbol": "Ticker",
    "MIC": "MIC",
    "Quantity": "Shares",
    "Market Price": "Quote",
    "Market Price Currency": "Currency",
    "Book Value (CAD)": "Book Value",
}


def report_date(path: Path) -> date:
    match = re.fullmatch(
        r"holdings-report-(\d{4}-\d{2}-\d{2})\.csv",
        path.name,
    )

    if not match:
        raise ValueError(
            f"Unexpected report name: {path.name}"
        )

    return date.fromisoformat(match[1])


def latest(folder: Path) -> Path:
    files = [
        path
        for path in Path(folder).glob(
            "holdings-report-*.csv"
        )
        if path.is_file()
    ]

    if not files:
        raise FileNotFoundError(
            "No holdings reports found."
        )

    return max(files, key=report_date)


def parse_report(path: Path, raw: bytes) -> pd.DataFrame:
    if not raw.strip():
        raise ValueError("Empty CSV.")

    data = pd.read_csv(
        BytesIO(raw),
        dtype=str,
        keep_default_na=False,
    )

    missing = FIELDS.keys() - set(data.columns)

    if missing:
        raise ValueError(
            "Missing columns: "
            + ", ".join(sorted(missing))
        )

    data = data.apply(
        lambda column: column.str.strip()
    ).replace("", np.nan)

    account_columns = {
        "Account Name",
        "Account Type",
        "Account Classification",
        "Account Number",
    }

    holding_columns = [
        column
        for column in data.columns
        if column not in account_columns
    ]

    data = data.dropna(
        how="all",
        subset=holding_columns,
    )

    if data.empty:
        raise ValueError("No holdings found.")

    data = data[list(FIELDS)].rename(
        columns=FIELDS
    )

    for column in ("Ticker", "Currency", "MIC"):
        data[column] = (
            data[column]
            .astype("string")
            .str.upper()
        )

    if data["Ticker"].isna().any():
        raise ValueError("Missing portfolio ticker.")

    if not data["Currency"].isin(["CAD", "USD"]).all():
        raise ValueError(
            "Missing or unsupported currency."
        )

    for column in ("Shares", "Quote", "Book Value"):
        values = pd.to_numeric(
            data[column],
            errors="coerce",
        )

        checked = (
            values[data[column].notna()]
            if column == "Book Value"
            else values
        )

        if not np.isfinite(checked).all():
            raise ValueError(
                f"Missing or invalid {column}."
            )

        data[column] = values

    if (data["Quote"] < 0).any():
        raise ValueError("Negative market price.")

    data["Date"] = report_date(path)

    return data


def current(connection) -> date | None:
    value = connection.execute(
        text("""
            SELECT MAX(`Date`)
            FROM portfolio_history_v2
        """)
    ).scalar()

    if value is None:
        return None

    return date.fromisoformat(str(value)[:10])