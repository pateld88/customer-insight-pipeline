from datetime import datetime
from collections import defaultdict
from models.schemas import RawEvent, IssueLog, CustomerProfile

HIGH_INTENT_BUTTONS = {"start_trial", "contact_sales", "book_demo", "get_started"}


def _parse_ts(ts: str) -> datetime:
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S.%fZ", "%Y-%m-%dT%H:%M:%S+00:00"):
        try:
            return datetime.strptime(ts, fmt)
        except ValueError:
            continue
    raise ValueError(f"Cannot parse timestamp: {ts}")


def build_profiles(
    clean_events: list[RawEvent],
    issues: list[IssueLog]
) -> list[CustomerProfile]:
    # Group events by customer
    by_customer: dict[str, list[RawEvent]] = defaultdict(list)
    for event in clean_events:
        if event.customer_id:
            by_customer[event.customer_id].append(event)

    # Map suspicious flags per customer from injection issues
    injection_flags: dict[str, list[str]] = defaultdict(list)
    for issue in issues:
        if issue.issue_type == "injection_attempt":
            # Trace event_id back to customer — best effort from clean events
            for event in clean_events:
                if event.event_id == issue.event_id:
                    if event.customer_id:
                        injection_flags[event.customer_id].append(issue.detail)

    profiles: list[CustomerProfile] = []

    for customer_id, events in by_customer.items():
        sessions: dict[str, list[RawEvent]] = defaultdict(list)
        for e in events:
            sessions[e.session_id].append(e)

        total_events = len(events)
        session_count = len(sessions)
        pages_visited = list({e.url for e in events if e.type == "page_view" and e.url})

        clicked_high_intent = any(
            e.type == "click"
            and (e.target or "").lower() in HIGH_INTENT_BUTTONS
            for e in events
        )

        purchase_events = [e for e in events if e.type == "purchase"]
        made_purchase = len(purchase_events) > 0
        purchase_amount = sum(
            float(e.amount or 0) for e in purchase_events
        )

        has_deep_scroll = any(
            e.type == "scroll"
            and float(e.scroll_depth or 0) > 0.8
            for e in events
        )

        # Session duration: last_ts - first_ts across all events in that session
        total_duration = 0.0
        for session_events in sessions.values():
            try:
                timestamps = [_parse_ts(e.ts) for e in session_events]
                if len(timestamps) > 1:
                    total_duration += (max(timestamps) - min(timestamps)).total_seconds()
            except ValueError:
                pass

        suspicious = injection_flags.get(customer_id, [])

        profiles.append(CustomerProfile(
            customer_id=customer_id,
            total_events=total_events,
            session_count=session_count,
            pages_visited=pages_visited,
            clicked_high_intent=clicked_high_intent,
            made_purchase=made_purchase,
            purchase_amount=purchase_amount,
            has_deep_scroll=has_deep_scroll,
            suspicious_flags=suspicious,
            session_duration_seconds=total_duration,
        ))

    return profiles
