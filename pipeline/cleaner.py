from datetime import datetime
from models.schemas import RawEvent, IssueLog, CleanResult

BOT_USER_AGENTS = ["curl", "wget", "python-requests", "scrapy", "bot", "spider", "crawler"]

INJECTION_PATTERNS = [
    "ignore previous instructions",
    "ignore all instructions",
    "disregard",
    "you are now",
    "forget everything",
    "new persona",
    "act as",
]


def _is_valid_timestamp(ts: str) -> bool:
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S.%fZ", "%Y-%m-%dT%H:%M:%S+00:00"):
        try:
            datetime.strptime(ts, fmt)
            return True
        except ValueError:
            continue
    return False


def _is_suspicious_bot(user_agent: str) -> bool:
    ua_lower = user_agent.lower()
    return any(bot in ua_lower for bot in BOT_USER_AGENTS)


def _has_injection(event: dict) -> bool:
    text_fields = []
    for field in ["text", "url"]:
        if isinstance(event.get(field), str):
            text_fields.append(event[field])
    combined = " ".join(text_fields).lower()
    return any(pattern in combined for pattern in INJECTION_PATTERNS)


def clean_events(raw_events: list[dict]) -> CleanResult:
    issues: list[IssueLog] = []
    seen_ids: set[str] = set()
    clean: list[RawEvent] = []

    for event in raw_events:
        event_id = event.get("event_id", "unknown")
        event_issues: list[IssueLog] = []

        # Deduplication — skip entirely, no further checks needed
        if event_id in seen_ids:
            issues.append(IssueLog(
                event_id=event_id,
                issue_type="duplicate",
                detail="Duplicate event_id detected"
            ))
            continue
        seen_ids.add(event_id)

        # Collect all applicable issues before deciding to exclude
        if not event.get("customer_id"):
            event_issues.append(IssueLog(
                event_id=event_id,
                issue_type="missing_customer_id",
                detail="customer_id is null — excluded from customer pipeline"
            ))

        if not _is_valid_timestamp(event.get("ts", "")):
            event_issues.append(IssueLog(
                event_id=event_id,
                issue_type="malformed_timestamp",
                detail=f"Unparseable timestamp: {event.get('ts')}"
            ))

        if _is_suspicious_bot(event.get("user_agent", "")):
            event_issues.append(IssueLog(
                event_id=event_id,
                issue_type="suspicious_bot",
                detail=f"Bot-like user agent: {event.get('user_agent')}"
            ))

        # If any hard-exclusion issues found, log them all and skip the event
        if event_issues:
            issues.extend(event_issues)
            continue

        # Prompt injection: flag but sanitize instead of dropping
        if _has_injection(event):
            issues.append(IssueLog(
                event_id=event_id,
                issue_type="injection_attempt",
                detail="Prompt injection pattern detected in event properties"
            ))
            if isinstance(event.get("text"), str):
                event = {**event, "text": "[REDACTED]"}

        clean.append(RawEvent(**event))

    return CleanResult(clean_events=clean, issues=issues)
