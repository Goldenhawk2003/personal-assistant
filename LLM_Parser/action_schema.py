from typing import Literal, Annotated
from datetime import datetime

from pydantic import BaseModel, Field, EmailStr, RootModel, field_validator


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


class OpenAppAction(BaseModel):
    action: Literal["open_app"]
    app_name: str

    @field_validator("app_name")
    @classmethod
    def normalize_app_name(cls, value: str):
        return value.strip().lower()


class PreheatOvenAction(BaseModel):
    action: Literal["preheat_oven"]
    temperature_f: int = Field(ge=170, le=550)


class StopOvenAction(BaseModel):
    action: Literal["stop_oven"]


class OvenLightAction(BaseModel):
    action: Literal["oven_light"]
    state: Literal["on", "off"]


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


class GetPortfolioValueAction(BaseModel):
    action: Literal["get_portfolio_value"]


class GetPositionAction(BaseModel):
    action: Literal["get_position"]
    ticker: str

class CreateCalendarEventAction(BaseModel):
    action: Literal["create_calendar_event"]
    calendar_name: str
    title: str
    start: datetime
    end: datetime
    description: str | None = None

class FireStickNavigationAction(BaseModel):
    action: Literal["firestick_navigation"]
    direction: Literal["up", "down", "left", "right", "select", "back"]

class GetCalendarEventsAction(BaseModel):
    action: Literal["get_calendar_events"]
    calendar_name: str
    start: datetime
    end: datetime

class GetOvenStatusAction(BaseModel):
    action: Literal["get_oven_status"]

class SendEmailAction(BaseModel):
    action: Literal["send_email"]
    to: EmailStr
    subject: str
    body: str

class PlaySpotifyAction(BaseModel):
    action: Literal["play_spotify"]
    query: str

class SpotifyPlaybackAction(BaseModel):
    action: Literal["spotify_playback"]
    command: Literal[
        "pause",
        "resume",
        "next",
        "previous",
    ]

TaurusActionType = Annotated[
    TurnOnTVAction
    | TurnOffTVAction
    | MuteTVAction
    | ChangeTVVolumeAction
    | OpenAppAction
    | PreheatOvenAction
    | StopOvenAction
    | OvenLightAction
    | GetLatestEmailsAction
    | GetUnreadEmailsAction
    | SearchEmailsAction
    | GetPortfolioValueAction
    | GetPositionAction
    | CreateCalendarEventAction
    | FireStickNavigationAction
    | GetCalendarEventsAction
    | GetOvenStatusAction
    | SendEmailAction
    | PlaySpotifyAction
    | SpotifyPlaybackAction,
    Field(discriminator="action"),
]


class TaurusAction(RootModel[TaurusActionType]):
    root: TaurusActionType

class IntentClassification(BaseModel):
    action: Literal[
        "turn_on_tv",
        "turn_off_tv",
        "mute_tv",
        "change_tv_volume",
        "open_app",
        "preheat_oven",
        "stop_oven",
        "oven_light",
        "get_latest_emails",
        "get_unread_emails",
        "search_emails",
        "get_portfolio_value",
        "get_position",
        "create_calendar_event",
        "firestick_navigation",
        "get_calendar_events",
        "get_oven_status",
        "send_email",
        "play_spotify",
        "spotify_playback"
    ]