import streamlit as st
import requests
import datetime

# =========================
# CONFIG
# =========================
API_BASE = "http://localhost:8000"   # Change if FastAPI runs on different host
CHAT_URL = f"{API_BASE}/chat"
REGEN_URL = f"{API_BASE}/regenerate"
FEEDBACK_URL = f"{API_BASE}/feedback"
DEMO_URL = f"{API_BASE}/schedule-demo"

# Static starter FAQs (same as Day_19_A)
SUGGESTED_FAQS = [
    "What services does Leanext offer?",
    "How can I apply for a career at Leanext?",
    "What is Leanext’s Lean Master training?",
    "Tell me about the software solutions.",
    "Where is Leanext Consulting located?",
    "What are the terms and conditions?"
]

# =========================
# STREAMLIT SETUP
# =========================
st.set_page_config(page_title="Leanext AI Chatbot", layout="wide")
st.title("🗣️ Leanext Conversational AI")

if "messages" not in st.session_state:
    st.session_state.messages = []

if "last_query" not in st.session_state:
    st.session_state.last_query = None

if "last_answer" not in st.session_state:
    st.session_state.last_answer = None

# =========================
# DISPLAY CHAT HISTORY
# =========================
for i, msg in enumerate(st.session_state.messages):
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

        # Feedback buttons only for assistant
        if msg["role"] == "assistant":
            col1, col2 = st.columns(2)

            if col1.button("👍", key=f"up_{i}"):
                if st.session_state.last_query and st.session_state.last_answer:
                    requests.post(FEEDBACK_URL, json={})

                    st.success("Saved to memory ✅")

            if col2.button("👎", key=f"down_{i}"):
                if st.session_state.last_query:
                    regen_resp = requests.post(REGEN_URL, json={
                        "query": st.session_state.last_query
                    })

                    if regen_resp.status_code == 200:
                        regen = regen_resp.json()
                        new_answer = regen.get("response", "Regeneration failed")
                    else:
                        new_answer = "Regeneration API failed."

                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": new_answer
                    })

                    st.session_state.last_answer = new_answer
                    st.rerun()

# =========================
# STARTER FAQ BUTTONS
# =========================
if not st.session_state.messages:
    st.markdown("### 💬 Popular Questions")
    cols = st.columns(3)
    for i, faq in enumerate(SUGGESTED_FAQS):
        if cols[i % 3].button(faq):
            st.session_state.last_query = faq
            st.session_state.messages.append({
                "role": "user",
                "content": faq
            })
            resp = requests.post(CHAT_URL, json={"query": faq}).json()
            answer = resp.get("response", "Error")
            st.session_state.last_answer = answer
            st.session_state.messages.append({
                "role": "assistant",
                "content": answer
            })
            st.rerun()

# =========================
# CHAT INPUT
# =========================
prompt = st.chat_input("Ask me anything about Leanext...")

if prompt:
    st.session_state.last_query = prompt

    st.session_state.messages.append({
        "role": "user",
        "content": prompt
    })

    with st.spinner("Thinking..."):
        try:
            chat_resp = requests.post(CHAT_URL, json={"query": prompt}, timeout=30)
            resp = chat_resp.json()
        except Exception:
            resp = {"response": "❌ Backend timeout. Please try again."}
        

    answer = resp.get("response", "Something went wrong.")
    detected_lang = resp.get("detected_lang", "en")
    related_page = resp.get("related_page")

    if related_page:
        answer += f"\n\n🔗 **Related Page:** [{related_page.get('title')}]({related_page.get('url')})"

    st.session_state.last_answer = answer

    st.session_state.messages.append({
        "role": "assistant",
        "content": answer
    })

    st.rerun()

# =========================
# DEMO SCHEDULER (OPTIONAL UI)
# =========================
with st.expander("📅 Schedule a Demo"):
    name = st.text_input("Your Name")
    email = st.text_input("Your Email")
    demo_type = st.selectbox("Demo Type", ["Lean Consulting", "Six Sigma", "ERP", "LMS"])

    if st.button("Submit Demo Request"):
        res = requests.post(DEMO_URL, json={
            "name": name,
            "email": email,
            "demo_type": demo_type
        }).json()

        if res.get("success"):
            st.success("✅ Demo request saved!")
        else:
            st.error("❌ Failed to save demo.")
