from fastapi import FastAPI, HTTPException
from data.events import RAW_EVENTS
from models.schemas import CustomerInsight, PipelineReport
from pipeline.cleaner import clean_events
from pipeline.features import build_profiles
from pipeline.insights import generate_insight, generate_all_insights

app = FastAPI(
    title="Customer Insight Pipeline",
    description="Processes raw browser events → cleaning → feature engineering → AI insights",
    version="1.0.0",
)


def _run_pipeline():
    clean_result = clean_events(RAW_EVENTS)
    profiles = build_profiles(clean_result.clean_events, clean_result.issues)
    return clean_result, profiles


@app.get("/customers/{customer_id}/insight", response_model=CustomerInsight)
def get_customer_insight(customer_id: str):
    """Run the full pipeline and return the AI insight for a single customer."""
    clean_result, profiles = _run_pipeline()

    profile = next((p for p in profiles if p.customer_id == customer_id), None)
    if not profile:
        raise HTTPException(
            status_code=404,
            detail=f"Customer '{customer_id}' not found in current event data"
        )

    try:
        return generate_insight(profile)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@app.get("/pipeline/run", response_model=PipelineReport)
def run_pipeline():
    """Run the full pipeline over all events. Returns cleaning report + all customer insights."""
    clean_result, profiles = _run_pipeline()
    insights = generate_all_insights(profiles)

    return PipelineReport(
        total_raw_events=len(RAW_EVENTS),
        clean_events_count=len(clean_result.clean_events),
        issues=clean_result.issues,
        insights=insights,
    )
