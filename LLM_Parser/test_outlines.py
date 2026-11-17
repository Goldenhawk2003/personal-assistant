# import os

# os.environ["TORCHDYNAMO_DISABLE"] = "1"

# from transformers import AutoModelForCausalLM, AutoTokenizer
# from outlines import Generator
# from outlines.models.transformers import from_transformers

# from action_schema import TaurusAction


# MODEL_NAME = "Qwen/Qwen2.5-1.5B-Instruct"

# hf_model = AutoModelForCausalLM.from_pretrained(MODEL_NAME)
# hf_model.generation_config.max_new_tokens = 100

# tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)

# model = from_transformers(
#     hf_model,
#     tokenizer,
# )

# generator = Generator(
#     model,
#     TaurusAction,
# )

# prompt = """
# You are the intent parser for Taurus.

# Convert the user's request into exactly one valid Taurus action.

# Do not execute anything.
# Do not invent missing values.

# User request:
# Make the TV volume a little quieter.
# """

# result = generator(prompt)

# action = TaurusAction.model_validate_json(result)

# print(action.root)
# print(type(action.root))

from parser_server import LLMIntentParser


parser = LLMIntentParser()

print(
    parser.parse(
        "Can you turn the TV off?"
    )
)

print(
    parser.parse(
        "Open Netflix"
    )
)

print(
    parser.parse(
        "Show me my 5 unread emails"
    )
)