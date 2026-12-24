import asyncio

from Taurus.helper import build_taurus
from Taurus.portfolio_preview import build_read_session


async def main():
    taurus = build_taurus()

    session = build_read_session(taurus)

    print("\nTAURUS ONLINE")
    print("Email: Live reads")
    print("Calendar: Live reads")
    print("Portfolio: Live reads")
    print("Devices: Dry run")
    print("Write operations: Dry run")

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
    asyncio.run(main())