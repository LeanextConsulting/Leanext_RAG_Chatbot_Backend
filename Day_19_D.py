"""
Main Application Module: Streamlit UI entry point with Feedback, Regeneration, and Multilingual Support.
- Local testing version
- Uses pre-built Chroma DB (chroma_db_leanext/)
- Compatible with corrected Day_19_C.py (9-value returns)
- Skips analytics logging (local testing mode)
"""
import streamlit as st
import datetime
import logging
import json 
import time

# --- 1. UI Setup (MUST be the first Streamlit command) ---
st.set_page_config(page_title="LEANEXT Conversational AI", layout="wide")
st.markdown("""<style>
.stChatMessage:nth-child(even) { background-color: #e6f2ff; }
.stChatMessage:nth-child(odd) { background-color: #f0f0f0; color: #333333; }
</style>""", unsafe_allow_html=True)


# Corrected imports matching actual backend
from app.Day_19_B import get_kb_collection
from app.Day_19_C import answer_query_with_cache_first, regenerate_answer
from app.Day_19_F import get_similar_faqs, load_faq_suggestions
from app.Day_19_A import (
    BASE_URL, SUGGESTED_FAQS, UNCLEAR_QUERY_RESPONSE, FAQ_SEED_QUESTIONS, 
    FINAL_FALLBACK_MESSAGE, DEFAULT_LANGUAGE, SUPPORTED_LANGUAGES
)
from app.Day_19_E import get_index_stats, list_indexed_documents
from app.language_middleware import LanguageTranslator

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# --- 2. Initialization and Translator Setup ---
try:
    translator = LanguageTranslator()
    TRANSLATOR_READY = True
except Exception as e:
    logging.error(f"Multilingual feature initialization failed: {e}. Running in English-only mode.")
    st.warning(f"Translation API Failed. Only **English** is supported. (Error: {e})", icon="⚠️")
    TRANSLATOR_READY = False
    translator = None


def init_session_state():
    if "messages" not in st.session_state: st.session_state.messages = []
    if 'user_input' not in st.session_state: st.session_state.user_input = ""
    if 'faq_submitted_query' not in st.session_state: st.session_state.faq_submitted_query = None
    if 'greeted' not in st.session_state: st.session_state.greeted = False 
    if 'debug_mode' not in st.session_state: st.session_state.debug_mode = False 
    if 'regenerate_index' not in st.session_state: st.session_state.regenerate_index = -1 
    if 'feedback' not in st.session_state: st.session_state.feedback = {} 
    if 'show_starter_faqs' not in st.session_state: st.session_state.show_starter_faqs = True

def get_greeting():
    hour = datetime.datetime.now().hour
    return "🌞 Good morning!" if hour < 12 else "☀️ Good afternoon!" if hour < 18 else "🌙 Good evening!"


def clear_chat():
    st.session_state.messages = []
    st.session_state.user_input = ""
    st.session_state.faq_submitted_query = None
    st.session_state.greeted = False 
    st.session_state.show_starter_faqs = True 
    st.rerun()


def set_input_text(text):
    """Sets the processing flag for FAQ/Suggestion buttons."""
    st.session_state.faq_submitted_query = text
    st.session_state.user_input = "" 
    st.session_state.show_starter_faqs = False 


def get_history_queries(num_turns=3):
    """Extracts recent user queries for contextual search."""
    history_queries = []
    for message in st.session_state.messages[:-1]: 
        if message['role'] == 'user':
            translated_text = message.get('translated_query') or message['content']
            history_queries.append(translated_text)
    return " | ".join(history_queries[-num_turns:])


# --- Feedback Handlers ---
def handle_feedback(message_index, feedback_type):
    """Handles user feedback: logs locally, no API calls."""
    st.session_state.feedback[message_index] = feedback_type
    
    assistant_message = st.session_state.messages[message_index]
    user_message = st.session_state.messages[message_index - 1]
    
    # Local logging only (no API calls in local testing mode)
    logging.info(f"Feedback: {feedback_type} | Query: {user_message['content'][:50]}... | Answer: {assistant_message['content'][:50]}...")

    if feedback_type == 'dislike':
        st.session_state.regenerate_index = message_index
        st.toast("Feedback recorded. Regenerating answer now... 🔄")
        
    elif feedback_type == 'like':
        st.toast("Thank you for the positive feedback! 👍")

    st.rerun() 


# --- Main App Execution ---
init_session_state()

# Load the main KB and FAQ index (use pre-built Chroma DB)
try:
    chroma_collection = get_kb_collection()
    st.success("✅ Knowledge Base loaded successfully!")
except Exception as e:
    st.error(f"❌ Failed to load Knowledge Base: {e}")
    chroma_collection = None

try:
    faq_list = load_faq_suggestions()
    st.success(f"✅ FAQ Index loaded ({len(faq_list)} questions)")
except Exception as e:
    st.warning(f"⚠️ FAQ Index loading failed: {e}")
    faq_list = []


# --- Sidebar Setup ---
with st.sidebar:
    st.title("💡 LeanBot")
    st.caption("Advanced RAG & Multilingual AI (Local Testing)")
    st.button("🧹 Clear Chat History", on_click=clear_chat, use_container_width=True)
    
    st.markdown("---")
    st.subheader("Debug & Crawler")
    st.session_state.debug_mode = st.toggle("Show Crawler URLs Debug", value=st.session_state.debug_mode)
    if st.session_state.debug_mode:
        if chroma_collection:
            with st.expander("Indexed URLs"):
                try:
                    docs = list_indexed_documents(limit=50)
                    urls = list(set([d["metadata"].get("url") or d["metadata"].get("canonical") for d in docs if d.get("metadata")]))
                    st.write(f"Total Unique URLs: {len(urls)}")
                    for i, url in enumerate(urls[:10]):
                        st.caption(f"{i+1}. {url}")
                except Exception as e:
                    st.error(f"Debug error: {e}")
        else:
            st.caption("KB not loaded.")
            
        with st.expander("FAQ Index Status"):
            st.write(f"Indexed Questions: {len(faq_list)}")


st.title("🗣️ LEANEXT Conversational AI")
st.caption("Local Testing Mode - Sitemap-driven RAG with multilingual support")


if chroma_collection is None:
    st.error("Cannot run the chatbot. Knowledge Base failed to load.")
    st.stop()


# --- Display Chat History (With Feedback Buttons) ---
if not st.session_state.greeted:
    greeting = get_greeting()
    initial_message = f"{greeting} I'm LeanBot, your AI assistant from Leanext Consulting. How can I help you today?"
    with st.chat_message("assistant"):
        st.markdown(initial_message)
    st.session_state.greeted = True

for i, message in enumerate(st.session_state.messages):
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        
        if message["role"] == "assistant":
            source_info = message.get("source_tag")
            language_info = f" | Lang: {message.get('language', DEFAULT_LANGUAGE).upper()}"
            distance_info = f" | Dist: {message.get('distance', 0.0):.4f}" if message.get('distance') else ""
            
            st.caption(f"Source: {source_info}{language_info}{distance_info}")
            
            # Feedback buttons
            if not source_info.startswith("Small Talk") and i > 0:
                st.markdown("---", unsafe_allow_html=False)
                col_up, col_down, _ = st.columns([0.05, 0.05, 0.9])
                
                current_feedback = st.session_state.feedback.get(i)
                
                up_key = f"up_{i}"
                if col_up.button("👍", key=up_key, disabled=(current_feedback == 'like')):
                    handle_feedback(i, 'like')
                
                down_key = f"down_{i}"
                if col_down.button("👎", key=down_key, disabled=(current_feedback == 'dislike')):
                    handle_feedback(i, 'dislike')
        
        st.caption(message["timestamp"])


# Suggested Starter Questions 
if st.session_state.show_starter_faqs: 
    st.markdown("### 💬 Popular Questions")
    cols = st.columns(3)
    for i, faq in enumerate(SUGGESTED_FAQS[:6]):
        col = cols[i % 3]
        col.button(faq, on_click=set_input_text, args=[faq], key=f"faq_starter_{i}", type="secondary", use_container_width=True)
    
    st.markdown("---")
    
    if FAQ_SEED_QUESTIONS:
         with st.expander(f"📚 Explore Our Full FAQ Library ({len(FAQ_SEED_QUESTIONS)} Questions)"):
            faq_cols = st.columns(3)
            for i, question in enumerate(FAQ_SEED_QUESTIONS):
                col = faq_cols[i % 3]
                col.button(question, on_click=set_input_text, args=[question], key=f"full_faq_{i}", type="secondary", use_container_width=True)
            
    st.markdown("---")


# --- Input Logic ---
prompt = None 
with st.form("chat_form", clear_on_submit=True):
    current_input_value = st.text_input("Ask about services or just say 'hello' (supports English, Hindi, Marathi, Kannada, Bengali)...", key='user_input', label_visibility="collapsed")
    
    submitted = st.form_submit_button("Send ⬆️", type="primary")

    if submitted and current_input_value.strip():
        prompt = current_input_value.strip()
        st.session_state.show_starter_faqs = False 

prompt_to_process = prompt 
if st.session_state.faq_submitted_query is not None:
    prompt_to_process = st.session_state.faq_submitted_query
    st.session_state.faq_submitted_query = None


# --- RAG Pipeline Execution (Initial Query) ---
if prompt_to_process:
    original_query = prompt_to_process
    detected_lang = DEFAULT_LANGUAGE
    translated_query = original_query
    
    # Translate to English (Streamlit layer handles translation)
    if TRANSLATOR_READY:
        try:
            translated_query, detected_lang = translator.to_english(original_query)
        except Exception as e:
            logging.error(f"Translation (to English) failed: {e}")
            detected_lang = DEFAULT_LANGUAGE
            translated_query = original_query
    
    # Store user message
    st.session_state.messages.append({
        "role": "user", "content": original_query, 
        "timestamp": datetime.datetime.now().strftime("%I:%M %p"),
        "translated_query": translated_query,
        "detected_lang": detected_lang
    })
    st.rerun() 

# Process the most recent user message
if st.session_state.messages and st.session_state.messages[-1]["role"] == "user" and st.session_state.regenerate_index == -1:
    
    user_message = st.session_state.messages[-1]
    original_query = user_message["content"]
    query_for_rag = user_message["translated_query"]
    detected_lang = user_message.get("detected_lang", DEFAULT_LANGUAGE) 

    with st.chat_message("assistant"):

        response_container = st.empty()
        response_container.markdown(f"Assistant is thinking in **{detected_lang.upper()}**... ✍️")

        # Get RAG History
        history = get_history_queries(num_turns=3)

        # RAG call - CORRECTED: Unpack all 9 values
        try:
            response_en, source, distance, top_k_metadata_list, related_page, is_unclear, cache_tuple, backend_lang_code, lead_score = answer_query_with_cache_first(
                query_for_rag, chroma_collection, history_queries=history
            )
        except Exception as e:
            logging.error(f"RAG call failed: {e}")
            response_en = FINAL_FALLBACK_MESSAGE
            source = "Error"
            distance = None
            top_k_metadata_list = []
            related_page = None
            is_unclear = True
            cache_tuple = None
            backend_lang_code = DEFAULT_LANGUAGE
            lead_score = 0.0
        
        bot_timestamp = datetime.datetime.now().strftime("%I:%M %p")
        
        final_output = FINAL_FALLBACK_MESSAGE
        final_output_en = FINAL_FALLBACK_MESSAGE

        # Response Assembly
        if is_unclear:
            final_output_en = UNCLEAR_QUERY_RESPONSE
            final_output = translator.from_english(final_output_en, detected_lang) if TRANSLATOR_READY else final_output_en
            response_container.warning(f"⚠️ **{final_output}**")
            
        else:
            final_output_en = response_en
            
            # Translate Answer back to detected language
            if detected_lang != DEFAULT_LANGUAGE and TRANSLATOR_READY:
                try:
                    final_output = translator.from_english(final_output_en, detected_lang)
                except Exception as e:
                    logging.error(f"Translation (from English to {detected_lang}) failed: {e}")
                    final_output = final_output_en
            else:
                final_output = final_output_en
            
            # Append related page link (extract from backend response)
            if related_page and related_page.get('title') and related_page.get('url'):
                title = related_page['title']
                url = related_page['url']
                final_output += f"\n\n---\n\n🔗 **Related Page:** [{title}]({url})"
            
            response_container.markdown(final_output)
        
        # Local logging only (no API calls)
        logging.info(f"Query: {original_query} | Source: {source} | Distance: {distance} | Lead Score: {lead_score}")
        
        # FAQ Suggestions
        top_3_faq_qs = []
        if faq_list:
            try:
                similar_faqs = get_similar_faqs(query_for_rag, top_k=3)
                top_3_faq_qs = [faq.get('question') for faq in similar_faqs if faq.get('question')]
            except Exception as e:
                logging.error(f"FAQ suggestions failed: {e}")
        
        if top_3_faq_qs: 
            with st.expander("💡 Top 3 Related FAQs (Click to Ask)"):
                for i, q in enumerate(top_3_faq_qs): 
                    st.button(q, on_click=set_input_text, args=[q], key=f"related_faq_sug_{i}", use_container_width=True)

        # Append message
        st.session_state.messages.append({
            "role": "assistant", "content": final_output, 
            "timestamp": bot_timestamp,
            "source_tag": source, "distance": distance or 0.0, 
            "top_k_metadata": top_k_metadata_list,
            "language": detected_lang,
            "lead_score": lead_score
        })
        
        # Debug View
        if st.session_state.debug_mode and top_k_metadata_list:
             with st.expander("🔎 RAG Debug (Top K Metadata)"):
                 for i, meta in enumerate(top_k_metadata_list):
                     try:
                         headings_list = json.loads(meta.get('headings', '[]'))
                     except:
                         headings_list = ["Error parsing headings"]
                         
                     st.json({
                         "Rank": i + 1, "Distance": distance,
                         "Canonical URL": meta.get('canonical'), "Title": meta.get('title'),
                         "Path": meta.get('path'), "Headings": headings_list
                     })


# --- Regeneration Execution ---
if st.session_state.regenerate_index != -1:
    
    idx = st.session_state.regenerate_index
    user_message = st.session_state.messages[idx - 1]
    original_user_query = user_message["content"] 
    query_for_rag = user_message["translated_query"] 
    detected_lang = st.session_state.messages[idx]["language"]
    
    st.session_state.regenerate_index = -1 
    
    with st.chat_message("assistant"):
        st.info("🔄 **Regenerating Answer...** Bypassing cache for a fresh response.")
        
        # Force RAG generation - CORRECTED: Unpack all 9 values
        try:
            new_response_en, new_source, new_distance, new_metadata, new_related_page, _, new_cache_tuple, new_lang_code, new_lead_score = regenerate_answer(
                query_for_rag, chroma_collection, history_queries=get_history_queries(num_turns=3)
            )
        except Exception as e:
            logging.error(f"Regeneration failed: {e}")
            new_response_en = FINAL_FALLBACK_MESSAGE
            new_source = "Error"
            new_distance = None
            new_metadata = []
            new_related_page = None
            new_cache_tuple = None
            new_lang_code = DEFAULT_LANGUAGE
            new_lead_score = 0.0
        
        # Translate new answer back
        if detected_lang != DEFAULT_LANGUAGE and TRANSLATOR_READY:
            try:
                new_response = translator.from_english(new_response_en, detected_lang)
            except Exception as e:
                logging.error(f"Regen translation failed: {e}")
                new_response = new_response_en
        else:
            new_response = new_response_en
        
        # Append related page
        if new_related_page and new_related_page.get('title') and new_related_page.get('url'):
            title = new_related_page['title']
            url = new_related_page['url']
            new_response += f"\n\n---\n\n🔗 **Related Page:** [{title}]({url})"
            
        # Overwrite the disliked message
        st.session_state.messages[idx] = {
            "role": "assistant", "content": new_response, 
            "timestamp": datetime.datetime.now().strftime("%I:%M %p"),
            "source_tag": new_source, "distance": new_distance or 0.0, 
            "top_k_metadata": new_metadata,
            "language": detected_lang,
            "lead_score": new_lead_score
        }
    
    st.rerun()