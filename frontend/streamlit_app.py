"""
Streamlit UI. Talks to the FastAPI backend over HTTP/SSE instead of
importing backend code in-process — this is what makes the backend
independently deployable/scalable and lets other clients (CLI, another
frontend) reuse the same API.
"""
from __future__ import annotations

import os

import requests
import streamlit as st

BACKEND_URL = os.environ.get("BACKEND_URL", "http://localhost:8000")
BACKEND_API_KEY = os.environ.get("BACKEND_API_KEY", "")

st.set_page_config(page_title="AutoGen Literature Review Assistant", page_icon="📚")
st.title("📚 AI Literature Review Assistant")
st.caption("Multi-agent (arXiv search + summarizer) literature review, powered by free-tier LLMs.")

with st.sidebar:
    st.subheader("Backend status")
    try:
        health = requests.get(f"{BACKEND_URL}/health", timeout=5).json()
        st.success("Backend reachable")
        st.write(f"Groq configured: {'✅' if health['groq_configured'] else '❌'}")
        st.write(f"Gemini configured: {'✅' if health['gemini_configured'] else '❌'}")
    except requests.RequestException:
        st.error(f"Cannot reach backend at {BACKEND_URL}")

topic = st.text_input("Research topic", placeholder="e.g. Retrieval-Augmented Generation")
num_papers = st.slider("Number of papers", min_value=1, max_value=15, value=5)
run_button = st.button("Generate literature review", type="primary")

if run_button:
    if not topic.strip():
        st.warning("Please enter a topic.")
    else:
        output_area = st.empty()
        collected = ""
        try:
            with requests.post(
                f"{BACKEND_URL}/api/v1/literature-review",
                json={"topic": topic, "num_papers": num_papers},
                headers={"X-API-Key": BACKEND_API_KEY} if BACKEND_API_KEY else {},
                stream=True,
                timeout=120,
            ) as resp:
                for raw_line in resp.iter_lines(decode_unicode=True):
                    if not raw_line or not raw_line.startswith("data:"):
                        continue
                    payload = raw_line[len("data:"):].strip().replace("\\n", "\n")
                    collected += payload + "\n\n"
                    output_area.markdown(collected)
        except requests.RequestException as exc:
            st.error(f"Request failed: {exc}")
