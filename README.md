# Course Feedback Summarizer (AI-17)

Faculty upload a course-feedback CSV and get ratings, theme counts and an AI summary
(3 strengths, 3 issues, 2 action points) instead of reading every comment.

**Live app:** `<paste your Streamlit Community Cloud link here>`

## Problem and dataset source
Reading hundreds of open comments is slow. This app summarises them theme-wise.
Dataset: `data/course_feedback.csv` - **synthetic** (120 rows, 4 courses), made by `scripts/make_data.py`.
Columns: `response_id, course, faculty_rating, content_rating, comment`.
It includes edge cases: empty comments, abusive comments, and comments containing a name/email.

## AI workflow and prompts
1. Upload CSV -> validate columns -> preview (`st.dataframe`).
2. **pandas** computes average ratings per course and the share of low ratings (1-2).
3. Empty and abusive comments are skipped; names/emails/phones are replaced with `[NAME]`, `[EMAIL]`, `[PHONE]`.
4. **Call 1 (themes):** comments are sent in batches of 40 (only `id` + `comment`). The model returns JSON
   `{"themes":[{"id","theme"}]}` with one of: pace, clarity, examples, assessment, other. Theme counts are computed by pandas.
5. **Call 2 (summary):** a sample of up to 80 comments (id, theme, ratings, text) plus the pandas rating table is sent.
   The model returns JSON with strengths, issues and actions.
6. **Critical rule:** every quote is checked with a Python `in` string match against the original uploaded comments.
   Quotes not found (or abusive) are removed, and the app shows "checked / removed" counts.
7. Download the result as Markdown.

Prompts are in `prompts/`: `themes.txt`, `summary_v1.txt`, `summary_v2.txt`. The whole CSV is never pasted into a prompt.

## Prompting techniques used
Every prompt file in `prompts/` has three labelled parts:

| Type | What it does here |
|------|-------------------|
| **Contextual prompting** | Tells the model who it is helping (college faculty), what the input looks like, and sends real context with each call: course name, number of comments, theme counts and rating facts (computed by pandas). |
| **Rule-based prompting** | Fixed rules: exactly 3 strengths / 3 issues / 2 actions, allowed theme words only, no self-calculated numbers, no abusive text, quotes copied character-for-character (5-15 words). |
| **Structured prompting** | Fixed JSON output format, comments wrapped in `<comments>` tags, one line per comment as `[id|theme|ratings] text`, and "return ONLY JSON". |

## Model
`llama-3.3-70b-versatile` through the **Groq API** (change with `GROQ_MODEL`).

## Run in VS Code (Windows)
1. Unzip the folder, open VS Code -> **File > Open Folder** -> select `course-feedback-summarizer`.
2. Open the terminal: **Terminal > New Terminal**.
3. Create and activate a virtual environment:
   ```
   python -m venv venv
   venv\Scripts\activate
   ```
   (Mac/Linux: `python3 -m venv venv` then `source venv/bin/activate`)
4. Install packages: `pip install -r requirements.txt`
5. Make your key file: copy `.env.example` to `.env` and replace `your_groq_api_key_here` with your key
   (free key from https://console.groq.com).
6. Start the app: `streamlit run app.py` - it opens in your browser at http://localhost:8501
7. Upload `data/course_feedback.csv` and click **Generate AI summary**.

To run the offline tests: `python tests/run_tests.py`

## Deploy (Streamlit Community Cloud)
Push to GitHub -> create app from `app.py` -> App Settings -> Secrets -> add `GROQ_API_KEY = "..."`.
The key is never in the code or the repo.

## Test results
See `test-log.md`.
- Offline tests (`python tests/run_tests.py`, mocked AI): **24 / 24 PASS** (validation, pandas maths, name removal,
  empty + abusive edge cases, invalid AI output, quote verification).
- Live Groq tests: table in `test-log.md` - **fill in after running the app.**

## Improvement and re-test
ONE prompt change: `summary_v1` -> `summary_v2` (strict "copy quotes character-for-character, 5-15 words" rules).
Results of the re-test are recorded in `test-log.md` (Part 3). _Write the honest outcome here after your runs._

## Responsible AI checks
- Names, emails and phone numbers are removed before the API call (pattern based + optional names typed in the sidebar).
  Limitation: a name written in an unusual way may be missed.
- Abusive comments are skipped and abusive quotes/points are removed from the summary.
- Quotes are verified word-for-word; unverified quotes are removed.
- All numbers come from pandas, not from the LLM.
- Only synthetic data is used; no real personal data is uploaded.
- API key is read from `st.secrets` or `.env`; `.env` is git-ignored.

## Project structure
```
app.py            Streamlit UI
core.py           logic (validation, pandas, scrubbing, LLM calls, quote check)
data/             sample CSV
prompts/          all prompts
scripts/          dataset generator
tests/            offline test runner
test-log.md       test results
.env.example      no secrets
```
