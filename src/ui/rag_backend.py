from dataclasses import dataclass
from typing import List, Optional

from src.rag import pipeline

REFUSAL = pipeline.REFUSAL


@dataclass
class Source:
    title: str
    page: Optional[str]
    text: str


def is_demo() -> bool:
    """Kiểm tra Gemini API đã được cấu hình hay chưa."""
    return pipeline.genai_client is None


def check_input(question: str):
    """Guardrail lớp 1 ở local trước khi gọi truy xuất / LLM."""
    return pipeline.local_guardrail_check(question)


def retrieve(question: str, top_k: int = 6, history=None):
    """Truy xuất tài liệu từ Vector Database (có viết lại câu hỏi theo ngữ cảnh)."""
    standalone_q = pipeline.rewrite_question(question, history)
    return pipeline.retrieve(standalone_q, k=top_k)


def relevant(result) -> List[Source]:
    hits, _ = result if isinstance(result, tuple) else (result, None)
    sources: List[Source] = []
    for h in hits or []:
        meta = h.get("meta") or {}
        title = meta.get("title") or meta.get("source") or "Tài liệu tuyển sinh HaUI"
        page = meta.get("page")
        sources.append(
            Source(
                title=str(title),
                page=str(page) if page is not None else None,
                text=h.get("text", ""),
            )
        )
    return sources


def stream_answer(question: str, sources: List[Source], model: str, history=None):
    """Sinh câu trả lời dạng streaming bằng Google Gemini API."""
    if not sources:
        yield REFUSAL
        return

    context = "\n\n---\n\n".join(src.text for src in sources if src.text)
    history_text = ""
    if history:
        recent = [
            f"{'Người dùng' if m.get('role') == 'user' else 'Trợ lý'}: {m.get('content')}"
            for m in history[-4:]
            if m.get("content")
        ]
        if recent:
            history_text = "LỊCH SỬ HỘI THOẠI GẦN ĐÂY:\n" + "\n".join(recent) + "\n\n"

    user_prompt = (
        f"{history_text}"
        f"<CONTEXT>\n{context}\n</CONTEXT>\n\n"
        f"CÂU HỎI: {question}"
    )

    try:
        yield from pipeline.stream_gemini(user_prompt, model=model)
    except Exception as error:
        yield f"\nLỗi khi gọi mô hình Gemini: {error}"