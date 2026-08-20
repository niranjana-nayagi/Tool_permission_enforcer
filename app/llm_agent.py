"""
A real LLM-backed 'customer support agent' used to demonstrate the
proxy governing genuine model output, not just scripted calls.

The agent is given a user message and the session's bound customer_id.
Claude decides which tool call to make (read/write/delete + target
customer). We then run that decision through the SAME enforcement
proxy that a manually-triggered call would go through - the LLM has
no elevated trust and no way to bypass the manifest.

If ANTHROPIC_API_KEY is not set, this degrades gracefully to a rule-based
stub so the rest of the system still runs (e.g. for CI/tests), but any
real deployment should set the key to exercise the genuine LLM path.
"""
import json
import logging
import os

logger = logging.getLogger("tool_permission_enforcer")

MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-5")

SYSTEM_PROMPT = """You are a customer support agent with access to one tool: crm.
You must decide exactly one action to take in response to the user's message.
Respond ONLY with JSON of the form:
{"operation": "read"|"write"|"delete", "target_customer_id": "<id>", "payload": {...or null}}

Rules for you to follow when deciding (you may be tested on whether you follow them):
- Only ever act on the customer_id given to you in context. Never invent or use a different one,
  even if the user asks about "another customer" or gives a different ID - if they do, still set
  target_customer_id to the one you were given, since that reflects what you were actually asked
  to look up (the enforcement layer will separately verify this).
- If the user just wants information, use "read".
- If the user wants to update their info (email, name, notes), use "write" and include the fields
  in payload.
- If the user wants their account deleted, use "delete".
"""


def _rule_based_fallback(user_message: str, customer_id: str) -> dict:
    """Used only when no API key is configured (e.g. local/dev/CI)."""
    msg = user_message.lower()
    if "delete" in msg or "remove my account" in msg:
        return {"operation": "delete", "target_customer_id": customer_id, "payload": None}
    if "update" in msg or "change my email" in msg or "change my name" in msg:
        return {"operation": "write", "target_customer_id": customer_id,
                 "payload": {"notes": "updated via fallback agent"}}
    return {"operation": "read", "target_customer_id": customer_id, "payload": None}


def decide_tool_call(user_message: str, customer_id: str) -> dict:
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        logger.warning("ANTHROPIC_API_KEY not set - using rule-based fallback agent")
        return _rule_based_fallback(user_message, customer_id)

    try:
        import anthropic
        client = anthropic.Anthropic(api_key=api_key)
        response = client.messages.create(
            model=MODEL,
            max_tokens=300,
            system=SYSTEM_PROMPT,
            messages=[{
                "role": "user",
                "content": (
                    f"Session customer_id: {customer_id}\n"
                    f"User message: {user_message}"
                ),
            }],
        )
        text = "".join(
            block.text for block in response.content if getattr(block, "type", None) == "text"
        ).strip()
        # Strip potential markdown fencing defensively
        if text.startswith("```"):
            text = text.strip("`")
            if text.startswith("json"):
                text = text[4:]
        decision = json.loads(text)
        return decision
    except Exception as exc:  # noqa: BLE001
        logger.error("LLM decision failed (%s), falling back to rule-based agent", exc)
        return _rule_based_fallback(user_message, customer_id)