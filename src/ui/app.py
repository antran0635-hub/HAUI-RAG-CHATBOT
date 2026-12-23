"""Giao diện Streamlit - Chatbot tư vấn tuyển sinh HaUI (Local RAG).

Chạy:  streamlit run app.py
"""
import streamlit as st

import rag_backend as rag

st.set_page_config(page_title="Chatbot Tuyển sinh HaUI", page_icon="🎓", layout="wide")

QUICK_PROMPTS = [
    "Điểm chuẩn ngành Công nghệ thông tin năm 2025?",
    "Các phương thức xét tuyển năm 2026?",
    "Học phí và học bổng của HaUI?",
    "Ký túc xá và thủ tục nhập học?",
]
WELCOME = ("Xin chào! Mình là trợ lý tuyển sinh HaUI. Bạn muốn hỏi về ngành, điểm chuẩn "
           "hay phương thức xét tuyển?")

# ------------------------------------------------------------------ state
if "messages" not in st.session_state:
    st.session_state.messages = [{"role": "assistant", "content": WELCOME, "sources": []}]
if "pending" not in st.session_state:
    st.session_state.pending = None


def reset_chat():
    st.session_state.messages = [{"role": "assistant", "content": WELCOME, "sources": []}]


# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.title("🎓 HaUI Chatbot")
    st.caption("Trợ lý tư vấn tuyển sinh")
    if st.button("➕ Cuộc trò chuyện mới", use_container_width=True):
        reset_chat()
        st.rerun()

    st.subheader("Câu hỏi gợi ý")
    for q in QUICK_PROMPTS:
        if st.button(q, use_container_width=True, key=f"qp_{q}"):
            st.session_state.pending = q

    st.subheader("Cài đặt")
    model = st.selectbox(
        "Mô hình LLM",
        ["gemini-3.1-flash-lite", "gemini-3.5-flash-lite", "gemini-3.8-flash"],
        index=0,
    )
    top_k = st.slider("Top-k đoạn truy xuất", 1, 10, 6)
    show_sources = st.checkbox("Hiển thị nguồn trích dẫn", value=True)

    st.divider()
    st.caption("Dữ liệu: tuyensinh.haui.edu.vn")

# ------------------------------------------------------------------ header
col1, col2 = st.columns([4, 1])
col1.header("Trợ lý tư vấn tuyển sinh HaUI")
if rag.is_demo():
    col2.warning("Chưa sẵn sàng", icon="⚠️")
else:
    col2.success("Sẵn sàng", icon="✅")


def render_sources(sources):
    if not sources:
        return
    with st.expander(f"📚 Nguồn trích dẫn ({len(sources)})"):
        for s in sources:
            st.markdown(f"**{s.label()}** · độ liên quan {s.score:.2f}")
            st.caption(s.text[:300] + ("..." if len(s.text) > 300 else ""))


# ------------------------------------------------------------------ history
for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])
        if show_sources and m["role"] == "assistant":
            render_sources(m.get("sources"))

# ------------------------------------------------------------------ input
typed = st.chat_input("Nhập câu hỏi về tuyển sinh HaUI...")
question = typed or st.session_state.pending
st.session_state.pending = None

if question:
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        history = st.session_state.messages[:-1]
        sources = []
        refusal = rag.check_input(question)  # guardrail lớp 1
        if refusal is None:
            with st.spinner("Đang tìm trong tài liệu tuyển sinh..."):
                sources = rag.relevant(rag.retrieve(question, top_k, history=history))  # lớp 2
        if refusal is None and not sources:
            refusal = rag.REFUSAL

        if refusal:
            answer = refusal
            st.markdown(answer)
        else:
            answer = st.write_stream(rag.stream_answer(question, sources, model, history=history))  # lớp 3: prompt
            if show_sources:
                render_sources(sources)

    st.session_state.messages.append({"role": "assistant", "content": answer, "sources": sources})
