"""Interactive dry run through the project's real Taurus.handle_command.

The project's build_taurus() may initialize or log into services during setup.
For tests without that setup, run tests/test_guarded_conversation.py instead.
"""

import asyncio

from Taurus.guarded_conversation import GuardedConversation
from Taurus.helper import build_taurus


async def main() -> None:
    taurus = build_taurus()
    # A blank message initializes the new session and never calls the model.
    # Do not accept commands if the application is still using the old method.
    await taurus.handle_command("")
    if not isinstance(getattr(taurus, "_command_session", None), GuardedConversation):
        raise RuntimeError("Apply the handle_command change in TAURUS_FOLLOW_UPS.md first.")

    print("Taurus guarded dry run. Enter 'exit' to leave.")
    while True:
        try:
            command = await asyncio.to_thread(input, "\nYou: ")
        except (EOFError, KeyboardInterrupt):
            break
        if command.strip().casefold() in {"quit", "exit"}:
            break
        answer = await taurus.handle_command(command)
        print("Taurus:", answer)


if __name__ == "__main__":
    asyncio.run(main())
