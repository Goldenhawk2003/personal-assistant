
from Taurus.action import (
    TaurusAction,
    TurnOnTVAction,
    TurnOffTVAction,
    ChangeTVVolumeAction,
    OpenAppAction,
    GetUnreadEmailsAction,
    SearchEmailsAction,
)

class IntentParser:
    def parse(self, text: str) -> TaurusAction:
        text = text.lower().strip()

        if text == "turn on the tv":
            return TurnOnTVAction(
                action="turn_on_tv"
            )

        if text == "turn off the tv":
            return TurnOffTVAction(
                action="turn_off_tv"
            )

        if text.startswith("open "):
            app_name = text.removeprefix("open ").strip()

            return OpenAppAction(
                action="open_app",
                app_name=app_name,
            )

        if "unread email" in text:
            return GetUnreadEmailsAction(
                action="get_unread_emails",
                limit=10,
            )

        raise ValueError(
            f"Could not understand command: {text}"
        )