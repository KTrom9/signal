"""Reusable Signal intelligence source onboarding state."""

import datetime as dt
import uuid

STAGES = (
    "official_channel",
    "discovery_configured",
    "history_discovered",
    "episodes_processed",
    "bets_extracted",
    "duplicates_eliminated",
    "historical_graded",
    "upcoming_published",
    "recents_published",
    "profiles_populated",
    "storage_cleaned",
    "monitoring_enabled",
)

def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()

def create_job(source, days=7, discover_rss=True,
               grade_history=True):

    source = str(source).strip()

    if not source or len(source) > 500:
        raise ValueError("Invalid intelligence source")

    if days not in (3, 7, 14):
        raise ValueError("Invalid historical import period")

    return {
        "id": str(uuid.uuid4()),
        "source": source,
        "status": "queued",
        "created_at": now(),
        "updated_at": now(),
        "config": {
            "history_days": days,
            "discover_rss": bool(discover_rss),
            "grade_history": bool(grade_history),
            "continuous_monitoring": True,
            "cleanup": True,
        },
        "stages": {
            stage: {
                "status": "pending",
                "updated_at": None,
                "error": None,
            }
            for stage in STAGES
        },
        "counts": {
            "episodes_discovered": 0,
            "episodes_processed": 0,
            "episodes_failed": 0,
            "bets_extracted": 0,
            "bets_published": 0,
            "duplicates": 0,
            "bets_graded": 0,
            "handicappers": 0,
        },
    }

def update_stage(job, stage, status, error=None):

    if stage not in STAGES:
        raise ValueError("Unknown onboarding stage")

    if status not in (
        "pending", "running", "complete",
        "failed", "skipped"
    ):
        raise ValueError("Invalid stage status")

    job["stages"][stage] = {
        "status": status,
        "updated_at": now(),
        "error": str(error)[:500] if error else None,
    }

    statuses = [
        item["status"]
        for item in job["stages"].values()
    ]

    if all(s in ("complete", "skipped")
           for s in statuses):
        job["status"] = "complete"
    elif "failed" in statuses:
        job["status"] = "needs_retry"
    else:
        job["status"] = "running"

    job["updated_at"] = now()

    return job

def retry_failed(job):

    for stage in STAGES:
        if job["stages"][stage]["status"] == "failed":
            update_stage(job, stage, "pending")

    job["status"] = "queued"
    job["updated_at"] = now()

    return job

def readiness(job):

    return {
        "completed": sum(
            item["status"] == "complete"
            for item in job["stages"].values()
        ),
        "total": len(STAGES),
        "status": job["status"],
        "counts": job["counts"],
    }
