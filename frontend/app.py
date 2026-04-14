import time

import httpx
import streamlit as st

API_BASE_URL = "http://127.0.0.1:8000"

# UI display constants
_MAX_TITLE_DISPLAY_LEN = 80
_MAX_PROMPT_DISPLAY_LEN = 60

st.set_page_config(page_title="Story Generator + OSINT Lab", page_icon="🔍", layout="wide")
st.title("Story Generator + OSINT Intelligence Lab")

page = st.sidebar.radio(
    "Navigate",
    ["Generate Story", "Browse Stories", "OSINT Dashboard", "Threat Signals"],
)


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
            f"[{s['status'].upper()}] {s['prompt'][:_MAX_PROMPT_DISPLAY_LEN]}{'...' if len(s['prompt']) > _MAX_PROMPT_DISPLAY_LEN else ''}"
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

# ---------- OSINT Dashboard ----------
elif page == "OSINT Dashboard":
    st.header("🔍 OSINT Intelligence Dashboard")

    # --- Stats ---
    try:
        stats_resp = httpx.get(f"{API_BASE_URL}/osint/stats", timeout=10)
        stats_resp.raise_for_status()
        stats = stats_resp.json()
    except Exception as e:
        st.error(f"Could not load stats: {e}")
        stats = {}

    if stats:
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Total Documents", stats.get("total_documents", 0))
        c2.metric("Total Signals", stats.get("total_signals", 0))
        sev = stats.get("severity_breakdown", {})
        c3.metric("🔴 Critical", sev.get("critical", 0))
        c4.metric("🟠 High", sev.get("high", 0))
        c5.metric("🟡 Medium", sev.get("medium", 0))

    st.divider()

    # --- Ingestion form ---
    st.subheader("Ingest Documents")
    with st.form("ingest_form"):
        query = st.text_input(
            "Search Query",
            placeholder="gain of function virology",
            help="Keywords to search across selected sources",
        )

        try:
            src_resp = httpx.get(f"{API_BASE_URL}/osint/sources", timeout=5)
            available_sources = src_resp.json().get("sources", ["arxiv", "crossref"])
        except Exception:
            available_sources = ["arxiv", "crossref"]

        sources = st.multiselect(
            "Data Sources",
            options=available_sources,
            default=available_sources,
        )
        max_results = st.slider("Max results per source", 5, 50, 10)
        ingest_submitted = st.form_submit_button("🚀 Ingest", type="primary")

    if ingest_submitted:
        if not query.strip():
            st.error("Query cannot be empty.")
        elif not sources:
            st.error("Select at least one source.")
        else:
            with st.spinner("Ingesting documents…"):
                try:
                    r = httpx.post(
                        f"{API_BASE_URL}/osint/ingest",
                        json={"query": query, "sources": sources, "max_per_source": max_results},
                        timeout=60,
                    )
                    r.raise_for_status()
                    result = r.json()
                    st.success(
                        f"✅ Ingested **{result['ingested']}** new document(s), "
                        f"skipped **{result['skipped']}** duplicate(s)."
                    )
                    if result.get("errors"):
                        st.warning("Errors: " + "; ".join(result["errors"]))
                except Exception as exc:
                    st.error(f"Ingestion failed: {exc}")

            # Auto-classify after ingestion
            with st.spinner("Running dual-use classifier…"):
                try:
                    cr = httpx.post(f"{API_BASE_URL}/osint/classify", timeout=60)
                    cr.raise_for_status()
                    cls_result = cr.json()
                    st.info(
                        f"Classified **{cls_result.get('classified', 0)}** document(s), "
                        f"generated **{cls_result.get('total_signals_generated', 0)}** signal(s)."
                    )
                except Exception as exc:
                    st.warning(f"Classification step failed: {exc}")

    st.divider()

    # --- Recent documents table ---
    st.subheader("Recent Documents")

    col_f1, col_f2, col_f3 = st.columns(3)
    with col_f1:
        filter_source = st.selectbox("Filter by source", ["(all)"] + available_sources)
    with col_f2:
        filter_severity = st.selectbox(
            "Filter by risk",
            ["(all)", "critical", "high", "medium", "low", "none"],
        )
    with col_f3:
        doc_limit = st.number_input("Max rows", min_value=5, max_value=200, value=20)

    params: dict = {"limit": doc_limit, "offset": 0}
    if filter_source != "(all)":
        params["source"] = filter_source
    if filter_severity != "(all)":
        params["severity"] = filter_severity

    try:
        docs_resp = httpx.get(f"{API_BASE_URL}/osint/documents/", params=params, timeout=10)
        docs_resp.raise_for_status()
        docs = docs_resp.json()
    except Exception as e:
        st.error(f"Could not load documents: {e}")
        docs = []

    if docs:
        _RISK_BADGE = {
            "critical": "🔴", "high": "🟠", "medium": "🟡",
            "low": "🟢", "none": "⚪", None: "—",
        }
        for doc in docs:
            risk = doc.get("dual_use_risk")
            badge = _RISK_BADGE.get(risk, "—")
            with st.expander(
                f"{badge} [{doc['source'].upper()}] {doc['title'][:_MAX_TITLE_DISPLAY_LEN]}{'…' if len(doc['title']) > _MAX_TITLE_DISPLAY_LEN else ''}",
                expanded=False,
            ):
                meta_cols = st.columns(4)
                meta_cols[0].write(f"**Source**: {doc['source']}")
                meta_cols[1].write(f"**Risk**: {risk or '—'}")
                meta_cols[2].write(f"**Domain**: {doc.get('domain') or '—'}")
                meta_cols[3].write(
                    f"**Published**: {doc['published_date'][:10] if doc.get('published_date') else '—'}"
                )
                if doc.get("authors"):
                    st.write(f"**Authors**: {', '.join(doc['authors'][:5])}")
                if doc.get("url"):
                    st.write(f"[🔗 View source]({doc['url']})")
    else:
        st.info("No documents found. Use the Ingest form above to fetch some.")

# ---------- Threat Signals ----------
elif page == "Threat Signals":
    st.header("⚠️ Threat Signals")
    st.caption(
        "These signals are produced by the keyword-based dual-use classifier. "
        "They are analyst *review items*, not automated enforcement decisions. "
        "Always verify with the source document before acting."
    )

    col_s1, col_s2 = st.columns(2)
    with col_s1:
        sig_severity = st.selectbox(
            "Severity", ["(all)", "critical", "high", "medium", "low"]
        )
    with col_s2:
        sig_type = st.selectbox(
            "Signal Type",
            ["(all)", "biological", "chemical", "nuclear", "cyber", "autonomous_weapons"],
        )

    sig_params: dict = {"limit": 50}
    if sig_severity != "(all)":
        sig_params["severity"] = sig_severity
    if sig_type != "(all)":
        sig_params["signal_type"] = sig_type

    try:
        sig_resp = httpx.get(
            f"{API_BASE_URL}/osint/threat-signals/", params=sig_params, timeout=10
        )
        sig_resp.raise_for_status()
        signals = sig_resp.json()
    except Exception as e:
        st.error(f"Could not load signals: {e}")
        signals = []

    if not signals:
        st.info("No signals found. Ingest and classify some documents first.")
    else:
        _SEV_COLOR = {
            "critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🟢",
        }
        for sig in signals:
            badge = _SEV_COLOR.get(sig["severity"], "⚪")
            header = (
                f"{badge} **{sig['signal_type'].replace('_', ' ').title()}** "
                f"— {sig['severity'].upper()} "
                f"(confidence: {sig['confidence']:.0%})"
            )
            with st.expander(header, expanded=sig["severity"] in ("critical", "high")):
                st.write(sig["explanation"])
                if sig.get("indicators"):
                    st.write(f"**Indicators**: `{'`, `'.join(sig['indicators'])}`")
                if sig.get("requires_review"):
                    st.warning("⚠️ Requires human review before any action is taken.")
                st.caption(f"Document ID: {sig['document_id']} | Signal ID: {sig['id']}")
