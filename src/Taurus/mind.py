from __future__ import annotations

from typing import Optional
import re
from click import command
from pydantic import TypeAdapter

from Taurus import action
from Taurus.action import ClarificationAction, TaurusAction
from Taurus.llm_parser import LLMClient
from Taurus.action_guard import ActionGuard, GuardDecision
from Taurus.conversation import ConversationState
from Taurus.confirmation import ConfirmationManager
from Taurus.guarded_conversation import GuardedConversation

from Taurus.action import (
    ClarificationAction,
    UnsupportedAction,
    NoAction,
)

from Taurus.action import (
    GetLatestEmailsAction,
    GetUnreadEmailsAction,
    SearchEmailsAction,
    TaurusAction,
    TurnOnTVAction,
    TurnOffTVAction,
    MuteTVAction,
    OpenAppAction,
    ChangeTVVolumeAction,
    FireStickNavigationAction,
    MediaControlAction,
    PreheatOvenAction,
    StopOvenAction,
    GetOvenStatusAction,
    OvenLightAction,
    GetCalendarEventsAction,
    CreateCalendarEventAction,
    SendEmailAction,
    GetPortfolioValueAction,
    GetPositionAction,
    GetPortfolioAllocationAction,
)
from Taurus.intent_parser import IntentParser

class Taurus:
    
    def __init__(
        self,
        tv,
        firestick,
        oven,
        thermostat,
        calendar,
        portfolio,
        mail_sender,
        mail_reader,
    ):
        self.tv = tv
        self.firestick = firestick
        self.oven = oven
        self.thermostat = thermostat
        self.calendar = calendar
        self.portfolio = portfolio
        self.mail_sender = mail_sender
        self.pending_action = None
        self.mail_reader = mail_reader
        self.intent_parser = IntentParser()
        self.llm_client = LLMClient()
        self.action_adapter = TypeAdapter(TaurusAction)
        self.action_guard = ActionGuard()
        self.conversation = ConversationState()
        self.confirmation = ConfirmationManager()



    def turn_on_tv(self):
        self.firestick.connect()
        self.firestick.home()

    def turn_off_tv(self):
        self.tv.connect()
        self.tv.power_off()

    def turn_volume_up(self, amount: int = 1):
        self.tv.connect()
        self.tv.volume_up(amount)

    def get_latest_emails(self, limit: int = 10):
        self.mail_reader.connect()

        try:
            return self.mail_reader.get_latest_emails(limit)
        finally:
            self.mail_reader.disconnect()

    def get_unread_emails(self, limit: int = 10):
        self.mail_reader.connect()

        try:
            return self.mail_reader.get_unread_emails(limit)
        finally:
            self.mail_reader.disconnect()

    def search_emails(self, query: str, limit: int = 10):
        self.mail_reader.connect()

        try:
            return self.mail_reader.search_emails(
                query=query,
                limit=limit,
            )
        finally:
            self.mail_reader.disconnect()

    def turn_volume_down(self, amount: int = 1):
        self.tv.connect()
        self.tv.volume_down(amount)

    def mute_tv(self):
        self.tv.connect()
        self.tv.mute()

    def open_app(self, app_name: str):
        self.firestick.connect()
        self.firestick.start_app_by_name(app_name)

    def navigate_firestick(self, direction: str):
        self.firestick.connect()

        commands = {
            "up": self.firestick.up,
            "down": self.firestick.down,
            "left": self.firestick.left,
            "right": self.firestick.right,
            "select": self.firestick.select,
            "back": self.firestick.back,
            "home": self.firestick.home,
        }

        commands[direction]()
    def control_media(self, command: str):
        self.firestick.connect()

        commands = {
            "play_pause": self.firestick.play_pause,
            "next": self.firestick.next,
            "previous": self.firestick.previous,
        }

        commands[command]()
    async def get_oven_status(self):
        await self.oven.connect()

        try:
            return await self.oven.get_status()
        finally:
            await self.oven.disconnect()

    async def preheat_oven(self, temperature_f: int):
        await self.oven.connect()

        try:
            return await self.oven.preheat(temperature_f)
        finally:
            await self.oven.disconnect()

    async def stop_oven(self):
        await self.oven.connect()

        try:
            return await self.oven.stop()
        finally:
            await self.oven.disconnect()
    async def set_oven_light(self, state: str):
        await self.oven.connect()

        try:
            return await self.oven.set_light(state == "on")
        finally:
            await self.oven.disconnect()
    def send_email(
        self,
        recipient_email: str,
        subject: str,
        body: str,
        attachment_paths: Optional[list[str]] = None,
    ):
        return self.mail_sender.send_email(
            recipient_email,
            subject,
            body,
            attachment_paths,
        )

    def get_calendar_events(
        self,
        calendar_name: str | None = None,
        days: int = 7,
    ):
        return self.calendar.get_events(
            calendar_name=calendar_name,
            days=days,
        )
    def get_portfolio_value(self):
        return self.portfolio.get_portfolio_value()

    def authorize_action(self, action: TaurusAction):
        decision = self.action_guard.evaluate(action)

        if decision.decision == GuardDecision.CONFIRM:
            message = self.confirmation.describe(action)
            self.conversation.set_pending_action(action)

            return message

        if decision.decision == GuardDecision.REJECT:
            return decision.reason

        return None

    async def handle_command(self, command: str) -> str:
        if getattr(self, "_command_session", None) is None:
            self._command_session = GuardedConversation.from_taurus(
                self, GuardDecision
            )

        return await self._command_session.handle_command(command)
    
    async def execute(self, action: TaurusAction):

        # --------------------
        # Television
        # --------------------

        if isinstance(action, TurnOnTVAction):
            return self.turn_on_tv()

        if isinstance(action, TurnOffTVAction):
            return self.turn_off_tv()

        if isinstance(action, MuteTVAction):
            return self.mute_tv()
        
        if isinstance(action, GetLatestEmailsAction):
            return self.get_latest_emails(
                limit=action.limit
            )
        if isinstance(action, GetUnreadEmailsAction):
            return self.get_unread_emails(
                limit=action.limit
            )
        if isinstance(action, SearchEmailsAction):
            return self.search_emails(
                query=action.query,
                limit=action.limit
            )
        
        if isinstance(action, ChangeTVVolumeAction):
            if action.direction == "up":
                return self.turn_volume_up(action.amount)

            return self.turn_volume_down(action.amount)

        if isinstance(action, ClarificationAction):
            return action.question
        # --------------------
        # Fire Stick
        # --------------------

        if isinstance(action, OpenAppAction):
            return self.open_app(action.app_name)

        if isinstance(action, FireStickNavigationAction):
            return self.navigate_firestick(action.direction)

        if isinstance(action, MediaControlAction):
            return self.control_media(action.command)

        # --------------------
        # Oven
        # --------------------

        if isinstance(action, PreheatOvenAction):
            return await self.preheat_oven(action.temperature_f)

        if isinstance(action, StopOvenAction):
            return await self.stop_oven()

        if isinstance(action, GetOvenStatusAction):
            return await self.get_oven_status()

        if isinstance(action, OvenLightAction):
            return await self.set_oven_light(action.state)

        # --------------------
        # Calendar
        # --------------------

        if isinstance(action, GetCalendarEventsAction):
            return self.get_calendar_events(
                calendar_name=action.calendar_name,
                days=action.days,
            )

        if isinstance(action, CreateCalendarEventAction):
            return self.create_calendar_event(
                calendar_name=action.calendar_name,
                title=action.title,
                start=action.start,
                end=action.end,
                description=action.description,
            )

        # --------------------
        # Email
        # --------------------

        if isinstance(action, SendEmailAction):
            return self.send_email(
                recipient_email=str(action.recipient_email),
                subject=action.subject,
                body=action.body,
                attachment_paths=action.attachment_paths,
            )

        # --------------------
        # Portfolio
        # --------------------

        if isinstance(action, GetPortfolioValueAction):
            return self.get_portfolio_value()

        if isinstance(action, GetPositionAction):
            return self.get_position(action.ticker)

        if isinstance(action, GetPortfolioAllocationAction):
            return self.get_portfolio_allocation()

        raise ValueError(
            f"Unsupported Taurus action: {type(action).__name__}"
        )

            