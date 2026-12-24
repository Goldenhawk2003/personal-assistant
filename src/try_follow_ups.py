"""Taurus console preview. No build_taurus, device connections or execution."""

from requests.exceptions import RequestException

from Taurus.follow_up_resolver import FollowUpResolver
from Taurus.llm_parser import LLMClient


def main() -> None:
    session = FollowUpResolver(LLMClient())
    print("Taurus dry run. Use 'cancel' to clear a draft or 'exit' to leave.")
    while True:
        try:
            text = input("\nYou: ")
        except (EOFError, KeyboardInterrupt):
            break
        if text.strip().casefold() in {"quit", "exit"}:
            break
        try:
            turn = session.handle(text)
        except RequestException:
            print("Taurus: Couldn't reach the local model. I cleared the draft.")
            continue
        print(f"Taurus [{turn.kind}]: {turn.message}")


if __name__ == "__main__":
    main()
