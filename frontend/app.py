import time

import httpx
import streamlit as st

API_BASE_URL = "http://127.0.0.1:8000"

st.set_page_config(page_title="Story Generator", page_icon="book", layout="wide")
st.title("Story Generator")

page = st.sidebar.radio("Navigate", ["Generate Story", "Browse Stories"])


def _render_entities(entities: list[dict]) -> None:
    if not entities:
        return
    by_label: dict[str, list[str]] = {}
    for e in entities:
        by_label.setdefault(e["label"], []).append(e["text"])
    with st.expander(f"Named Entities ({len(entities)})", expanded=True):
        for label, texts in sorted(by_label.items()):
            unique = list(dict.fromkeys(texts))
            st.write(f"**{label}**: {', '.join(unique)}")


# ---------- Generate Story Page ----------
if page == "Generate Story":
    st.header("Generate a New Story")

    with st.form("generate_form"):
        prompt = st.text_area(
            "Story Prompt",
            placeholder="A dragon who is afraid of fire...",
            height=120,
        )
        model = st.text_input("Ollama Model", value="cogito:latest")
        submitted = st.form_submit_button("Generate", type="primary")

    if submitted:
        if not prompt.strip():
            st.error("Prompt cannot be empty.")
        else:
            with st.spinner("Submitting..."):
                try:
                    resp = httpx.post(
                        f"{API_BASE_URL}/stories/",
                        json={"prompt": prompt, "model": model},
                        timeout=10,
                    )
                    resp.raise_for_status()
                    data = resp.json()
                except Exception as e:
                    st.error(f"Failed to submit story: {e}")
                    st.stop()

            story_id = data["id"]
            st.success(f"Story submitted! ID: `{story_id}`")

            status_placeholder = st.empty()
            content_placeholder = st.empty()
            completed_story = None

            # Poll until completed, failed, or timeout (4 minutes)
            for _ in range(120):
                try:
                    r = httpx.get(f"{API_BASE_URL}/stories/{story_id}", timeout=5)
                    r.raise_for_status()
                    story = r.json()
                except Exception:
                    time.sleep(2)
                    continue

                status = story["status"]
                status_placeholder.info(f"Status: **{status}**")

                if status == "completed":
                    content_placeholder.markdown("---")
                    content_placeholder.markdown(story["content"])
                    completed_story = story
                    break
                elif status == "failed":
                    status_placeholder.error("Story generation failed.")
                    break

                time.sleep(2)
            else:
                status_placeholder.warning("Timed out waiting for story generation.")

            if completed_story:
                _render_entities(completed_story.get("entities", []))

# ---------- Browse Stories Page ----------
elif page == "Browse Stories":
    st.header("All Stories")

    if st.button("Refresh"):
        st.rerun()

    try:
        resp = httpx.get(f"{API_BASE_URL}/stories/", timeout=10)
        resp.raise_for_status()
        stories = resp.json()
    except Exception as e:
        st.error(f"Could not load stories: {e}")
        st.stop()

    if not stories:
        st.info("No stories yet. Generate one first!")
        st.stop()

    st.write(f"**{len(stories)} stories**")

    selected_id = st.selectbox(
        "Select a story to view",
        options=[s["id"] for s in stories],
        format_func=lambda sid: next(
            f"[{s['status'].upper()}] {s['prompt'][:60]}{'...' if len(s['prompt']) > 60 else ''}"
            for s in stories
            if s["id"] == sid
        ),
    )

    if selected_id:
        try:
            r = httpx.get(f"{API_BASE_URL}/stories/{selected_id}", timeout=5)
            r.raise_for_status()
            story = r.json()
        except Exception as e:
            st.error(f"Could not load story: {e}")
            st.stop()

        col1, col2, col3 = st.columns(3)
        col1.metric("Model", story["model"])
        col2.metric("Status", story["status"])
        col3.metric("Created", story["created_at"][:10])

        st.markdown("**Prompt:**")
        st.info(story["prompt"])

        if story["status"] == "completed":
            st.markdown("**Story:**")
            st.markdown(story["content"])
            _render_entities(story.get("entities", []))
        elif story["status"] == "pending":
            st.warning("This story is queued for generation.")
        elif story["status"] == "generating":
            st.info("This story is currently being generated...")
        elif story["status"] == "failed":
            st.error("Story generation failed.")
