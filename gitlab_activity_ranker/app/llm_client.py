"""OpenAI-compatible LLM API client."""

import logging
import re
from typing import Optional

import requests


class LLMClient:
    """Calls OpenAI-compatible chat API with timeout and retry logic."""

    def __init__(self, config: dict):
        self.api_url = f"{config['api_base']}/chat/completions"
        self.model = config["model"]
        self.api_key = config["api_key"]
        self.timeout = config["timeout"]
        self.temperature = config["temperature"]
        self.max_tokens = config["max_tokens"]
        self.system_prompt = config.get("system_prompt")

    def complete(self, user_message: str) -> tuple[Optional[str], bool]:
        """
        Send user message to LLM. Returns (content, success).
        On timeout, returns (None, False).
        """
        messages: list[dict[str, str]] = []
        if self.system_prompt:
            messages.append({"role": "system", "content": self.system_prompt})
        messages.append({"role": "user", "content": user_message})
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        try:
            response = requests.post(
                self.api_url,
                headers=headers,
                json=payload,
                timeout=self.timeout,
                verify=False,
            )
            response.raise_for_status()
            data = response.json()
            content = data["choices"][0]["message"]["content"].strip()
            cleaned_content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL)
            return cleaned_content, True
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as e:
            logging.warning("LLM timeout/connection error: %s", e)
            return None, False
        except requests.exceptions.RequestException as e:
            logging.warning("LLM API error: %s", e)
            return None, False
        except (KeyError, IndexError) as e:
            logging.warning("Invalid LLM response: %s", e)
            return None, False
