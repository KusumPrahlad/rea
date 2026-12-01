from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any

import requests
import yaml

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
STATE_FILE = DATA_DIR / "state.json"
CONFIG_FILE = BASE_DIR / "config.yaml"
HEADERS = {"User-Agent": "JobApplicationAgent/0.1 (personal job-search assistant)"}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_config() -> dict[str, Any]:
    raw = os.getenv("JOB_AGENT_CONFIG_YAML")
    if raw:
        return yaml.safe_load(raw) or {}
    if CONFIG_FILE.exists():
        return yaml.safe_load(CONFIG_FILE.read_text(encoding="utf-8")) or {}
    example = BASE_DIR / "config.example.yaml"
    return yaml.safe_load(example.read_text(encoding="utf-8")) or {}


def load_state() -> dict[str, Any]:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    return {"updated_at": None, "run_status": "not_started", "jobs": [], "events": [], "feedback": []}


def save_state(state: dict[str, Any]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    state["updated_at"] = now_iso()
    STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def clean_text(value: Any) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(value))).strip()


def fetch_arbeitnow(limit: int) -> list[dict[str, Any]]:
    response = requests.get("https://www.arbeitnow.com/api/job-board-api", headers=HEADERS, timeout=25)
    response.raise_for_status()
    payload = response.json()
    jobs = payload.get("data", []) if isinstance(payload, dict) else []
    result = []
    for item in jobs[:limit]:
        result.append({
            "source": "Arbeitnow",
            "id": str(item.get("slug") or item.get("url") or ""),
            "title": clean_text(item.get("title")),
            "company": clean_text(item.get("company_name")),
            "location": clean_text(item.get("location")),
            "description": clean_text(item.get("description")),
            "url": item.get("url", ""),
            "created_at": item.get("created_at"),
            "remote": bool(item.get("remote")),
            "tags": item.get("tags") or [],
        })
    return result


def fetch_remotive(limit: int) -> list[dict[str, Any]]:
    response = requests.get("https://remotive.com/api/remote-jobs", params={"limit": limit}, headers=HEADERS, timeout=25)
    response.raise_for_status()
    payload = response.json()
    result = []
    for item in payload.get("jobs", [])[:limit]:
        result.append({
            "source": "Remotive",
            "id": str(item.get("id") or item.get("url") or ""),
            "title": clean_text(item.get("title")),
            "company": clean_text(item.get("company_name")),
            "location": clean_text(item.get("candidate_required_location")),
            "description": clean_text(item.get("description")),
            "url": item.get("url", ""),
            "created_at": item.get("publication_date"),
            "remote": True,
            "tags": item.get("tags") or [],
        })
    return result


def score_job(job: dict[str, Any], profile: dict[str, Any]) -> tuple[int, list[str]]:
    title = job.get("title", "").lower()
    location = job.get("location", "").lower()
    text = " ".join([title, job.get("description", ""), " ".join(job.get("tags", []))]).lower()
    reasons: list[str] = []
    skills = [str(x).lower() for x in profile.get("skills", [])]
    targets = [str(x).lower() for x in profile.get("target_titles", [])]
    locations = [str(x).lower() for x in profile.get("locations", [])]
    excluded = [str(x).lower() for x in profile.get("excluded_keywords", [])]

    if any(term in text for term in excluded):
        return 0, ["Excluded by keyword preference"]

    title_hits = [x for x in targets if x in title]
    skill_hits = [x for x in skills if x in text]
    location_hit = bool(profile.get("remote_only") and job.get("remote"))
    if not location_hit:
        location_hit = any(x in location for x in locations) or (job.get("remote") and "remote" in locations)
    score = min(45, len(title_hits) * 25) + min(40, len(skill_hits) * 8)
    score += 15 if location_hit else 0
    if title_hits:
        reasons.append("Target role: " + ", ".join(title_hits[:3]))
    if skill_hits:
        reasons.append("Matching skills: " + ", ".join(skill_hits[:8]))
    if location_hit:
        reasons.append("Location/remote preference matched")
    if not location_hit:
        score = min(score, 59)
        reasons.append("Location not confirmed; score capped")
    return min(score, 100), reasons


def make_application_brief(job: dict[str, Any], profile: dict[str, Any], resume_text: str) -> dict[str, str]:
    skills = profile.get("skills", [])
    matched = [s for s in skills if str(s).lower() in (job.get("description", "") + " " + job.get("title", "")).lower()]
    evidence = resume_text.strip() or "No resume text provided. Add verified experience and achievements to your private profile."
    brief = (
        f"Role: {job.get('title')} at {job.get('company')}\n"
        f"Why it may fit: {', '.join(matched) if matched else 'Role/title alignment needs manual review.'}\n"
        f"Candidate evidence to review: {evidence[:1800]}"
    )
    cover = (
        f"Hello Hiring Team,\n\n"
        f"I’m interested in the {job.get('title')} opportunity at {job.get('company')}. "
        f"My background includes {', '.join(matched[:6]) if matched else 'experience relevant to this role'}. "
        f"I would welcome the opportunity to discuss how my verified experience can contribute to your team.\n\n"
        f"Regards,\n{profile.get('candidate_name') or 'Candidate'}"
    )
    return {"application_brief": brief, "cover_letter_draft": cover}


def run_search() -> dict[str, Any]:
    config = load_config()
    profile = config.get("profile", {})
    sources = config.get("sources", {})
    state = load_state()
    state["run_status"] = "running"
    state["last_started_at"] = now_iso()
    state["events"] = [{"at": now_iso(), "level": "info", "message": "Job search started"}]
    save_state(state)

    fetched: list[dict[str, Any]] = []
    errors: list[str] = []
    limit = int(sources.get("max_jobs_per_source", 100))
    if sources.get("arbeitnow", True):
        try:
            fetched.extend(fetch_arbeitnow(limit))
            state["events"].append({"at": now_iso(), "level": "success", "message": "Arbeitnow feed retrieved"})
        except Exception as exc:
            errors.append(f"Arbeitnow: {exc}")
    if sources.get("remotive", True):
        try:
            fetched.extend(fetch_remotive(limit))
            state["events"].append({"at": now_iso(), "level": "success", "message": "Remotive feed retrieved"})
        except Exception as exc:
            errors.append(f"Remotive: {exc}")

    existing = {j.get("url"): j for j in state.get("jobs", []) if j.get("url")}
    minimum = int(profile.get("minimum_match_score", 60))
    for job in fetched:
        if not job.get("url"):
            continue
        score, reasons = score_job(job, profile)
        if score < minimum:
            continue
        brief = make_application_brief(job, profile, config.get("resume_text", ""))
        previous = existing.get(job["url"], {})
        existing[job["url"]] = {
            **previous, **job, "match_score": score, "match_reasons": reasons,
            **brief, "status": previous.get("status", "ready_for_review"),
            "feedback_required": previous.get("feedback_required", False),
        }

    state["jobs"] = sorted(existing.values(), key=lambda x: x.get("match_score", 0), reverse=True)
    state["last_finished_at"] = now_iso()
    state["run_status"] = "completed_with_errors" if errors else "completed"
    state["errors"] = errors
    state["events"].append({"at": now_iso(), "level": "info", "message": f"Search complete. {len(fetched)} fetched; {len(state['jobs'])} matching jobs tracked."})
    if errors:
        state["feedback"] = [{"at": now_iso(), "reason": e, "status": "open"} for e in errors]
    save_state(state)
    return state


if __name__ == "__main__":
    run_search()
