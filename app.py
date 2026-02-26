from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional, Literal

from groq import AsyncGroq
from dotenv import load_dotenv
from fastapi import FastAPI
from pydantic import BaseModel

import tools

# Load .env from project root
load_dotenv()

# ====== CONFIG ======
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

groq_client = AsyncGroq(api_key=GROQ_API_KEY)

# ====== LOAD SKILLS ======
def load_skills_md() -> str:
    try:
        with open("skills.md", "r", encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return ""

SKILLS_MD = load_skills_md()

SYSTEM_PROMPT = f"""
You are a Local Assistant that can call local tools.
Follow the policies and procedures in SKILLS.MD strictly.

SKILLS.MD:
{SKILLS_MD}
""".strip()

# ====== TOOL SCHEMAS ======
TOOL_DEFS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List files and folders in a directory (relative to project).",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "read_text_file",
            "description": "Read a UTF-8 text/markdown file and return its contents.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "write_text_file",
            "description": "Write text content to a file (relative to project).",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"}
                },
                "required": ["path", "content"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "summarize_text",
            "description": "Create a short bullet summary of provided text.",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "max_bullets": {"type": "integer", "default": 5}
                },
                "required": ["text"]
            }
        }
    },
]

# ====== TOOL ROUTER ======
def run_tool(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    if name == "list_files":
        return tools.list_files(**args)
    if name == "read_text_file":
        return tools.read_text_file(**args)
    if name == "write_text_file":
        return tools.write_text_file(**args)
    if name == "summarize_text":
        return tools.summarize_text(**args)
    return {"ok": False, "error": f"Unknown tool: {name}"}

# ====== API ======
app = FastAPI(title="Local Assistant (Ollama + Local Tools)")

@app.get("/")
def root():
    return {"ok": True, "message": "Local Assistant is running. Use /docs or POST /chat"}

@app.get("/ping")
def ping():
    return {"ok": True}

# ====== Pydantic Models (OpenAPI-friendly) ======
class Message(BaseModel):
    role: Literal["system", "user", "assistant", "tool"]
    content: Optional[str] = None
    name: Optional[str] = None
    tool_call_id: Optional[str] = None
    tool_calls: Optional[List[Any]] = None

class ChatRequest(BaseModel):
    message: str
    history: Optional[List[Message]] = None  # [{role, content, name?}, ...]

class ChatResponse(BaseModel):
    reply: str
    history: List[Message]

# ====== Groq Client ======
async def groq_chat(messages: List[Dict[str, Any]]) -> Any:
    """
    Calls Groq /chat/completions API.
    """
    return await groq_client.chat.completions.create(
        model=MODEL,
        messages=messages,
        tools=TOOL_DEFS,
    )

# ====== Chat Endpoint ======
@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    # Convert history into plain dicts for Groq payload
    # Pydantic v2 uses model_dump; if you're on v1 replace with .dict()
    history_dicts = [m.model_dump(exclude_none=True) for m in (req.history or [])]

    # Build messages with system prompt
    messages: List[Dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT}] + history_dicts
    messages.append({"role": "user", "content": req.message})

    # 1) Ask model for response (may include tool calls)
    response = await groq_chat(messages)
    groq_msg = response.choices[0].message

    # Convert Groq response object to dict for messages list
    def groq_msg_to_dict(m: Any) -> Dict[str, Any]:
        d: Dict[str, Any] = {"role": m.role, "content": m.content or ""}
        if m.tool_calls:
            d["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.function.name, "arguments": tc.function.arguments}
                }
                for tc in m.tool_calls
            ]
        return d

    msg_dict = groq_msg_to_dict(groq_msg)
    messages.append(msg_dict)

    # 2) If tool calls exist, execute them, append results, then ask again
    tool_calls = groq_msg.tool_calls or []
    tool_call_limit = 5
    used = 0

    while tool_calls and used < tool_call_limit:
        for tc in tool_calls:
            used += 1
            name = tc.function.name
            args_raw = tc.function.arguments or "{}"

            try:
                args = json.loads(args_raw)
            except json.JSONDecodeError:
                args = {}

            result = run_tool(name, args)

            # Groq requires tool_call_id to match the original tool call
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "name": name,
                "content": json.dumps(result, ensure_ascii=False),
            })

        nxt = await groq_chat(messages)
        groq_msg = nxt.choices[0].message
        msg_dict = groq_msg_to_dict(groq_msg)
        messages.append(msg_dict)
        tool_calls = groq_msg.tool_calls or []

    # Final assistant reply
    final = groq_msg.content or ""

    # Return history WITHOUT system message
    out_history_dicts = [m for m in messages if m.get("role") != "system"]

    # Convert dicts back to Message models for a clean OpenAPI schema
    out_history = [Message(**m) for m in out_history_dicts]

    return ChatResponse(reply=final, history=out_history)