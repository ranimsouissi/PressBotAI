# services/llm_engine.py
from typing import Optional
import os
import requests
import json
import hashlib

class LLMEngine:
    """
    Wrapper for Ollama API to call local or remote models.
    Example:
        llm = LLMEngine(model="qwen2.5:3b-instruct")
        response = llm.invoke("Summarize today's news.")
    """

    def __init__(self, provider: str = "ollama", model: str = "qwen2.5:3b-instruct"):
        self.provider = provider.lower()
        self.model = model
        if self.provider != "ollama":
            raise ValueError("Currently only 'ollama' provider is supported.")
        
        # Base URL for local Ollama API
        self.api_url = os.getenv("OLLAMA_API_URL", "http://localhost:11434")

    def invoke(self, prompt: str, max_tokens: Optional[int] = 512) -> str:
        """
        Sends a prompt to the Ollama API and returns text.
        This is defensive: it supports a few common JSON shapes.
        """
        try:
            payload = {
                "model": self.model,
                # Many Ollama setups accept a simple 'prompt', some accept 'messages'
                "prompt": prompt,
                "options": {"num_predict": max_tokens, "temperature": 0.2},
                "stream": False
            }
            resp = requests.post(f"{self.api_url}/api/generate", json=payload, timeout=30)
            resp.raise_for_status()
            data = resp.json() or {}

            # Try common keys
            # 1) 'response'
            if isinstance(data.get("response"), str) and data["response"].strip():
                return data["response"].strip()
            # 2) 'choices' with a 'text' or 'message' content
            choices = data.get("choices") or data.get("outputs") or []
            if choices and isinstance(choices, list):
                first = choices[0] or {}
                # try typical fields
                for key in ("text", "message", "content"):
                    if isinstance(first.get(key), str) and first.get(key).strip():
                        return first.get(key).strip()
                # sometimes message is dict with 'content'
                m = first.get("message") or {}
                if isinstance(m, dict):
                    c = m.get("content") or m.get("text")
                    if isinstance(c, str) and c.strip():
                        return c.strip()

            # 3) last-resort: join stringified fields
            maybe = json.dumps(data)[:max_tokens]
            return maybe or "No response generated."

        except Exception as e:
            print(f"❌ LLMEngine error: {e}")
            return "Error: unable to generate response."
