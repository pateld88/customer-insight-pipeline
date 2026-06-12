import os
import json
import logging
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

logger = logging.getLogger(__name__)

INJECTION_PATTERNS = [
    "ignore previous instructions",
    "ignore all instructions",
    "disregard",
    "you are now",
    "forget everything",
    "new persona",
    "act as",
]

STUB_INSIGHT = {
    "customer_id": "__STUB__",
    "summary": "Stub mode active — no API key configured. This is a placeholder insight.",
    "engagement_level": "medium",
    "risk_flags": [],
    "confidence": 0.0,
    "recommended_follow_up": "Configure GROQ_API_KEY to enable real insights."
}


def check_injection(text: str) -> bool:
    """Returns True if prompt injection patterns are detected."""
    lowered = text.lower()
    return any(pattern in lowered for pattern in INJECTION_PATTERNS)


def sanitize_for_prompt(profile_dict: dict) -> dict:
    """Remove or redact any field values that contain injection patterns."""
    sanitized = {}
    for k, v in profile_dict.items():
        if isinstance(v, str) and check_injection(v):
            sanitized[k] = "[REDACTED]"
        elif isinstance(v, list):
            sanitized[k] = [
                "[REDACTED]" if isinstance(item, str) and check_injection(item) else item
                for item in v
            ]
        else:
            sanitized[k] = v
    return sanitized


def is_stub_mode() -> bool:
    return not bool(os.getenv("GROQ_API_KEY"))


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=4),
    retry=retry_if_exception_type(Exception),
    reraise=True
)
def call_groq_with_retry(client, messages: list[dict]) -> str:
    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=messages,
        temperature=0.2,
        response_format={"type": "json_object"},
    )
    return response.choices[0].message.content