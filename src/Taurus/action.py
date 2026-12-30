from typing import Literal
from pydantic import BaseModel, Field, EmailStr
from datetime import date, datetime
from typing import Annotated
from pydantic import RootModel, Field
# --------------------
# Television
# --------------------

class TurnOnTVAction(BaseModel):
    action: Literal["turn_on_tv"]


class TurnOffTVAction(BaseModel):
    action: Literal["turn_off_tv"]


class MuteTVAction(BaseModel):
    action: Literal["mute_tv"]


class ChangeTVVolumeAction(BaseModel):
    action: Literal["change_tv_volume"]
    direction: Literal["up", "down"]
    amount: int = Field(default=1, ge=1, le=100)


# --------------------
# Fire Stick
# --------------------

class OpenAppAction(BaseModel):
    action: Literal["open_app"]
    app_name: str


class FireStickNavigationAction(BaseModel):
    action: Literal["firestick_navigation"]
    direction: Literal[
        "up",
        "down",
        "left",
        "right",
        "select",
        "back",
        "home",
    ]


class MediaControlAction(BaseModel):
    action: Literal["media_control"]
    command: Literal["play_pause", "pause", "next", "previous"]

# --------------------
# Oven
# --------------------

class PreheatOvenAction(BaseModel):
    action: Literal["preheat_oven"]
    temperature_f: int = Field(ge=170, le=550)


class StopOvenAction(BaseModel):
    action: Literal["stop_oven"]


class GetOvenStatusAction(BaseModel):
    action: Literal["get_oven_status"]

class OvenLightAction(BaseModel):
    action: Literal["oven_light"]
    state: Literal["on", "off"]


# --------------------
# Calendar
# --------------------

class GetCalendarEventsAction(BaseModel):
    action: Literal["get_calendar_events"]
    calendar_name: str | None = None
    days: int = Field(default=7, ge=1, le=365)
    start_date: date | None = None


class CreateCalendarEventAction(BaseModel):
    action: Literal["create_calendar_event"]
    calendar_name: str
    title: str
    start: datetime
    end: datetime
    description: str | None = None


# --------------------
# Email
# --------------------

class SendEmailAction(BaseModel):
    action: Literal["send_email"]
    recipient_email: EmailStr
    subject: str
    body: str
    attachment_paths: list[str] | None = None

class GetLatestEmailsAction(BaseModel):
    action: Literal["get_latest_emails"]
    limit: int = Field(default=10, ge=1, le=50)

class GetUnreadEmailsAction(BaseModel):
    action: Literal["get_unread_emails"]
    limit: int = Field(default=10, ge=1, le=50)


class SearchEmailsAction(BaseModel):
    action: Literal["search_emails"]
    query: str
    limit: int = Field(default=10, ge=1, le=50)


class ListedEmailAction(BaseModel):
    action: Literal["listed_email"]
    index: int = Field(ge=1, le=10)
    summarize: bool = False
# --------------------
# Portfolio
# --------------------

class ImportPortfolioAction(BaseModel):
    action: Literal["import_portfolio"]

class ImportPortfolioIntent(BaseModel):
    action: Literal["import_portfolio"]

class GetPortfolioValueAction(BaseModel):
    action: Literal["get_portfolio_value"]


class GetPositionAction(BaseModel):
    action: Literal["get_position"]
    ticker: str


class GetPortfolioAllocationAction(BaseModel):
    action: Literal["get_portfolio_allocation"]

class GetPortfolioReturnsAction(BaseModel):
    action: Literal["get_portfolio_returns"]


class GetTopPerformersAction(BaseModel):
    action: Literal["get_top_performers"]

    direction: Literal["best", "worst"] = "best"

    metric: Literal[
        "percentage",
        "absolute",
    ] = "percentage"

    limit: int = Field(default=3, ge=1, le=20)


class GetCurrencyExposureAction(BaseModel):
    action: Literal["get_currency_exposure"]

class GetCashBalanceAction(BaseModel):
    action: Literal["get_cash_balance"]
# --------------------
# Thermostat - later
# --------------------

class SetThermostatTemperatureAction(BaseModel):
    action: Literal["set_thermostat_temperature"]
    temperature_c: float = Field(ge=10, le=30)


class SetThermostatModeAction(BaseModel):
    action: Literal["set_thermostat_mode"]
    mode: Literal["heat", "cool", "auto", "off"]


class SetThermostatFanAction(BaseModel):
    action: Literal["set_thermostat_fan"]
    speed: Literal["auto", "low", "medium", "high"]

class ClarificationAction(BaseModel):
    action: Literal["clarification"]
    question: str

class UnsupportedAction(BaseModel):
    action: Literal["unsupported"]
    reason: str

class NoAction(BaseModel):
    action: Literal["no_action"]
    reason: str

TaurusAction = Annotated[
    TurnOnTVAction
    | TurnOffTVAction
    | MuteTVAction
    | ChangeTVVolumeAction
    | OpenAppAction
    | FireStickNavigationAction
    | MediaControlAction
    | PreheatOvenAction
    | StopOvenAction
    | OvenLightAction
    | GetOvenStatusAction
    | GetCalendarEventsAction
    | CreateCalendarEventAction
    | SendEmailAction
    | GetPortfolioValueAction
    | GetPositionAction
    | GetPortfolioAllocationAction
    | GetLatestEmailsAction
    | GetUnreadEmailsAction
    | SearchEmailsAction
    | ClarificationAction
    | UnsupportedAction
    | GetPortfolioReturnsAction
    | GetTopPerformersAction
    | GetCurrencyExposureAction
    | GetCashBalanceAction
    | ImportPortfolioAction
    | ListedEmailAction
    | NoAction,
    Field(discriminator="action"),
]

PORTFOLIO_READS = frozenset({
    "get_portfolio_value",
    "get_position",
    "get_portfolio_allocation",
    "get_portfolio_returns",
    "get_top_performers",
    "get_currency_exposure",
    "get_cash_balance",
})