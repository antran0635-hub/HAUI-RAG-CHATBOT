import os
import streamlit as st

from src.auth.db import init_db
from src.auth.service import (
    append_message,
    authenticate_user,
    create_conversation,
    delete_conversation,
    get_messages,
    list_conversations,
    register_user,
)
from src.ui import rag_backend as rag

st.set_page_config(page_title="Trợ lý tư vấn tuyển sinh HaUI", page_icon="🎓", layout="wide")
init_db()

st.session_state.setdefault("user", None)
st.session_state.setdefault("guest_mode", False)
st.session_state.setdefault("conv_id", None)
st.session_state.setdefault("guest_messages", [])
st.session_state.setdefault("pending", None)
st.session_state.setdefault("runtime_api_key", "")

DEFAULT_MODELS = [
    os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
]
MODEL_OPTIONS = list(dict.fromkeys(DEFAULT_MODELS))


def render_auth_screen() -> None:
    st.title("Trợ lý tư vấn tuyển sinh HaUI")
    st.caption("Đăng nhập để lưu lịch sử hội thoại, hoặc dùng chế độ khách để chấm nhanh.")
    tab_login, tab_reg = st.tabs(["Đăng nhập", "Đăng ký"])

    with tab_login:
        with st.form("login_form"):
            username = st.text_input("Tên đăng nhập")
            password = st.text_input("Mật khẩu", type="password")
            if st.form_submit_button("Đăng nhập", use_container_width=True):
                user = authenticate_user(username, password)
                if user:
                    st.session_state.user = user
                    st.session_state.guest_mode = False
                    convs = list_conversations(user["id"])
                    st.session_state.conv_id = (
                        convs[0]["id"] if convs else create_conversation(user["id"])
                    )
                    st.rerun()
                else:
                    st.error("Sai tên đăng nhập hoặc mật khẩu.")

    with tab_reg:
        with st.form("register_form"):
            new_user = st.text_input("Tên đăng nhập mới")
            new_pass = st.text_input("Mật khẩu mới", type="password")
            if st.form_submit_button("Tạo tài khoản", use_container_width=True):
                ok, msg = register_user(new_user, new_pass)
                (st.success if ok else st.error)(msg)

    st.divider()
    if st.button("Tiếp tục với tư cách khách (không lưu DB)", use_container_width=True):
        st.session_state.guest_mode = True
        st.rerun()


if not st.session_state.user and not st.session_state.guest_mode:
    render_auth_screen()
    st.stop()

user = st.session_state.user

with st.sidebar:
    if user:
        st.write(f"Tài khoản: **{user['username']}**")
        if st.button("Cuộc trò chuyện mới", use_container_width=True):
            st.session_state.conv_id = create_conversation(user["id"])
            st.rerun()

        convs = list_conversations(user["id"])
        if not convs:
            st.session_state.conv_id = create_conversation(user["id"])
            convs = list_conversations(user["id"])

        for c in convs:
            col_title, col_del = st.columns([5, 1])
            label = f"▶ {c['title']}" if c["id"] == st.session_state.conv_id else c["title"]
            if col_title.button(label, key=f"conv_{c['id']}", use_container_width=True):
                st.session_state.conv_id = c["id"]
                st.rerun()
            if col_del.button("✕", key=f"del_{c['id']}"):
                delete_conversation(user["id"], c["id"])
                if st.session_state.conv_id == c["id"]:
                    rem = list_conversations(user["id"])
                    st.session_state.conv_id = (
                        rem[0]["id"] if rem else create_conversation(user["id"])
                    )
                st.rerun()

        if st.button("Đăng xuất", use_container_width=True):
            st.session_state.user = None
            st.session_state.conv_id = None
            st.rerun()
    else:
        st.info("Chế độ khách (không lưu lịch sử)")
        if st.button("Xóa hội thoại tạm", use_container_width=True):
            st.session_state.guest_messages = []
            st.rerun()
        if st.button("Về màn hình đăng nhập", use_container_width=True):
            st.session_state.guest_mode = False
            st.rerun()

    st.divider()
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

    st.subheader("API Key (tùy chọn)")
    key_input = st.text_input(
        "Gemini API Key tạm cho phiên",
        type="password",
        value=st.session_state.runtime_api_key,
        help="Chỉ giữ trong phiên hiện tại, không lưu vào SQLite hay GitHub.",
    )
    st.session_state.runtime_api_key = key_input.strip()

    st.divider()
    st.caption("Hybrid RAG (BGE-M3 + ChromaDB local · Gemini API) · Dữ liệu: tuyensinh.haui.edu.vn")

runtime_api_key = st.session_state.runtime_api_key

col1, col2 = st.columns([4, 1])
col1.header("Trợ lý tư vấn tuyển sinh HaUI")
if rag.is_demo(runtime_api_key):
    col2.warning("Chưa sẵn sàng", icon="⚠️")
else:
    col2.success("Sẵn sàng", icon="✅")


def render_sources(sources):
    source_objs = rag.dicts_to_sources(sources) if (sources and isinstance(sources[0], dict)) else sources
    if not source_objs:
        return
    seen = set()
    items = []
    for src in source_objs:
        key = (src.title, src.page)
        if key in seen:
            continue
        seen.add(key)
        label = f"{src.title} — trang {src.page}" if src.page else src.title
        items.append(label)
    with st.expander("Nguồn tham khảo", expanded=False):
        for item in items:
            st.markdown(f"- {item}")


if user:
    if st.session_state.conv_id is None:
        st.session_state.conv_id = create_conversation(user["id"])
    messages = get_messages(st.session_state.conv_id)
else:
    messages = st.session_state.guest_messages

for msg in messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg["role"] == "assistant" and show_sources and msg.get("sources"):
            render_sources(msg["sources"])

prompt_input = st.chat_input("Nhập câu hỏi về tuyển sinh HaUI...")
question = st.session_state.pending or prompt_input
st.session_state.pending = None

if question:
    is_first_turn = len(messages) == 0
    if user:
        append_message(
            st.session_state.conv_id,
            "user",
            question,
            auto_title_if_first=is_first_turn,
        )
    else:
        st.session_state.guest_messages.append({"role": "user", "content": question, "sources": []})

    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        history = messages
        source_objs = []
        refusal = rag.check_input(question)

        if refusal is None:
            with st.spinner("Đang tìm trong tài liệu tuyển sinh..."):
                source_objs = rag.relevant(rag.retrieve(question, top_k=top_k, history=history))
            if not source_objs:
                refusal = rag.REFUSAL

        if refusal is not None:
            answer_text = refusal
            st.markdown(answer_text)
        else:
            answer_text = st.write_stream(
                rag.stream_answer(
                    question,
                    source_objs,
                    model,
                    history=history,
                    runtime_api_key=runtime_api_key,
                )
            )
            if show_sources:
                render_sources(source_objs)

    source_dicts = rag.sources_to_dicts(source_objs)
    if user:
        append_message(
            st.session_state.conv_id,
            "assistant",
            answer_text,
            sources=source_dicts,
        )
        st.rerun()
    else:
        st.session_state.guest_messages.append(
            {"role": "assistant", "content": answer_text, "sources": source_dicts}
        )