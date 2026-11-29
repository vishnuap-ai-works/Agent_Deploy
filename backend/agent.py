"""Minimal async LangChain agent with one calculator tool, AgentOps tracing, and Dynatrace logging."""

import atexit
import logging
import os
from pathlib import Path

import agentops
from agentops.integration.callbacks.langchain import AsyncLangchainCallbackHandler
from dotenv import load_dotenv
from langchain.agents import create_agent as langchain_create_agent
from langchain_core.tools import tool
from langchain_ollama import ChatOllama
from langchain_openai import ChatOpenAI
from opentelemetry import trace as otel_trace
from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.resources import Resource

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("agent")

ENV_PATH = Path(__file__).resolve().parent / ".env"
if ENV_PATH.exists():
    load_dotenv(dotenv_path=ENV_PATH, override=True)
    logger.info("Loaded environment from %s", ENV_PATH)

dt_environment = os.getenv("DT_ENVIRONMENT", "").strip().rstrip("/")
dt_token = os.getenv("DT_PLATFORM_TOKEN", "").strip()
dt_logger_provider = None

if dt_environment and dt_token:
    log_exporter = OTLPLogExporter(
        endpoint=f"{dt_environment}/v1/logs",
        headers={"Authorization": f"Api-Token {dt_token}"},
    )
    resource = Resource.create({"service.name": "calculator-agent", "service.version": "1.0.0"})
    dt_logger_provider = LoggerProvider(resource=resource)
    dt_logger_provider.add_log_record_processor(BatchLogRecordProcessor(log_exporter))
    dt_handler = LoggingHandler(level=logging.INFO, logger_provider=dt_logger_provider)
    logging.getLogger().addHandler(dt_handler)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("opentelemetry.exporter").setLevel(logging.WARNING)
    atexit.register(dt_logger_provider.shutdown)
    logger.info("Configured Dynatrace OTLP log exporter -> %s/v1/logs", dt_environment)

if os.getenv("AGENTOPS_API_KEY", "").strip() and not agentops.get_client().initialized:
    logger.info("Initializing AgentOps (instrument_llm_calls=False for LangGraph compatibility)")
    agentops.init(
        api_key=os.getenv("AGENTOPS_API_KEY", "").strip(),
        auto_start_session=False,
        default_tags=["langchain-1.4.10", "agentops-monitor"],
        instrument_llm_calls=False,
    )


@tool
@agentops.tool(name="calculator")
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


@agentops.agent(name="calculator_agent")
async def run_agent(agent, messages: list[dict[str, str]]):
    """Execute the LangChain agent under an AgentOps agent span and per-request callbacks."""
    logger.info("run_agent executing %d message(s)", len(messages))
    callbacks = []
    if agentops.get_client().initialized:
        handler = AsyncLangchainCallbackHandler(tags=["calculator-agent"], auto_session=False)
        handler._sync_handler.session_span = otel_trace.get_current_span()
        callbacks.append(handler)

    config = {"callbacks": callbacks, "run_name": "calculator_chat"} if callbacks else {}
    return await agent.ainvoke({"messages": messages}, config=config)
