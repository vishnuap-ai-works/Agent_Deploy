"""Minimal async Streamlit chat UI calling the FastAPI /chat endpoint."""

import asyncio
import os
from pathlib import Path

import httpx
import streamlit as st
from dotenv import load_dotenv

ENV_PATH = Path(__file__).resolve().parent / ".env"
if ENV_PATH.exists():
    load_dotenv(dotenv_path=ENV_PATH, override=False)

BACKEND_URL = (os.getenv("BACKEND_URL", "http://127.0.0.1:8001").strip() or "http://127.0.0.1:8001").rstrip("/")


async def send_chat_message(prompt: str, history: list[dict[str, str]]) -> str:
    """Send a chat turn asynchronously to the FastAPI /chat endpoint."""
    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                f"{BACKEND_URL}/chat",
                json={"message": prompt, "history": history},
            )
    except httpx.RequestError as exc:
        return f"Backend error: {exc}"

    if response.status_code >= 400:
        try:
            detail = response.json().get("detail", response.text)
        except Exception:
            detail = response.text
        return f"Error ({response.status_code}): {detail}"

    return str(response.json()["reply"])


async def main() -> None:
    """Render a minimal Streamlit chat UI."""
    st.title("Calculator Agent")

    if "messages" not in st.session_state:
        st.session_state.messages = []

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    if prompt := st.chat_input("Ask a math question..."):
        history = list(st.session_state.messages)
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        reply = await send_chat_message(prompt, history)
        st.session_state.messages.append({"role": "assistant", "content": reply})
        with st.chat_message("assistant"):
            st.markdown(reply)


if __name__ == "__main__":
    asyncio.run(main())
