"""Minimal async FastAPI backend with a single /chat endpoint and stage INFO logging."""

import logging
import os
from pathlib import Path

import agentops
import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

try:
    from .agent import create_agent, dt_logger_provider, run_agent
except ImportError:
    from agent import create_agent, dt_logger_provider, run_agent

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("api")

ENV_PATH = Path(__file__).resolve().parent / ".env"
app = FastAPI(title="LangChain Calculator Agent API")
agent = None


class ChatRequest(BaseModel):
    message: str
    history: list[dict[str, str]] = []


class ChatResponse(BaseModel):
    reply: str


@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    """Run one chat turn asynchronously through the LangChain calculator agent."""
    global agent
    logger.info("POST /chat received (history_len=%d)", len(request.history))

    text = request.message.strip()
    if not text:
        logger.info("Rejected empty chat message with HTTP 422")
        raise HTTPException(status_code=422, detail="Message cannot be empty.")

    trace_ctx = None
    if agentops.get_client().initialized:
        trace_ctx = agentops.start_trace(trace_name="calculator-chat", tags=["calculator-agent"])
        logger.info("Started AgentOps trace for /chat")

    try:
        if agent is None:
            logger.info("Agent not initialized yet; creating agent")
            agent = await create_agent()
        else:
            logger.info("Reusing initialized agent")

        messages = [
            {"role": m["role"], "content": m["content"]}
            for m in request.history
            if m.get("role") in ("user", "assistant") and m.get("content")
        ]
        messages.append({"role": "user", "content": text})

        logger.info("Invoking run_agent with %d message(s)", len(messages))
        result = await run_agent(agent, messages)
        logger.info("Agent execution finished (%d output message(s))", len(result.get("messages", [])))

        if trace_ctx is not None:
            agentops.end_trace(trace_ctx, "Success")
            logger.info("Ended AgentOps trace (Success)")
    except ValueError as exc:
        if trace_ctx is not None:
            agentops.end_trace(trace_ctx, "Error")
        logger.info("Configuration error during /chat: %s", exc)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        if trace_ctx is not None:
            agentops.end_trace(trace_ctx, "Error")
        logger.info("Upstream error during /chat: %s", exc)
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    reply = result["messages"][-1].content
    if isinstance(reply, list):
        reply = " ".join(p.get("text", "") for p in reply if isinstance(p, dict)).strip()

    logger.info("Returning /chat response (reply_len=%d)", len(str(reply)))
    if dt_logger_provider is not None:
        dt_logger_provider.force_flush(timeout_millis=2000)
    return ChatResponse(reply=str(reply))


if __name__ == "__main__":
    if ENV_PATH.exists():
        load_dotenv(dotenv_path=ENV_PATH, override=False)
    host = os.getenv("API_HOST", "0.0.0.0").strip() or "0.0.0.0"
    port = int(os.getenv("API_PORT", "8001").strip() or "8001")
    logger.info("Starting uvicorn server on %s:%s", host, port)
    uvicorn.run(app, host=host, port=port)
