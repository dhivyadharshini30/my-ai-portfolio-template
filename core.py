"""Core logic for the Course Feedback Summarizer.

Rules followed here:
- All counts / averages / percentages are computed with pandas (never by the LLM).
- Student names are scrubbed before any text is sent to the API.
- Every quote is checked with a plain Python string match against the original comments.
"""
import json
import re
from pathlib import Path

import pandas as pd

REQUIRED = ["response_id", "course", "faculty_rating", "content_rating", "comment"]
THEMES = ["pace", "clarity", "examples", "assessment", "other"]
ABUSE_WORDS = ["idiot", "stupid", "moron", "dumb", "bastard", "crap", "shut up", "fool"]
PROMPT_DIR = Path(__file__).parent / "prompts"


# ---------- data handling ----------
def validate(df):
    """Return an error message, or None if the file is fine."""
    if df is None or df.empty:
        return "The file is empty. Please upload a CSV with feedback rows."
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        return "Wrong file: missing required column(s): " + ", ".join(missing)
    return None


def clean_df(df):
    df = df.copy()
    df["faculty_rating"] = pd.to_numeric(df["faculty_rating"], errors="coerce")
    df["content_rating"] = pd.to_numeric(df["content_rating"], errors="coerce")
    df["comment"] = df["comment"].fillna("").astype(str)
    df["response_id"] = df["response_id"].astype(str)
    return df


def rating_summary(df):
    """Average ratings and share of low ratings (1-2) per course, using pandas."""
    g = df.groupby("course")
    out = pd.DataFrame({
        "responses": g.size(),
        "avg_faculty": g["faculty_rating"].mean().round(2),
        "avg_content": g["content_rating"].mean().round(2),
        "low_faculty_%": g["faculty_rating"].apply(lambda s: (s <= 2).mean() * 100).round(1),
        "low_content_%": g["content_rating"].apply(lambda s: (s <= 2).mean() * 100).round(1),
    })
    return out.reset_index()


# ---------- responsible AI: names + abuse ----------
def scrub_text(text, extra_names=()):
    """Replace emails, phone numbers, simple name patterns and given names with placeholders."""
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "[EMAIL]", text)
    text = re.sub(r"\b\d[\d\s-]{8,}\d\b", "[PHONE]", text)
    # "my name is Arun Kumar"
    text = re.sub(r"(?i:my name is|i am called|call me)\s+[A-Z][a-z]+(?:\s[A-Z][a-z]+)?", "[NAME]", text)
    # signatures such as "- Priya Sharma" at the end
    text = re.sub(r"(?:\s[-\u2014\u2013]|\s?(?i:regards|thanks|thank you),)\s*[A-Z][a-z]+(?:\s[A-Z][a-z]+)?\s*$", " [NAME]", text)
    for name in extra_names:
        name = name.strip()
        if name:
            text = re.sub(r"\b" + re.escape(name) + r"\b", "[NAME]", text, flags=re.IGNORECASE)
    return text


def is_abusive(text):
    t = text.lower()
    return any(re.search(r"\b" + re.escape(w) + r"\b", t) for w in ABUSE_WORDS)


def prepare_comments(df, extra_names=()):
    """Drop empty + abusive comments, scrub names. Returns (prepared_df, stats)."""
    stats = {"total": len(df), "empty": 0, "abusive": 0}
    rows = []
    for r in df.itertuples():
        original = r.comment.strip()
        if not original:
            stats["empty"] += 1
            continue
        if is_abusive(original):
            stats["abusive"] += 1
            continue
        rows.append({
            "response_id": r.response_id,
            "course": r.course,
            "faculty_rating": r.faculty_rating,
            "content_rating": r.content_rating,
            "original": original,
            "clean": scrub_text(original, extra_names),
        })
    stats["used"] = len(rows)
    return pd.DataFrame(rows, columns=["response_id", "course", "faculty_rating",
                                       "content_rating", "original", "clean"]), stats


# ---------- LLM helpers ----------
def load_prompt(name):
    return (PROMPT_DIR / f"{name}.txt").read_text(encoding="utf-8")


def make_llm(api_key, model):
    """Return a function llm(system, user) -> str that calls the Groq API."""
    from groq import Groq
    client = Groq(api_key=api_key)

    def llm(system, user):
        resp = client.chat.completions.create(
            model=model,
            temperature=0,
            response_format={"type": "json_object"},
            messages=[{"role": "system", "content": system},
                      {"role": "user", "content": user}],
        )
        return resp.choices[0].message.content

    return llm


def parse_json(text):
    """Parse JSON from the model; raise ValueError with a clear message if invalid."""
    try:
        return json.loads(text)
    except Exception:
        pass
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(text[start:end + 1])
        except Exception:
            pass
    raise ValueError("The AI returned output that is not valid JSON.")


def classify_themes(prepared, llm, batch_size=40):
    """Ask the LLM to label each comment with ONE theme. Returns {response_id: theme}."""
    system = load_prompt("themes")
    labels = {}
    for i in range(0, len(prepared), batch_size):
        chunk = prepared.iloc[i:i + batch_size]
        payload = [{"id": r.response_id, "comment": r.clean[:400]} for r in chunk.itertuples()]
        data = parse_json(llm(system, json.dumps(payload)))
        items = data.get("themes")
        if not isinstance(items, list):
            raise ValueError("The AI theme output has no 'themes' list.")
        for item in items:
            theme = str(item.get("theme", "other")).lower().strip()
            labels[str(item.get("id"))] = theme if theme in THEMES else "other"
    return labels


def theme_counts(prepared):
    """Theme counts computed with pandas."""
    return prepared["theme"].value_counts().reindex(THEMES, fill_value=0)


def make_summary(prepared, stats_text, llm, prompt_name="summary_v2", max_comments=80, course_title="All courses"):
    """Ask the LLM for strengths / issues / actions. Sends only a sample of needed columns."""
    sample = prepared.sample(min(max_comments, len(prepared)), random_state=1)
    lines = [f"[{r.response_id}|{r.theme}|faculty={r.faculty_rating:g}|content={r.content_rating:g}] {r.clean[:300]}"
             for r in sample.itertuples()]
    counts = theme_counts(prepared)
    context = (f"COURSE: {course_title}\n"
               f"COMMENTS USED: {len(prepared)}\n"
               "THEME COUNTS (computed by code): " + ", ".join(f"{t}={int(n)}" for t, n in counts.items()) + "\n"
               "RATING FACTS (computed by code, do not recalculate):\n" + stats_text)
    user = context + "\n\n<comments>\n" + "\n".join(lines) + "\n</comments>"
    data = parse_json(llm(load_prompt(prompt_name), user))
    for key in ("strengths", "issues", "actions"):
        if not isinstance(data.get(key), list):
            raise ValueError(f"The AI summary is missing the '{key}' list.")
    return data


# ---------- the critical rule: verify quotes ----------
def verify_quotes(items, original_comments):
    """Keep a quote only if it appears word-for-word in an uploaded comment.

    Returns (clean_items, n_checked, n_removed).
    """
    checked = removed = 0
    clean = []
    for item in items:
        if not isinstance(item, dict):
            continue
        point = str(item.get("point", "")).strip()
        if not point or is_abusive(point):
            continue
        quote = str(item.get("quote", "")).strip()
        verified = None
        if quote:
            checked += 1
            if not is_abusive(quote) and any(quote in c for c in original_comments):
                verified = quote
            else:
                removed += 1
        clean.append({"point": point, "quote": verified})
    return clean, checked, removed


def verify_summary(data, original_comments):
    strengths, c1, r1 = verify_quotes(data["strengths"][:3], original_comments)
    issues, c2, r2 = verify_quotes(data["issues"][:3], original_comments)
    actions = [str(a).strip() for a in data["actions"][:2] if str(a).strip() and not is_abusive(str(a))]
    return {"strengths": strengths, "issues": issues, "actions": actions,
            "quotes_checked": c1 + c2, "quotes_removed": r1 + r2}


def to_markdown(title, ratings_df, counts, summary):
    md = [f"# Course Feedback Summary - {title}", "", "## Ratings", "",
          ratings_df.to_markdown(index=False) if _has_tabulate() else ratings_df.to_string(index=False),
          "", "## Theme counts", ""]
    md += [f"- {t}: {int(n)}" for t, n in counts.items()]
    for heading, key in (("Strengths", "strengths"), ("Issues", "issues")):
        md += ["", f"## {heading}", ""]
        for i, it in enumerate(summary[key], 1):
            md.append(f"{i}. {it['point']}")
            md.append(f'   - Quote: "{it["quote"]}"' if it["quote"] else "   - Quote: (removed - not found in comments)")
    md += ["", "## Action points for next semester", ""]
    md += [f"{i}. {a}" for i, a in enumerate(summary["actions"], 1)]
    md += ["", f"_Quotes checked: {summary['quotes_checked']}, removed: {summary['quotes_removed']}_", ""]
    return "\n".join(md)


def _has_tabulate():
    try:
        import tabulate  # noqa: F401
        return True
    except ImportError:
        return False
