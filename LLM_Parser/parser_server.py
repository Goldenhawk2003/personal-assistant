import os

MODEL_NAME = "Qwen/Qwen2.5-1.5B-Instruct"
MAX_NEW_TOKENS = 100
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

from action_schema import TaurusAction


SYSTEM_PROMPT = """
You are the intent parser for Taurus.

Convert the user's request into exactly one valid Taurus action.

Rules:
- Preserve explicit numbers exactly.
- Never replace an explicit value with a default.
- Do not execute anything.
- Do not invent missing values.
- If information required to execute an action is missing, do not invent it.
- Return a clarification action asking for the missing information.
""".strip()


class LLMIntentParser:
    def __init__(self):
        hf_model = AutoModelForCausalLM.from_pretrained(
            MODEL_NAME
        )

        hf_model.generation_config.max_new_tokens = MAX_NEW_TOKENS

        self.tokenizer = AutoTokenizer.from_pretrained(
            MODEL_NAME
        )

        model = from_transformers(
            hf_model,
            self.tokenizer,
        )

        self.generator = Generator(
            model,
            TaurusAction,
        )

    def parse(self, text: str):
        messages = [
            {
                "role": "system",
                "content": SYSTEM_PROMPT,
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

        result = self.generator(prompt)

        parsed = TaurusAction.model_validate_json(result)

        return parsed.root

