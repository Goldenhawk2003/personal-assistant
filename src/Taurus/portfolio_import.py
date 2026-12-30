from threading import Lock

from sqlalchemy.exc import SQLAlchemyError

from Finances.reports import (
    current,
    latest,
    parse_report,
    report_date,
)

from Taurus.action import ImportPortfolioAction
from Taurus.follow_up_resolver import Turn


LOCK = Lock()


def register_import(
    session,
    reader,
    *,
    live=False,
):

    def match(text, words):
        if words.rstrip(".!?") in {
            "update my portfolio",
            "import my latest holdings report",
        }:
            return ImportPortfolioAction(
                action="import_portfolio"
            )

    def prepare(action):
        try:
            path = latest(reader.directory)

            day = report_date(path)

            with reader.engine.connect() as connection:
                previous = current(connection)

            if previous and day <= previous:
                return Turn(
                    "no_action",
                    f"Database already current through "
                    f"{previous}.",
                )

            raw = path.read_bytes()

            data = parse_report(path, raw)

        except SQLAlchemyError:
            return Turn(
                "error",
                "Could not check the portfolio database.",
            )

        except (OSError, ValueError) as exc:
            return Turn(
                "invalid",
                f"Cannot import: {exc}",
            )

        mode = "LIVE" if live else "DRY RUN"

        prompt = (
            f"{mode} — {path.name}\n"
            f"Holdings found: {len(data)}\n"
            f"Current report: {previous or 'none'}\n"
            f"New report: {day}\n"
            "Confirm or cancel?"
        )

        return (
            action,
            (path, raw, previous),
            prompt,
        )

    def run(action, path, raw, previous):
        with LOCK:

            # Ensure the reviewed report hasn't changed.
            if (
                latest(reader.directory) != path
                or path.read_bytes() != raw
            ):
                return (
                    "The report changed after your review. "
                    "Please request another import."
                )

            data = parse_report(path, raw)

            with reader.engine.begin() as connection:

                if current(connection) != previous:
                    return (
                        "The portfolio has changed. "
                        "Please request another import."
                    )

                if not live:
                    return (
                        f"DRY RUN: Would import "
                        f"{len(data)} rows. Nothing saved."
                    )

                data.to_sql(
                    name="portfolio_history_v2",
                    con=connection,
                    if_exists="append",
                    index=False,
                )

            session.memory.clear()

            return (
                "Portfolio updated successfully.\n"
                f"Report date: {report_date(path)}\n"
                f"Rows imported: {len(data)}"
            )

    session.register_handler(
        {"import_portfolio"},
        run,
        match=match,
        prepare=prepare,
        kind="import",
    )