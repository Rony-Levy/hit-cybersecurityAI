import os
import json
from typing import Annotated, Dict

import chainlit as cl
from autogen import ConversableAgent, register_function
from autogen.events.agent_events import ExecuteFunctionEvent, ExecutedFunctionEvent

SYNTHETIC_LOGIN_EVENTS = [
    {"event_id": "EVT-101", "user": "alice", "status": "success", "source_ip": "10.0.1.12", "timestamp": "2026-11-29T08:05:00Z"},
    {"event_id": "EVT-102", "user": "bob", "status": "failed", "source_ip": "192.168.1.45", "timestamp": "2026-11-29T08:12:10Z"},
    {"event_id": "EVT-103", "user": "bob", "status": "failed", "source_ip": "192.168.1.45", "timestamp": "2026-11-29T08:12:45Z"},
    {"event_id": "EVT-104", "user": "bob", "status": "locked", "source_ip": "192.168.1.45", "timestamp": "2026-11-29T08:13:02Z"},
    {"event_id": "EVT-105", "user": "charlie", "status": "success", "source_ip": "10.0.1.19", "timestamp": "2026-11-29T09:00:15Z"},
    {"event_id": "EVT-106", "user": "dana", "status": "failed", "source_ip": "172.16.0.88", "timestamp": "2026-11-29T09:21:40Z"},
]

VALID_STATUSES = {"success", "failed", "locked"}


def summarize_login_events(
    status: Annotated[
        str,
        "Authentication event status to summarize. Must be one of: 'success', 'failed', 'locked'.",
    ],
) -> Dict:
    """Count and summarize synthetic login events matching a given status."""
    normalized_status = status.strip().lower()
    if normalized_status not in VALID_STATUSES:
        return {
            "ok": False,
            "error": "invalid_status",
            "message": (
                f"Unsupported status '{status}'. "
                f"Allowed values are: {', '.join(sorted(VALID_STATUSES))}."
            ),
        }

    matching = [e for e in SYNTHETIC_LOGIN_EVENTS if e["status"] == normalized_status]
    affected_users = sorted({e["user"] for e in matching})
    source_ips = sorted({e["source_ip"] for e in matching})

    return {
        "ok": True,
        "status": normalized_status,
        "matching_count": len(matching),
        "total_events_in_log": len(SYNTHETIC_LOGIN_EVENTS),
        "affected_users": affected_users,
        "distinct_source_ips": source_ips,
    }


SYSTEM_PROMPT = """You are a focused Cybersecurity Login Audit Assistant.
Your purpose is to answer questions about synthetic authentication events in an in-memory log by calling the `summarize_login_events` tool.

Rules:
1. Always call `summarize_login_events(status=...)` when the user asks about login counts, affected users, or source IPs for a status ('success', 'failed', or 'locked').
2. Never invent event counts, usernames, or IP addresses. Base your final explanation strictly on the structured JSON output returned by the tool.
3. If the user asks about an unsupported status, pass their requested status to `summarize_login_events` so the tool validates it, and clearly report the validation error and allowed values.
4. You cannot inspect real production logs, external networks, or perform remediation actions; state this limitation if asked."""


def _build_llm_config() -> Dict:
    api_key = os.getenv("API_KEY") or os.getenv("OPENAI_API_KEY")
    base_url = os.getenv("API_BASE_URL", "https://api.groq.com/openai/v1")
    model = os.getenv("MODEL", "qwen/qwen3-32b")
    return {
        "config_list": [
            {
                "model": model,
                "api_key": api_key,
                "base_url": base_url,
            }
        ],
        "temperature": 0.0,
    }


def _format_content(content) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    try:
        return json.dumps(content, indent=2)
    except TypeError:
        return str(content)


@cl.on_chat_start
async def on_chat_start():
    assistant = ConversableAgent(
        name="login_audit_agent",
        system_message=SYSTEM_PROMPT,
        llm_config=_build_llm_config(),
        human_input_mode="NEVER",
    )
    user_proxy = ConversableAgent(
        name="user_proxy",
        llm_config=False,
        human_input_mode="NEVER",
        max_consecutive_auto_reply=2,
        is_termination_msg=lambda msg: not msg.get("tool_calls"),
    )
    register_function(
        summarize_login_events,
        caller=assistant,
        executor=user_proxy,
        name="summarize_login_events",
        description="Count and summarize synthetic login events matching a given status ('success', 'failed', or 'locked').",
    )
    cl.user_session.set("assistant", assistant)
    cl.user_session.set("user_proxy", user_proxy)
    await cl.Message(
        content=(
            "Welcome to the **Cybersecurity Login Audit Assistant**.\n"
            "Ask me to summarize synthetic login events by status (`success`, `failed`, or `locked`)."
        )
    ).send()


@cl.on_message
async def on_message(message: cl.Message):
    assistant: ConversableAgent = cl.user_session.get("assistant")
    user_proxy: ConversableAgent = cl.user_session.get("user_proxy")

    response = await user_proxy.a_run(
        recipient=assistant,
        message=message.content,
        clear_history=False,
    )

    tool_inputs = {}
    async for event in response.events:
        if isinstance(event, ExecuteFunctionEvent):
            event_data = event.content
            tool_key = getattr(event_data, "call_id", None) or event_data.func_name
            args = getattr(event_data, "arguments", None)
            tool_inputs[tool_key] = {
                "name": event_data.func_name,
                "input": _format_content(args) if args else "(no arguments)",
            }
            continue

        if not isinstance(event, ExecutedFunctionEvent):
            continue

        event_data = event.content
        tool_key = getattr(event_data, "call_id", None) or event_data.func_name
        step_data = tool_inputs.get(
            tool_key,
            {
                "name": event_data.func_name,
                "input": "(no arguments)",
            },
        )
        async with cl.Step(name=step_data["name"], type="tool") as step:
            step.input = step_data["input"]
            step.output = _format_content(event_data.content)

    summary = await response.summary
    await cl.Message(content=_format_content(summary)).send()
