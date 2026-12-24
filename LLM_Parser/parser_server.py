import os
from pydoc import text
from time import time

MODEL_NAME = "Qwen/Qwen2.5-1.5B-Instruct"
CLASSIFY_MAX_TOKENS = 20
ARGUMENT_MAX_TOKENS = 60
CPU_THREADS = 4

os.environ["TORCHDYNAMO_DISABLE"] = "1"
os.environ["OMP_NUM_THREADS"] = str(CPU_THREADS)
os.environ["MKL_NUM_THREADS"] = str(CPU_THREADS)

import torch

torch.set_num_threads(CPU_THREADS)
torch.set_num_interop_threads(1)

from transformers import AutoModelForCausalLM, AutoTokenizer
from outlines import Generator
from outlines.models.transformers import from_transformers
import time

from action_schema import (
    ChangeTVVolumeAction,
    CreateCalendarEventAction,
    FireStickNavigationAction,
    GetCalendarEventsAction,
    GetLatestEmailsAction,
    GetOvenStatusAction,
    GetPortfolioValueAction,
    GetPositionAction,
    GetUnreadEmailsAction,
    IntentClassification,
    MuteTVAction,
    OpenAppAction,
    OvenLightAction,
    PreheatOvenAction,
    SearchEmailsAction,
    SendEmailAction,
    StopOvenAction,
    TurnOffTVAction,
    TurnOnTVAction,
)

ACTION_SCHEMAS = {
    "turn_on_tv": TurnOnTVAction,
    "turn_off_tv": TurnOffTVAction,
    "mute_tv": MuteTVAction,
    "change_tv_volume": ChangeTVVolumeAction,
    "open_app": OpenAppAction,
    "firestick_navigation": FireStickNavigationAction,
    "preheat_oven": PreheatOvenAction,
    "stop_oven": StopOvenAction,
    "oven_light": OvenLightAction,
    "get_oven_status": GetOvenStatusAction,
    "get_calendar_events": GetCalendarEventsAction,
    "create_calendar_event": CreateCalendarEventAction,
    "send_email": SendEmailAction,
    "get_portfolio_value": GetPortfolioValueAction,
    "get_position": GetPositionAction,
    "get_latest_emails": GetLatestEmailsAction,
    "get_unread_emails": GetUnreadEmailsAction,
    "search_emails": SearchEmailsAction,
}

ACTIONS_WITH_ARGUMENTS = {
    "change_tv_volume",
    "open_app",
    "firestick_navigation",
    "preheat_oven",
    "oven_light",
    "get_calendar_events",
    "create_calendar_event",
    "send_email",
    "get_position",
    "get_latest_emails",
    "get_unread_emails",
    "search_emails",
}

class LLMIntentParser:
    def __init__(self):
        hf_model = AutoModelForCausalLM.from_pretrained(
            MODEL_NAME
        )

        hf_model.generation_config.max_new_tokens = CLASSIFY_MAX_TOKENS

        self.tokenizer = AutoTokenizer.from_pretrained(
            MODEL_NAME
        )

        self.model = from_transformers(
            hf_model,
            self.tokenizer,
        )

        self.intent_generator = Generator(
    self.model,
    IntentClassification,
)


        self.argument_generators = {
            action_name: Generator(self.model, schema)
            for action_name, schema in ACTION_SCHEMAS.items()
            if action_name in ACTIONS_WITH_ARGUMENTS
        }

    def parse(self, text: str):
        start = time.perf_counter()

        action_name = self.classify(text)

        after_classify = time.perf_counter()

        schema = ACTION_SCHEMAS[action_name]

        if action_name not in ACTIONS_WITH_ARGUMENTS:
            print(
                f"classify={after_classify - start:.2f}s | "
                f"total={time.perf_counter() - start:.2f}s"
            )

            return schema(action=action_name)

        action = self.extract_arguments(
            text=text,
            action_name=action_name,
            schema=schema,
        )

        end = time.perf_counter()

        print(
            f"classify={after_classify - start:.2f}s | "
            f"extract={end - after_classify:.2f}s | "
            f"total={end - start:.2f}s"
        )

        return action

    def classify(self, text: str) -> str:
        messages = [
            {
                           "role": "system",
                            "content": """
                You are the intent classifier for Taurus.

                Choose exactly one Taurus action based on what the user is asking Taurus to do.

                Important distinctions:

                - open_app:
                The user wants an application opened or launched.
                Examples:
                "open Netflix"
                "launch YouTube"
                "start Spotify"

                - search_emails:
                The user wants emails searched by sender, subject, keyword, company, or content.
                Examples:
                "find emails from LinkedIn"
                "search my emails for RBC"
                "show emails about my flight"
                "find messages from John"

                - get_unread_emails:
                The user wants unread emails.

                - get_latest_emails:
                The user wants recent/latest emails.

                - change_tv_volume:
                The user wants TV volume increased or decreased.

                - turn_off_tv:
                The user wants the TV powered off.

                - preheat_oven:
                The user wants the oven preheated.

                Classify based on the requested operation, not just nouns mentioned in the request.

                Only classify the intent.
                Do not extract arguments.
                Do not execute anything.

                """.strip(),
                        },
                        {
                            "role": "user",
                            "content": text,
                        },
                    ]

        prompt = self.tokenizer.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True,
        )

        result = self.intent_generator(prompt)

        classification = IntentClassification.model_validate_json(
            result
        )

        return classification.action
    
    def extract_arguments(
        self,
        text: str,
        action_name: str,
        schema,
    ):
        generator = self.argument_generators[action_name]

        messages = [
            {
                "role": "system",
                "content": f"""
    You are extracting arguments for the Taurus action:

    {action_name}

    Rules:
    - Preserve explicit numbers exactly.
    - Never replace an explicit value with a default.
    - Use defaults only when the user did not provide the value.
    - Do not invent information.
    - Return only the required structured action.
    """.strip(),
            },
            {
                "role": "user",
                "content": text,
            },
        ]

        prompt = self.tokenizer.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True,
        )

        result = generator(prompt)

        return schema.model_validate_json(result)

