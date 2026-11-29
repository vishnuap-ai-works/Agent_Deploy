"""Minimal async LangChain agent with one calculator tool and stage INFO logging."""

import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from langchain.agents import create_agent as langchain_create_agent
from langchain_core.tools import tool
from langchain_ollama import ChatOllama
from langchain_openai import ChatOpenAI

logger = logging.getLogger("agent")
ENV_PATH = Path(__file__).resolve().parent / ".env"


@tool
async def calculator(expression: str) -> str:
    """Evaluate a basic arithmetic expression, e.g. '(12 + 8) * 3 / 4'."""
    logger.info("calculator tool invoked with expression=%r", expression)
    try:
        result = eval(expression.strip().strip("`"), {"__builtins__": {}}, {})
        logger.info("calculator tool result=%s", result)
        return str(result)
    except Exception as exc:
        logger.info("calculator tool failed: %s", exc)
        return f"Error: {exc}"


async def create_agent(model=None):
    """Create an async LangChain agent with the calculator tool from .env."""
    logger.info("create_agent started")
    if ENV_PATH.exists():
        load_dotenv(dotenv_path=ENV_PATH, override=True)
        logger.info("Loaded environment from %s", ENV_PATH)

    if model is None:
        provider = os.getenv("LLM_PROVIDER", "ollama").strip().lower()
        temperature = float(os.getenv("TEMPERATURE", "0").strip() or "0")
        logger.info("Selected LLM_PROVIDER=%s temperature=%s", provider, temperature)

        if provider == "openai":
            api_key = os.getenv("OPENAI_API_KEY", "").strip()
            if not api_key or api_key == "your-openai-api-key-here":
                raise ValueError("Set a valid OPENAI_API_KEY in backend/.env when LLM_PROVIDER=openai.")
            model_name = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"
            base_url = os.getenv("OPENAI_BASE_URL", "").strip() or None
            logger.info("Initializing ChatOpenAI model=%s base_url=%s", model_name, base_url or "default")
            model = ChatOpenAI(
                model=model_name,
                api_key=api_key,
                base_url=base_url,
                temperature=temperature,
            )
        elif provider == "ollama":
            model_name = os.getenv("OLLAMA_MODEL", "llama3.2").strip() or "llama3.2"
            base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").strip() or "http://localhost:11434"
            logger.info("Initializing ChatOllama model=%s base_url=%s", model_name, base_url)
            model = ChatOllama(model=model_name, base_url=base_url, temperature=temperature)
        else:
            raise ValueError(f"Unsupported LLM_PROVIDER={provider!r}. Use 'openai' or 'ollama'.")
    else:
        logger.info("Using provided model instance: %s", type(model).__name__)

    agent = langchain_create_agent(
        model=model,
        tools=[calculator],
        system_prompt="You are a helpful assistant. Use the calculator tool for math calculations.",
    )
    logger.info("LangChain agent created successfully with calculator tool")
    return agent
