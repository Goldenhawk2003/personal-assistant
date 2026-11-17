import requests


class LLMClient:
    def __init__(self, base_url: str = "http://127.0.0.1:8001"):
        self.base_url = base_url

    def parse(self, text: str) -> dict:
        response = requests.post(
            f"{self.base_url}/parse",
            json={"text": text},
            timeout=30,
        )

        response.raise_for_status()

        return response.json()