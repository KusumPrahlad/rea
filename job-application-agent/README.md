# Job Application Agent

A GitHub-Actions-driven job search and application assistant with a Streamlit dashboard.

## What it does

- Runs job discovery manually from **Actions → Job Search → Run workflow**, or on a schedule.
- Searches public job feeds (currently Arbeitnow and Remotive).
- Scores jobs against your profile, skills, locations and preferences.
- Generates a tailored application brief and cover-letter draft for each match.
- Tracks each opportunity in a persistent JSON state file.
- Shows progress, errors and items needing your feedback in a Streamlit UI.
- Stops at login, CAPTCHA, missing information or a final-submit checkpoint and records what it needs from you.

**Important:** job boards have different terms and application flows. This project does not bypass CAPTCHA, access controls or anti-bot measures. The initial version discovers and prepares applications; it does not blindly submit applications to third-party sites. Final submission should happen only after you review the application and where the employer's process permits automation.

## Project layout

```
job-application-agent/
  app.py
  job_agent.py
  config.example.yaml
  requirements.txt
  data/
    state.json
  .github/workflows/job-search.yml
```

## 1. Configure your profile

Copy `config.example.yaml` to `config.yaml` and edit it. Keep your real resume and private details out of Git. For GitHub Actions, put the profile YAML contents in a repository secret named `JOB_AGENT_CONFIG_YAML`, or commit a sanitized config with no contact details.

Set your skills, target titles, locations, remote preference, experience and exclusions. Add your resume text to the private config as `resume_text` if you want the application brief to quote your experience accurately.

## 2. GitHub Actions setup

1. Push this project to GitHub.
2. In repository **Settings → Actions → General**, allow GitHub Actions to read and write repository contents.
3. Add repository secret `JOB_AGENT_CONFIG_YAML` containing your private config YAML.
4. Open **Actions → Job Application Agent → Run workflow**.
5. Choose a lookback period and minimum match score.

The workflow runs automatically every weekday at 03:30 UTC (09:00 IST). You can change the cron expression in the repository-root `.github/workflows/job-application-agent.yml`.

The workflow at `.github/workflows/job-application-agent.yml` commits updated state to `job-application-agent/data/state.json`. The dashboard reads that state from the checked-out repository. For a separately hosted dashboard, deploy the folder as a Streamlit app and configure the repository URL/token in environment variables (see below).

## 3. Run the dashboard

From this folder:

```bash
python -m pip install -r requirements.txt
streamlit run app.py
```

Open the URL printed by Streamlit (normally http://localhost:8501).

For a hosted dashboard, deploy `app.py` to Streamlit Community Cloud or another Streamlit host, set:
- `GITHUB_REPOSITORY` = `owner/repo`
- `GITHUB_TOKEN` = fine-grained token with Actions: write and Contents: read
- optionally `GITHUB_WORKFLOW_FILE` = `job-search.yml`

The dashboard's **Trigger job search** button dispatches the GitHub Actions workflow when these variables are configured. Without them, it can still display local state and profile configuration.

## 4. Feedback loop

The dashboard shows:
- latest run status and timestamp
- discovered and shortlisted jobs
- application briefs and cover-letter drafts
- jobs marked `needs_feedback` with a reason

When the agent cannot safely proceed (for example, a login wall, CAPTCHA, required question it cannot answer from your profile, or uncertain application field), it records a feedback request rather than guessing. Update the profile or application status and run again.

## Current boundaries

- Public job-feed coverage is limited; job boards may change or rate-limit their APIs.
- The initial version does not log into job portals or submit applications automatically.
- It does not fabricate qualifications, salary history, notice period or answers to employer questions.
- A future browser worker can fill supported forms and pause for review, but should not bypass CAPTCHA or submit without explicit approval.
- GitHub Actions is a batch worker, not a permanently running server. The dashboard is a separate process/service.

## Data and privacy

Do not commit your real resume, phone number, email, address, passwords, cookies or access tokens. Use GitHub Secrets for private configuration. The JSON state contains job URLs, scores and generated application text; review it before making the repository public.
