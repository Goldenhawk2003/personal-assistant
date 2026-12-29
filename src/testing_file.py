import datetime
import logging
import smtplib
from email.message import EmailMessage
import os
from Taurus.intent_parser import IntentParser
from kitchen import oven
from mail_sender.send_mail import MailSender
from apple_calendar.update_calendar import AppleCalendar
from kitchen.oven import KitchenAidOven
from Finances.read_portfolio import PortfolioReader
import aiohttp
import asyncio
from whirlpool.auth import Auth
from whirlpool.appliancesmanager import AppliancesManager
from whirlpool.backendselector import BackendSelector
from whirlpool.oven import Cavity, CookMode
from whirlpool.types import Brand, Region
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    
)

logger = logging.getLogger(__name__)

# def main() -> None:
    
#     mail_sender = MailSender(
#         sender_email="ammarogeil@gmail.com",
#         sender_password=os.environ["JARVIS_GMAIL_APP_PASSWORD"],
#     )

#     mail_sender.send_email(
#         recipient_email="ammarogeil@gmail.com",
#         subject="Jarvis First Email",
#         body="This is a test email sent from the MailSender class.",
#         attachment_paths = ["C:\\Users\\ammar\\Downloads\\Laptop nook.png"]
#     )




# def main() -> None:
#     calendar_client = AppleCalendar(
#         apple_id=os.environ["JARVIS_APPLE_ID"],
#         app_password=os.environ["JARVIS_APPLE_APP_PASSWORD"],
#     )

#     calendars = calendar_client.get_calendars()

#     for calendar in calendars:
#         print(calendar.get_display_name())

#     calendar = next(
#         cal
#         for cal in calendars
#         if cal.get_display_name() == "Personal"
#     )

#     for event in calendar_client.get_events(None, days=7):
#         vevent = event.vobject_instance.vevent

#         print("Title:", vevent.summary.value)
#         print("Start:", vevent.dtstart.value)

#         if hasattr(vevent, "dtend"):
#             print("End:", vevent.dtend.value)

#         print()

#     calendar_client.create_event(
#     calendar_name="Personal",
#     title="Jarvis Calendar Test",
#     start=datetime.datetime(2026, 8, 10, 18, 0),
#     end=datetime.datetime(2026, 8, 10, 19, 0),
#     description="Created by Jarvis",
# )

# async def main() -> None:
#     oven = KitchenAidOven(
#         email=os.environ["JARVIS_WHIRLPOOL_EMAIL"],
#         password=os.environ["JARVIS_WHIRLPOOL_PASSWORD"],
#     )

#     try:
#         await oven.connect()

#         status = await oven.get_status()

#         print("Oven:", status["name"])
#         print("Online:", status["online"])
#         print("State:", status["state"])
#         print("Current temp:", status["temperature_c"])
#         print("Target temp:", status["target_temperature_c"])

#         success = await oven.stop()
#         # success = await oven.preheat(256)

#         print("Preheat result:", success)

#         await asyncio.sleep(5)

#         status = await oven.get_status()

#         print("\nAfter command:")
#         print("State:", status["state"])
#         print("Cook mode:", status["cook_mode"])
#         print("Current temp:", status["temperature_c"])
#         print("Target temp:", status["target_temperature_c"])

#     finally:
#         await oven.disconnect()


# def main() -> None:
#     portfolio_reader = PortfolioReader()

#     try:
#         portfolio_df = portfolio_reader.read_portfolio()
#         print("Portfolio DataFrame:")
#         print(portfolio_df)
#     except FileNotFoundError as e:
#         logger.error(e)
#     except ValueError as e:
#         logger.error(e)

# import time

# from Taurus.llm_parser import LLMClient
# from pydantic import TypeAdapter
# from Taurus.action import TaurusAction
# from Taurus.llm_parser import LLMClient
# from Taurus.action import TaurusAction
# from Taurus.action_guard import ActionGuard, GuardDecision
# from Taurus.conversation import ConversationState
# from Taurus.confirmation import ConfirmationManager
# from pydantic import TypeAdapter
# import asyncio
# from Taurus.helper import build_taurus
# schema = TypeAdapter(TaurusAction).json_schema()

# print(schema["discriminator"]["mapping"].keys())

# async def main():
#     taurus = build_taurus()

#     while True:
#         command = input("\nYou: ")

#         if command.strip().lower() == "exit":
#             break

#         try:
#             response = await taurus.handle_command(command)

#             print(f"Taurus: {response}")

#         except Exception as e:
#             print(f"Error: {e}")




# if __name__ == "__main__":
#     asyncio.run(main())


# from Taurus.llm_parser import LLMClient
# from Taurus.conversation import ConversationState


# def main():
#     client = LLMClient()
#     state = ConversationState()

#     intent = client.parse_intent("Preheat the oven")

#     print("Original intent:", intent)

#     action = client.resolver.resolve(intent)

#     print("Resolved action:", action)

#     if action.action == "clarification":
#         state.set_pending_intent(intent)

#     print("Pending intent:", state.pending_intent)
#     print("Pending action:", state.pending_action)


# if __name__ == "__main__":
#     main()


# from Taurus.llm_parser import LLMClient


# def main():
#     client = LLMClient()

#     intent = client.parse_intent("Preheat the oven")

#     print("Original intent:", intent)

#     tests = [
#         "425",
#         "Make it 350 degrees",
#         "Actually, forget it",
#         "Show me my unread emails instead",
#         "What happens if I set it to 400?",
#     ]

#     for text in tests:
#         result = client.parse_intent(
#             text=text,
#             pending_intent=intent,
#         )

#         print(f"\nYou: {text}")
#         print("Intent:", result)
#         print("Resolved:", client.resolver.resolve(result))


# if __name__ == "__main__":
#     main()

# from pprint import pprint

# from Finances.read_portfolio import PortfolioReader


# def main():
#     reader = PortfolioReader()

#     print("\nPORTFOLIO VALUE")
#     pprint(reader.get_portfolio_value())

#     print("\nNVIDIA POSITION")
#     pprint(reader.get_position("NVDA"))

#     print("\nPORTFOLIO ALLOCATION")
#     pprint(reader.get_portfolio_allocation())


# if __name__ == "__main__":
#     main()

# from Finances.read_portfolio import PortfolioReader


# def main():
#     reader = PortfolioReader()

#     reader.read_portfolio(save=True)
#     reader.read_portfolio(save=True)
#     reader.read_portfolio(save=True)


# if __name__ == "__main__":
#     main()


# from Finances.read_portfolio import PortfolioReader


# def main():
#     reader = PortfolioReader()

#     reader.import_historical_portfolios(
#         save=True,
#     )


# if __name__ == "__main__":
#     main()

# from pprint import pprint
# from Finances.read_portfolio import PortfolioReader


# def main():
#     reader = PortfolioReader()

#     print("\nPORTFOLIO VALUE")
#     pprint(reader.get_portfolio_value())

#     print("\nNVIDIA POSITION")
#     pprint(reader.get_position("NVDA"))

#     print("\nNONEXISTENT POSITION")
#     pprint(reader.get_position("INVALID_TICKER"))

#     print("\nPORTFOLIO ALLOCATION")
#     pprint(reader.get_portfolio_allocation())

#     print("\nAVAILABLE HISTORICAL DATES")
#     pprint(reader.get_available_dates())


# if __name__ == "__main__":
#     main()

# from Finances.read_portfolio import PortfolioReader


# def main():

#     reader = PortfolioReader()

#     positions = reader._get_enriched_positions()

#     print(
#         positions[
#             [
#                 "Ticker",
#                 "Currency",
#                 "Shares",
#                 "FXRate",
#                 "BookValueCAD",
#                 "MarketValueCAD",
#                 "UnrealizedPnL",
#                 "ReturnPct",
#                 "WeightPct",
#             ]
#         ].round(4).to_string(index=False)
#     )

#     print(
#         "\nTotal Portfolio Value CAD:",
#         round(positions["MarketValueCAD"].sum(), 2),
#     )

#     print(
#         "Total Weight:",
#         round(positions["WeightPct"].sum(), 2),
#     )


# if __name__ == "__main__":
#     main()


# from pprint import pprint

# from Finances.read_portfolio import PortfolioReader


# def main():
#     reader = PortfolioReader()

#     print("\nPORTFOLIO SUMMARY")
#     pprint(reader.get_portfolio_value())

#     print("\nNVIDIA")
#     pprint(reader.get_position("NVDA"))

#     print("\nPORTFOLIO ALLOCATION")
#     pprint(reader.get_portfolio_allocation())

#     print("\nBEST PERFORMERS")
#     pprint(reader.get_top_performers())

#     print("\nWORST PERFORMERS")
#     pprint(
#         reader.get_top_performers(
#             direction="worst",
#         )
#     )

#     print("\nBIGGEST DOLLAR GAINS")
#     pprint(
#         reader.get_top_performers(
#             direction="best",
#             metric="absolute",
#         )
#     )

#     print("\nCURRENCY EXPOSURE")
#     pprint(reader.get_currency_exposure())


# if __name__ == "__main__":
#     main()

# import time

# from Taurus.llm_parser import LLMClient


# def main():
#     client = LLMClient()

#     commands = [
#         "How much is my portfolio worth?",
#         "How much cash do I have?",
#         "What's my unrealized return?",
#         "What's my best performing investment?",
#         "Show me my five worst performers",
#         "Where have I made the most money?",
#         "Where have I lost the most money?",
#         "How much NVIDIA do I own?",
#         "How much have I lost on NVIDIA?",
#         "What percentage of my portfolio is in USD?",
#         "Show me my portfolio allocation",
#         "Which investment has the highest return?",
#         "How much am I up or down overall?",
#         "Sell all my NVIDIA shares",
#         "Buy 10 shares of Apple",
#     ]

#     for command in commands:
#         start = time.perf_counter()

#         print(f"\\nCommand: {command}".replace("\\n", "\n"))

#         try:
#             intent = client.parse_intent(command)
#             print(intent.model_dump(exclude_none=True))

#         except Exception as error:
#             print(f"Error: {error}")

#         print(
#             f"Latency: {time.perf_counter() - start:.2f}s"
#         )


# if __name__ == "__main__":
#     main()

# from Taurus.helper import build_taurus


# def main():
#     taurus = build_taurus()

#     print("Sending Wake-on-LAN packet...")

#     taurus.turn_on_tv()

#     print("Packets sent.")


# if __name__ == "__main__":
#     main()
# from Taurus.helper import build_taurus


# def main():
#     taurus = build_taurus()

#     print("TV IP:", taurus.tv.ip)
#     print("TV MAC:", taurus.tv.mac)

#     taurus.turn_volume_up(2)


# if __name__ == "__main__":
#     main()

import time
from Taurus.helper import build_taurus


def main():
    taurus = build_taurus()

    # print("Turning TV off...")
    # taurus.turn_off_tv()

    # print("Waiting 10 seconds...")
    # time.sleep(10)

    print("Attempting to wake TV...")
    taurus.turn_on_tv()


if __name__ == "__main__":
    main()