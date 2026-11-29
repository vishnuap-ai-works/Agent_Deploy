"""Simple LangChain agent with one calculator tool (OpenAI or Ollama via .env)."""

import os

from dotenv import load_dotenv
from langchain.agents import create_agent as langchain_create_agent
from langchain_core.tools import tool
from langchain_ollama import ChatOllama
from langchain_openai import ChatOpenAI


@tool
def calculator(expression: str) -> str:
    """Evaluate a basic arithmetic expression, e.g. '(12 + 8) * 3 / 4'."""
    try:
        result = eval(expression.strip().strip("`"), {"__builtins__": {}}, {})
        return str(result)
    except Exception as exc:
        return f"Error: {exc}"


def create_agent(model=None):
    """Create a LangChain agent with the calculator tool using OpenAI or Ollama from .env."""
    load_dotenv(override=True)

    if model is None:
        provider = os.getenv("LLM_PROVIDER", "ollama").strip().lower()
        temperature = float(os.getenv("TEMPERATURE", "0").strip() or "0")

        if provider == "openai":
            api_key = os.getenv("OPENAI_API_KEY", "").strip()
            if not api_key or api_key == "your-openai-api-key-here":
                raise ValueError("Set a valid OPENAI_API_KEY in .env when LLM_PROVIDER=openai.")
            base_url = os.getenv("OPENAI_BASE_URL", "").strip() or None
            model = ChatOpenAI(
                model=os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini",
                api_key=api_key,
                base_url=base_url,
                temperature=temperature,
            )
        elif provider == "ollama":
            model = ChatOllama(
                model=os.getenv("OLLAMA_MODEL", "llama3.2").strip() or "llama3.2",
                base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").strip() or "http://localhost:11434",
                temperature=temperature,
            )
        else:
            raise ValueError(f"Unsupported LLM_PROVIDER={provider!r}. Use 'openai' or 'ollama'.")

    return langchain_create_agent(
        model=model,
        tools=[calculator],
        system_prompt="You are a helpful assistant. Use the calculator tool for math calculations.",
    )
