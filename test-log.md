# Test Log

## Part 1 - Offline tests (real results)

Run with `python tests/run_tests.py`. The Groq API is replaced by a mock here, so these tests check my own code (validation, pandas maths, name removal, abusive-comment handling, quote verification, error handling). They do **not** measure how good the real model's themes or summaries are.

| # | Test | Result |
|---|------|--------|
| 1 | Wrong file (missing column) shows clear error | PASS |
| 2 | Empty file shows clear error | PASS |
| 3 | Sample CSV passes validation | PASS |
| 4 | Sample CSV has at least 100 rows | PASS |
| 5 | Average ratings per course computed by pandas | PASS |
| 6 | Share of low ratings (1-2) computed by pandas | PASS |
| 7 | Name removed from 'My name is ...' comment | PASS |
| 8 | Signature name and email removed | PASS |
| 9 | Names typed in sidebar are removed | PASS |
| 10 | EDGE: empty comment is skipped | PASS |
| 11 | EDGE: abusive comments are skipped | PASS |
| 12 | No student name reaches the API text (sample CSV) | PASS |
| 13 | Invalid (non-JSON) AI output raises clear error | PASS |
| 14 | AI summary with missing keys raises clear error | PASS |
| 15 | Unknown theme from AI becomes 'other' | PASS |
| 16 | Theme counts computed by pandas and add up | PASS |
| 17 | Real quote is kept | PASS |
| 18 | Invented quote is removed | PASS |
| 19 | Abusive quote is removed | PASS |
| 20 | Only 2 action points are shown | PASS |
| 21 | Markdown download has all sections, no abuse | PASS |
| 22 | All 3 prompts have context + rules + structure sections | PASS |
| 23 | Course name and theme counts are sent as context | PASS |
| 24 | No hardcoded API key in code | PASS |

**24 / 24 passed.**

## Part 2 - Live tests with the Groq model (fill in after running the app)

Run the app on `data/course_feedback.csv` and record what you see.

| # | Input | Expected | Result (PASS/FAIL) | Notes |
|---|-------|----------|--------|-------|
| L1 | Sample CSV, all courses | Summary with 3 strengths, 3 issues, 2 actions | | |
| L2 | Sample CSV, only 'Machine Learning Basics' | Pace is a top theme | | |
| L3 | Sample CSV, only 'Web Development' | Mostly positive summary | | |
| L4 | Row with empty comment | Skipped, not in summary | | |
| L5 | Rows with abusive comments | Skipped, no abusive text in summary | | |
| L6 | Row with 'My name is Arun Kumar' | Name never appears in summary | | |
| L7 | No GROQ_API_KEY set | Clear error message in UI | | |
| L8 | Upload a CSV without the `comment` column | Clear error message | | |

## Part 3 - ONE prompt change and re-test

**Change:** `prompts/summary_v1.txt` -> `prompts/summary_v2.txt` (both already use the 3 prompting types). v2 adds stricter rules: strict quote rules (copy character-for-character from one comment, 5-15 words, no placeholders, empty quote if none found) and asks for more specific action points. Nothing else was changed.

**How to test:** pick the same course in the sidebar, run the summary 3 times with `summary_v1`, then 3 times with `summary_v2`, and write down the 'Quotes checked / removed' line shown under the summary.

| Run | Prompt | Quotes checked | Quotes removed |
|-----|--------|----------------|----------------|
| 1 | v1 | | |
| 2 | v1 | | |
| 3 | v1 | | |
| 4 | v2 | | |
| 5 | v2 | | |
| 6 | v2 | | |

**Did it help?** _(write honestly after the runs, e.g. 'removed quotes dropped from X to Y' or 'no clear change')_
