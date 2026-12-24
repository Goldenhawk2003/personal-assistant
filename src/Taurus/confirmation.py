from Taurus.action import (
    TaurusAction,
    PreheatOvenAction,
    StopOvenAction,
    SendEmailAction,
    CreateCalendarEventAction,
)


class ConfirmationManager:

    @staticmethod
    def describe(action: TaurusAction) -> str:

        if isinstance(action, PreheatOvenAction):
            return (
                f"Confirm preheating the oven "
                f"to {action.temperature_f}°F?"
            )

        if isinstance(action, StopOvenAction):
            return "Confirm stopping the oven?"

        if isinstance(action, SendEmailAction):
            return (
                f"Confirm sending this email?\n"
                f"To: {action.recipient_email}\n"
                f"Subject: {action.subject}\n"
                f"Body: {action.body}\n"
                f"Attachments: {action.attachment_paths or 'None'}"
            )

        if isinstance(action, CreateCalendarEventAction):
            return (
                f"Confirm creating this event?\n"
                f"Calendar: {action.calendar_name}\n"
                f"Title: {action.title}\n"
                f"Start: {action.start}\n"
                f"End: {action.end}\n"
                f"Description: {action.description or 'None'}"
            )

        raise ValueError("No confirmation template for this action")

    @staticmethod
    def is_confirmed(text: str) -> bool:
        return text.strip().lower() in {
            "yes",
            "confirm",
            "proceed",
            "go ahead",
        }

    @staticmethod
    def is_cancelled(text: str) -> bool:
        return text.strip().lower() in {
            "no",
            "cancel",
            "never mind",
            "abort",
        }