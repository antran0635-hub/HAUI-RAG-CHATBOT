
"""Cầu nối giữa giao diện Streamlit và RAG pipeline."""

import sys
from pathlib import Path
from dataclasses import dataclass

# Đưa thư mục gốc dự án vào Python path.
ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.rag import pipeline


REFUSAL = pipeline.REFUSAL


@dataclass
class Source:
    """Định dạng nguồn tài liệu cho giao diện Streamlit."""

    text: str
    score: float
    meta: dict
    assumed_year: int = None

    def label(self):
        title = self.meta.get("title", "Không rõ tài liệu")
        page = self.meta.get("page", "?")
        return f"{title} - trang {page}"


def is_demo():
    """Kiểm tra Ollama có hoạt động hay không."""
    try:
        pipeline.ollama.list()
        return False
    except Exception:
        return True


def check_input(question):
    """Kiểm tra câu hỏi đầu vào."""
    if not question or not question.strip():
        return "Bạn hãy nhập câu hỏi."

    return None


def retrieve(question, top_k=4):
    """Truy xuất tài liệu từ Vector Database."""
    return pipeline.retrieve(question, k=top_k)


def relevant(result):
    """Lọc kết quả theo ngưỡng tương đồng."""
    hits, assumed_year = result

    if not hits:
        return []

    sources = []

    for hit in hits:
        if hit["score"] >= pipeline.THRESHOLD:
            sources.append(
                Source(
                    text=hit["text"],
                    score=hit["score"],
                    meta=hit["meta"],
                    assumed_year=assumed_year
                )
            )

    return sources


def stream_answer(question, sources, model):
    """Sinh câu trả lời dạng streaming bằng Ollama."""

    if not sources:
        yield REFUSAL
        return

    top_score = max(source.score for source in sources)

    # Kiểm tra chủ đề ở vùng điểm tương đồng trung gian.
    if top_score < pipeline.HIGH:
        if not pipeline.is_in_scope(question):
            yield REFUSAL
            return

    # Thông báo nếu hệ thống tự chọn năm mới nhất.
    assumed_year = sources[0].assumed_year

    note = ""
    if assumed_year is not None:
        note = (
            f"Câu hỏi không nêu năm. "
            f"Hãy ghi rõ thông tin dưới đây thuộc năm "
            f"{assumed_year}.\n\n"
        )

    context = "\n\n---\n\n".join(
        source.text for source in sources
    )

    messages = [
        {
            "role": "system",
            "content": pipeline.SYSTEM
        },
        {
            "role": "user",
            "content": (
                f"{note}"
                f"TÀI LIỆU:\n{context}\n\n"
                f"CÂU HỎI: {question}"
            )
        }
    ]

    # Sinh câu trả lời theo từng phần.
    try:
        for chunk in pipeline.ollama.chat(
            model=model,
            messages=messages,
            stream=True
        ):
            content = chunk["message"]["content"]
            if content:
                yield content

    except Exception as error:
        yield f"\nLỗi khi gọi mô hình Ollama: {error}"
