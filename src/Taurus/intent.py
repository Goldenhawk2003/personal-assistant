from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from Taurus.action import (
    TurnOnTVAction,
    TurnOffTVAction,
    MuteTVAction,
    ChangeTVVolumeAction,
    FireStickNavigationAction,
    MediaControlAction,
    StopOvenAction,
    OvenLightAction,
    GetOvenStatusAction,
    GetCalendarEventsAction,
    GetPortfolioValueAction,
    GetPortfolioAllocationAction,
    GetLatestEmailsAction,
    GetUnreadEmailsAction,
    UnsupportedAction,
    NoAction,
)


class PreheatOvenIntent(BaseModel):
    action: Literal["preheat_oven"]
    temperature_f: int | None = Field(
        default=None,
        ge=170,
        le=550,
    )


class SendEmailIntent(BaseModel):
    action: Literal["send_email"]
    recipient_email: str | None = None
    subject: str | None = None
    body: str | None = None
    attachment_paths: list[str] | None = None


class CreateCalendarEventIntent(BaseModel):
    action: Literal["create_calendar_event"]
    calendar_name: str | None = None
    title: str | None = None
    start: datetime | None = None
    end: datetime | None = None
    description: str | None = None

class ImportPortfolioIntent(BaseModel):
    action: Literal["import_portfolio"]

class OpenAppIntent(BaseModel):
    action: Literal["open_app"]
    app_name: str | None = None


class GetPositionIntent(BaseModel):
    action: Literal["get_position"]
    ticker: str | None = None

class GetPortfolioReturnsIntent(BaseModel):
    action: Literal["get_portfolio_returns"]


class GetTopPerformersIntent(BaseModel):
    action: Literal["get_top_performers"]

    direction: Literal["best", "worst"] = "best"

    metric: Literal[
        "percentage",
        "absolute",
    ] = "percentage"

    limit: int = Field(default=3, ge=1, le=20)


class GetCurrencyExposureIntent(BaseModel):
    action: Literal["get_currency_exposure"]


class GetCashBalanceIntent(BaseModel):
    action: Literal["get_cash_balance"]


class SearchEmailsIntent(BaseModel):
    action: Literal["search_emails"]
    query: str | None = None
    limit: int = Field(default=10, ge=1, le=50)



class NoActionIntent(BaseModel):
    action: Literal["no_action"]


class UnsupportedIntent(BaseModel):
    action: Literal["unsupported"]


class ReferenceIntent(BaseModel):
    action: Literal["reference"]

    target: Literal[
        "position",
        "email",
        "auto",
    ]

    index: int | None = Field(
        ge=1,
        strict=True,
    )

    metric: Literal[
        "summary",
        "weight",
        "pnl",
        "return_pct",
        "value",
        "book_value",
        "shares",
    ]

TaurusIntent = Annotated[
    TurnOnTVAction
    | TurnOffTVAction
    | MuteTVAction
    | ChangeTVVolumeAction
    | OpenAppIntent
    | FireStickNavigationAction
    | MediaControlAction
    | PreheatOvenIntent
    | StopOvenAction
    | OvenLightAction
    | GetOvenStatusAction
    | GetCalendarEventsAction
    | CreateCalendarEventIntent
    | SendEmailIntent
    | GetPortfolioValueAction
    | GetPositionIntent
    | GetPortfolioAllocationAction
    | GetPortfolioReturnsIntent
    | GetTopPerformersIntent
    | GetCurrencyExposureIntent
    | GetCashBalanceIntent
    | GetLatestEmailsAction
    | GetUnreadEmailsAction
    | SearchEmailsIntent
    | UnsupportedIntent
    | NoActionIntent
    | ImportPortfolioIntent
    | ReferenceIntent,
    Field(discriminator="action"),
]