import os
import requests
import streamlit as st

from job_agent import BASE_DIR, load_state, load_config, save_state

st.set_page_config(page_title="Job Application Agent", page_icon="💼", layout="wide")
st.title("💼 Job Application Agent")
st.caption("GitHub Actions runs job discovery. This dashboard shows progress, matches and feedback requests.")

def dispatch_workflow():
    repo = os.getenv("GITHUB_REPOSITORY", "")
    token = os.getenv("GITHUB_TOKEN", "")
    workflow = os.getenv("GITHUB_WORKFLOW_FILE", "job-search.yml")
    if not repo or not token:
        st.error("Configure GITHUB_REPOSITORY and GITHUB_TOKEN to trigger GitHub Actions from this dashboard.")
        return
    url = f"https://api.github.com/repos/{repo}/actions/workflows/{workflow}/dispatches"
    response = requests.post(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}, json={"ref": "main"}, timeout=20)
    if response.status_code == 204:
        st.success("Job search workflow triggered. Refresh this page in a minute to see updates.")
    else:
        st.error(f"Could not trigger workflow ({response.status_code}): {response.text[:500]}")

state = load_state()
jobs = state.get("jobs", [])
feedback = [x for x in state.get("feedback", []) if x.get("status") == "open"]
c1, c2, c3, c4 = st.columns(4)
c1.metric("Jobs tracked", len(jobs))
c2.metric("Needs your review", sum(1 for j in jobs if j.get("status") == "ready_for_review"))
c3.metric("Feedback requests", len(feedback))
c4.metric("Last run", (state.get("last_finished_at") or "Not run")[:16].replace("T", " "))

left, right = st.columns([1, 1])
with left:
    st.subheader("Run controls")
    if st.button("▶ Trigger job search", type="primary", use_container_width=True):
        dispatch_workflow()
    st.write("Run status:", state.get("run_status", "not_started"))
    st.write("Last updated:", state.get("updated_at") or "Never")
    st.caption("The workflow can also be started from GitHub → Actions → Job Search.")
with right:
    st.subheader("Progress and errors")
    for event in state.get("events", [])[-8:]:
        st.write(f"{event.get('at','')[:19]} · {event.get('level','info').upper()} · {event.get('message','')}")
    for error in state.get("errors", []):
        st.error(error)

st.divider()
st.subheader("Feedback needed")
if not feedback:
    st.success("No open feedback requests.")
else:
    for idx, item in enumerate(feedback):
        with st.expander(item.get("reason", "Agent needs your input"), expanded=True):
            st.write(item.get("at", ""))
            response = st.text_area("Your feedback", key=f"feedback_{idx}")
            if st.button("Save feedback", key=f"save_feedback_{idx}"):
                item["user_response"] = response
                item["status"] = "answered"
                save_state(state)
                st.success("Feedback saved in the state file. Re-run the workflow after updating your profile if needed.")

st.divider()
st.subheader("Matching jobs")
if not jobs:
    st.info("No jobs yet. Trigger a search or adjust your profile's target titles, locations and minimum score.")
else:
    for idx, job in enumerate(jobs):
        title = f"{job.get('title','Untitled')} · {job.get('company','Unknown company')} · {job.get('match_score',0)}%"
        with st.expander(title):
            st.write("Location:", job.get("location") or "Not specified")
            st.write("Source:", job.get("source"))
            st.write("Why it matched:", ", ".join(job.get("match_reasons", [])))
            st.link_button("Open job posting", job.get("url", "#"))
            st.markdown("**Application brief**")
            st.text(job.get("application_brief", ""))
            st.markdown("**Cover letter draft**")
            st.text_area("Review/edit cover letter", value=job.get("cover_letter_draft", ""), key=f"cover_{idx}", height=180)
            current = job.get("status", "ready_for_review")
            status = st.selectbox("Application status", ["ready_for_review", "applied_manually", "not_interested", "needs_feedback"], index=["ready_for_review", "applied_manually", "not_interested", "needs_feedback"].index(current) if current in ["ready_for_review", "applied_manually", "not_interested", "needs_feedback"] else 0, key=f"status_{idx}")
            if st.button("Save job update", key=f"update_{idx}"):
                job["status"] = status
                save_state(state)
                st.success("Saved. The state file is updated in this dashboard environment.")

with st.sidebar:
    st.header("Profile")
    cfg = load_config()
    p = cfg.get("profile", {})
    st.write("Target roles")
    st.write(", ".join(p.get("target_titles", [])))
    st.write("Locations")
    st.write(", ".join(p.get("locations", [])))
    st.write("Minimum score:", p.get("minimum_match_score", 60))
    st.caption("Edit config.yaml locally or update JOB_AGENT_CONFIG_YAML in GitHub Secrets.")
