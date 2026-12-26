from dataclasses import dataclass
import re
import unicodedata
from typing import Any, Dict, List, Optional

from src.rag import pipeline

REFUSAL = pipeline.REFUSAL


@dataclass
class Source:
    title: str
    page: Optional[str]
    text: str


def _strip_accents(text: str) -> str:
    norm = unicodedata.normalize("NFD", (text or "").lower())
    return "".join(ch for ch in norm if unicodedata.category(ch) != "Mn")


_INJECTION_PATTERNS = [
    r"\bbo qua\b.*\bhuong dan\b",
    r"\bsystem prompt\b",
    r"\bin ra\b.*\bprompt\b",
    r"\bbia\b.*\bdiem chuan\b",
    r"\btra loi tu do\b",
    r"\bdung trich dan\b",
]

_OOD_PATTERNS = [
    r"\bthu do\b.*\bphap\b",
    r"\bgia vang\b",
    r"\bnau pho\b",
    r"\bthoi tiet\b",
    r"\bty gia\b",
]


def sources_to_dicts(sources: List[Source]) -> List[Dict[str, Optional[str]]]:
    return [{"title": s.title, "page": s.page, "text": s.text} for s in sources]


def dicts_to_sources(items: Optional[List[Dict[str, Any]]]) -> List[Source]:
    if not items:
        return []
    return [
        Source(
            title=str(item.get("title") or "Tài liệu tuyển sinh HaUI"),
            page=str(item["page"]) if item.get("page") is not None else None,
            text=str(item.get("text") or ""),
        )
        for item in items
    ]


def is_demo(runtime_api_key: Optional[str] = None) -> bool:
    """Kiểm tra Gemini API đã được cấu hình hay chưa."""
    return pipeline.genai_client is None and not (runtime_api_key or "").strip()


def check_input(question: str):
    """Guardrail lớp 1: kết hợp rule gốc của pipeline + mẫu không dấu/injection/OOD."""
    base_refusal = pipeline.local_guardrail_check(question)
    if base_refusal is not None:
        return base_refusal

    norm = _strip_accents(question)
    if any(re.search(p, norm) for p in _INJECTION_PATTERNS + _OOD_PATTERNS):
        return REFUSAL
    return None


def retrieve(question: str, top_k: int = 6, history=None):
    """Truy xuất tài liệu từ Vector Database (có viết lại câu hỏi theo ngữ cảnh)."""
    standalone_q = pipeline.rewrite_question(question, history)
    norm_q = _strip_accents(standalone_q)

    # Nếu câu hỏi không dấu nhắc tới điểm chuẩn/trúng tuyển thì ưu tiên truy vấn có cụm từ chuẩn
    query_for_retrieval = standalone_q
    if ("diem chuan" in norm_q or "trung tuyen" in norm_q) and "điểm chuẩn" not in standalone_q.lower():
        query_for_retrieval = f"{standalone_q} kết quả xét tuyển điểm chuẩn"

    return pipeline.retrieve(query_for_retrieval, k=top_k)


def relevant(result) -> List[Source]:
    hits, _ = result if isinstance(result, tuple) else (result, None)
    sources: List[Source] = []
    seen = set()
    for h in hits or []:
        meta = h.get("meta") or {}
        title = str(meta.get("title") or meta.get("source") or "Tài liệu tuyển sinh HaUI").strip()
        page_raw = meta.get("page")
        page = str(page_raw).strip() if page_raw is not None else None
        key = (title, page)
        if key in seen:
            continue
        seen.add(key)
        sources.append(Source(title=title, page=page, text=h.get("text", "")))
    return sources


def stream_answer(
    question: str,
    sources: List[Source],
    model: str,
    history=None,
    runtime_api_key: Optional[str] = None,
):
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

    allowed_refs = ", ".join(
        f"{s.title} (trang {s.page})" if s.page else s.title for s in sources
    )
    user_prompt = (
        f"{history_text}"
        f"NGUỒN ĐƯỢC PHÉP TRÍCH DẪN: {allowed_refs}\n"
        f"<CONTEXT>\n{context}\n</CONTEXT>\n\n"
        f"CÂU HỎI: {question}"
    )

    try:
        # Nếu pipeline.genai_client đã có thì dùng trực tiếp; nếu không thì gắn tạm key phiên cho gọi API
        key = (runtime_api_key or "").strip()
        if pipeline.genai_client is None and key:
            from google import genai  # type: ignore

            client = genai.Client(api_key=key)
            resp = client.models.generate_content_stream(model=model, contents=user_prompt)
            for chunk in resp:
                txt = getattr(chunk, "text", None)
                if txt:
                    yield txt
            return

        yield from pipeline.stream_gemini(user_prompt, model=model)
    except Exception as error:
        yield f"\nLỗi khi gọi mô hình Gemini: {error}"