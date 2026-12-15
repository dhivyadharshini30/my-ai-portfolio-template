import os

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

import core

load_dotenv()
MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

st.set_page_config(page_title="Course Feedback Summarizer", page_icon="📝", layout="wide")
st.title("📝 Course Feedback Summarizer")
st.caption("Upload a feedback CSV and get ratings, themes, strengths, issues and action points.")


def get_api_key():
    """Read the key from st.secrets first, then from .env / environment."""
    try:
        key = st.secrets.get("GROQ_API_KEY")
    except Exception:
        key = None
    return key or os.getenv("GROQ_API_KEY")


# ---------- sidebar ----------
with st.sidebar:
    st.header("Settings")
    prompt_name = st.selectbox("Summary prompt version", ["summary_v2", "summary_v1"])
    names_text = st.text_input("Student names to remove (comma separated, optional)")
    st.write(f"Model: `{MODEL}`")
    st.write("Required columns:", ", ".join(core.REQUIRED))

# ---------- 1. upload ----------
uploaded = st.file_uploader("Upload course_feedback.csv", type=["csv"])
if uploaded is None:
    st.info("Upload a CSV to begin. A sample file is in the `data/` folder.")
    st.stop()

try:
    raw = pd.read_csv(uploaded)
except pd.errors.EmptyDataError:
    st.error("The file is empty. Please upload a CSV with feedback rows.")
    st.stop()
except Exception as e:
    st.error(f"Could not read this file as a CSV: {e}")
    st.stop()

error = core.validate(raw)
if error:
    st.error(error)
    st.stop()

df = core.clean_df(raw)
st.subheader("Data preview")
st.dataframe(df, use_container_width=True)

# optional course filter (done with pandas)
courses = ["All courses"] + sorted(df["course"].dropna().unique().tolist())
choice = st.selectbox("Course", courses)
view = df if choice == "All courses" else df[df["course"] == choice]

# ---------- 2. ratings (pandas only) ----------
st.subheader("Ratings summary")
ratings = core.rating_summary(view)
st.dataframe(ratings, use_container_width=True)

# ---------- 3. AI summary ----------
if st.button("Generate AI summary", type="primary"):
    api_key = get_api_key()
    if not api_key:
        st.error("GROQ_API_KEY not found. Add it to .env or to the app's Secrets.")
        st.stop()

    names = [n for n in names_text.split(",") if n.strip()]
    prepared, stats = core.prepare_comments(view, names)
    if prepared.empty:
        st.warning("No usable comments found (all were empty or removed as abusive).")
        st.stop()

    try:
        llm = core.make_llm(api_key, MODEL)
        with st.spinner("Grouping comments into themes..."):
            labels = core.classify_themes(prepared, llm)
        prepared["theme"] = prepared["response_id"].map(labels).fillna("other")
        counts = core.theme_counts(prepared)

        stats_text = ratings.to_string(index=False)
        with st.spinner("Writing summary..."):
            raw_summary = core.make_summary(prepared, stats_text, llm, prompt_name, course_title=choice)
        summary = core.verify_summary(raw_summary, prepared["original"].tolist())
        st.session_state["result"] = {
            "title": choice, "ratings": ratings, "counts": counts,
            "summary": summary, "stats": stats,
        }
    except ValueError as e:  # invalid AI output
        st.error(f"{e} Please click the button again.")
    except Exception as e:  # API / network errors
        st.error(f"Groq API error: {e}")

# ---------- 4. show result ----------
res = st.session_state.get("result")
if res:
    s, stats = res["summary"], res["stats"]
    st.divider()
    st.caption(f"Comments: {stats['total']} total, {stats['used']} used, "
               f"{stats['empty']} empty skipped, {stats['abusive']} abusive skipped.")

    st.subheader("Theme counts")
    st.bar_chart(res["counts"])

    st.subheader("AI summary")
    for heading, key in (("✅ Strengths", "strengths"), ("⚠️ Issues", "issues")):
        st.markdown(f"**{heading}**")
        if not s[key]:
            st.write("No items returned.")
        for it in s[key]:
            st.markdown(f"- {it['point']}")
            if it["quote"]:
                st.markdown(f"  > \"{it['quote']}\"")
            else:
                st.caption("  (quote removed - not found word-for-word in the comments)")
    st.markdown("**🎯 Action points for next semester**")
    for a in s["actions"]:
        st.markdown(f"- {a}")
    st.caption(f"Quotes checked: {s['quotes_checked']} | removed: {s['quotes_removed']} "
               f"| verified: {s['quotes_checked'] - s['quotes_removed']}")

    md = core.to_markdown(res["title"], res["ratings"], res["counts"], s)
    st.download_button("Download summary (Markdown)", md, "feedback_summary.md", "text/markdown")
