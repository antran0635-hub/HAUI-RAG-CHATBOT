import os
import streamlit as st

from src.ui import rag_backend as rag

st.set_page_config(page_title="Trợ lý tư vấn tuyển sinh HaUI", page_icon="🎓", layout="wide")

if "messages" not in st.session_state:
    st.session_state.messages = []
if "pending" not in st.session_state:
    st.session_state.pending = None

DEFAULT_MODELS = [
    os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
]
MODEL_OPTIONS = list(dict.fromkeys(DEFAULT_MODELS))

with st.sidebar:
    st.subheader("Câu hỏi gợi ý")
    samples = [
        "Điểm chuẩn ngành Công nghệ thông tin năm 2025 là bao nhiêu?",
        "Liệt kê các ngành thuộc khối Điện tử / Cơ điện tử",
        "Trường có ký túc xá và học phí ra sao?",
    ]
    for s in samples:
        if st.button(s, use_container_width=True):
            st.session_state.pending = s

    st.subheader("Cài đặt")
    model = st.selectbox("Mô hình LLM", MODEL_OPTIONS, index=0)
    top_k = st.slider("Top-k đoạn truy xuất", 1, 10, 6)
    show_sources = st.checkbox("Hiển thị nguồn trích dẫn", value=True)

    st.divider()
    st.caption("Hybrid RAG (BGE-M3 + ChromaDB local · Gemini API) · Dữ liệu: tuyensinh.haui.edu.vn")

col1, col2 = st.columns([4, 1])
col1.header("Trợ lý tư vấn tuyển sinh HaUI")
if rag.is_demo():
    col2.warning("Chưa sẵn sàng", icon="⚠️")
else:
    col2.success("Sẵn sàng", icon="✅")


def render_sources(sources):
    if not sources:
        return
    seen = set()
    items = []
    for src in sources:
        key = (src.title, src.page)
        if key in seen:
            continue
        seen.add(key)
        label = f"{src.title} — trang {src.page}" if src.page else src.title
        items.append(label)
    with st.expander("Nguồn tham khảo", expanded=False):
        for item in items:
            st.markdown(f"- {item}")


for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg["role"] == "assistant" and show_sources and msg.get("sources"):
            render_sources(msg["sources"])

prompt_input = st.chat_input("Nhập câu hỏi về tuyển sinh HaUI...")
question = st.session_state.pending or prompt_input
st.session_state.pending = None

if question:
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        history = st.session_state.messages[:-1]
        sources = []
        refusal = rag.check_input(question)

        if refusal is None:
            with st.spinner("Đang tìm trong tài liệu tuyển sinh..."):
                sources = rag.relevant(rag.retrieve(question, top_k=top_k, history=history))
            if not sources:
                refusal = rag.REFUSAL

        if refusal is not None:
            answer_text = refusal
            st.markdown(answer_text)
        else:
            answer_text = st.write_stream(
                rag.stream_answer(question, sources, model, history=history)
            )
            if show_sources:
                render_sources(sources)

    st.session_state.messages.append(
        {"role": "assistant", "content": answer_text, "sources": sources}
    )