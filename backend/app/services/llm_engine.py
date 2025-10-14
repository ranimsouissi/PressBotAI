# services/llm_engine.py
from typing import Optional
import os
import requests
import json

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

    def invoke(self, prompt: str, max_tokens: Optional[int] = 1024) -> str:
        """
        Sends a prompt to the Ollama API and collects the full response.
        """
        try:
            payload = {
                "model": self.model,
                "prompt": prompt,
                "options": {"num_predict": max_tokens, "temperature": 0.2},
                "stream": False  # disable streaming to get a full JSON response
            }
            response = requests.post(f"{self.api_url}/api/generate", json=payload)
            response.raise_for_status()

            data = response.json()
            return data.get("response", "").strip() or "No response generated."
        
        except Exception as e:
            print(f"❌ LLMEngine error: {e}")
            return "Error: unable to generate response."
