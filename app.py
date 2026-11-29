"""Simple Gradio chat UI for the LangChain calculator agent."""

import os

import gradio as gr
from dotenv import load_dotenv

from agent import create_agent
import spaces

load_dotenv(override=True)
agent = None

@spaces.GPU
def chat(message: str, history: list[dict]) -> str:
    """Handle a chat message using the LangChain calculator agent."""
    global agent
    try:
        if agent is None:
            agent = create_agent()
        messages = [
            {
                "role": item["role"],
                "content": item["content"]
                if isinstance(item.get("content"), str)
                else " ".join(p.get("text", "") for p in item.get("content", []) if isinstance(p, dict)),
            }
            for item in history
            if item.get("role") in ("user", "assistant")
        ]
        messages.append({"role": "user", "content": message})
        result = agent.invoke({"messages": messages})
        reply = result["messages"][-1].content
        if isinstance(reply, list):
            return " ".join(p.get("text", "") for p in reply if isinstance(p, dict)).strip()
        return str(reply)
    except Exception as exc:
        return f"Error: {exc}"


demo = gr.ChatInterface(
    fn=chat,
    title="LangChain Calculator Agent",
    description=f"LLM Provider: **{os.getenv('LLM_PROVIDER', 'ollama')}** (configured in `.env`)",
    examples=["What is (128 * 47) + 395?", "Calculate 1500 * (1.07 ** 5)"],
)

if __name__ == "__main__":
    server_name = os.getenv("GRADIO_SERVER_NAME", "").strip() or None
    port = os.getenv("GRADIO_SERVER_PORT", "").strip()
    demo.launch(
        server_name=server_name,
        server_port=int(port) if port else None,
        theme=gr.themes.Soft(),
        share=True,
        ssr_mode=False,
    )
