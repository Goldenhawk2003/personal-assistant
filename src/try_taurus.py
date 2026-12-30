import asyncio

from Taurus.helper import build_taurus
from Taurus.portfolio_preview import build_read_session


async def main():
    taurus = build_taurus()

    session = build_read_session(
    taurus,
    email=True,
    calendar=True,
    portfolio=True,
    tv=True,
    firestick=True,
    portfolio_import=True,
)
    print("""
    TAURUS ONLINE

    Email: Live reads
    Calendar: Live reads
    Portfolio: Live reads
    Television: Live
    Fire Stick: Live
    Oven: Dry run
    Email sending: Live
    Calendar creation: Dry run
    """)
    while True:
        try:
            command = await asyncio.to_thread(
                input,
                "\nYou: ",
            )

            if command.strip().lower() in {"exit", "quit"}:
                break

            response = await session.handle_command(command)

            print(f"\nTaurus: {response}")

        except (KeyboardInterrupt, EOFError):
            break


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nTaurus offline.")