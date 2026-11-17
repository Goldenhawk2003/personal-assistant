from fastapi import FastAPI
from pydantic import BaseModel

from parser_server import LLMIntentParser


app = FastAPI()

parser = LLMIntentParser()


class ParseRequest(BaseModel):
    text: str


@app.post("/parse")
def parse_command(request: ParseRequest):
    action = parser.parse(request.text)

    return action.model_dump()