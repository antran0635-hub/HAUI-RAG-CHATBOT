
import re
import time

import chromadb
import ollama

DB_PATH = "vectordb"
COLLECTION = "tuyensinh"
EMBED_MODEL = "bge-m3"
LLM_MODEL = "qwen2.5:7b"

TOP_K = 5
THRESHOLD = 0.55
HIGH = 0.62
DEBUG = False

SYSTEM = """
Bạn là trợ lý tư vấn tuyển sinh Trường Đại học Công nghiệp Hà Nội.
Chỉ trả lời dựa trên phần TÀI LIỆU được cung cấp.
Giữ nguyên các con số và không tự suy đoán.

Nếu một ngành có nhiều chương trình hoặc phương thức xét tuyển,
hãy liệt kê đầy đủ khi câu hỏi yêu cầu.
Trả lời đúng số lượng được hỏi.
Chỉ nêu mã ngành, chỉ tiêu hoặc điểm khi người hỏi yêu cầu.
Không lặp lại cùng một ngành.
Nếu không chắc một con số thuộc cột nào, hãy bỏ con số đó.

Cuối câu trả lời ghi nguồn theo dạng:
(Nguồn: tên tài liệu, trang X)

Nếu tài liệu không có thông tin, hãy nói bạn chưa có thông tin này.
Không trả lời câu hỏi ngoài chủ đề tuyển sinh.
"""

REFUSAL = (
    "Xin lỗi, mình chỉ hỗ trợ câu hỏi về tuyển sinh của "
    "Trường Đại học Công nghiệp Hà Nội và chưa tìm thấy "
    "thông tin phù hợp trong tài liệu."
)

GATE_SYSTEM = """
Bạn là bộ lọc câu hỏi cho chatbot tuyển sinh HaUI.
Chỉ trả lời đúng một từ: CÓ hoặc KHÔNG.

CÓ: tuyển sinh, ngành học, điểm chuẩn, phương thức xét tuyển,
học phí, học bổng, ký túc xá, quy chế và thông tin về trường.

KHÔNG: kiến thức chung, địa lý, thời tiết, tin tức, toán,
lập trình và trò chuyện không liên quan.

Ví dụ:
Câu hỏi: cho mình biết vài ngành trường đang tuyển -> CÓ
Câu hỏi: trường có ký túc xá không -> CÓ
Câu hỏi: hà nội ở đâu -> KHÔNG
Câu hỏi: thủ đô của Pháp là gì -> KHÔNG
"""

MULTI_YEAR_WORDS = (
    "các năm", "qua các năm", "so sánh",
    "từng năm", "xu hướng", "mọi năm"
)

LIST_WORDS = (
    "liệt kê", "danh sách", "tất cả", "toàn bộ",
    "những ngành", "các ngành", "các phương thức",
    "các chương trình"
)

client = chromadb.PersistentClient(path=DB_PATH)
col = client.get_collection(COLLECTION)


def get_latest_year():
    metas = col.get(include=["metadatas"])["metadatas"]
    years = [
        int(m["year"])
        for m in metas
        if m and m.get("year")
    ]

    if not years:
        return None

    return max(years)


LATEST_YEAR = get_latest_year()


def detect_years(question):
    return sorted({
        int(y)
        for y in re.findall(r"\b20\d{2}\b", question)
    })


def pick_k(question):
    q = question.lower()
    return 10 if any(w in q for w in LIST_WORDS) else TOP_K


def build_where(question):
    """Lọc theo năm và loại tài liệu."""

    conds = []
    assumed = None
    years = detect_years(question)
    q = question.lower()

    if len(years) == 1:
        conds.append({"year": years[0]})
    elif len(years) > 1:
        conds.append({"year": {"$in": years}})
    elif not any(w in q for w in MULTI_YEAR_WORDS):
        if LATEST_YEAR is not None:
            conds.append({"year": LATEST_YEAR})
            assumed = LATEST_YEAR

    if "điểm chuẩn" in q or "điểm trúng tuyển" in q:
        conds.append({"doc_type": "ket_qua_xet_tuyen"})

    if not conds:
        return None, assumed

    where = conds[0] if len(conds) == 1 else {"$and": conds}
    return where, assumed


def retrieve(question, k=None):
    k = k or pick_k(question)

    embedding = ollama.embed(
        model=EMBED_MODEL,
        input=question
    )["embeddings"][0]

    where, assumed = build_where(question)

    result = col.query(
        query_embeddings=[embedding],
        n_results=min(k, col.count()),
        where=where
    )

    hits = [
        {
            "text": doc,
            "meta": meta,
            "score": 1 - distance
        }
        for doc, meta, distance in zip(
            result["documents"][0],
            result["metadatas"][0],
            result["distances"][0]
        )
    ]

    return hits, assumed


def is_in_scope(question):
    result = ollama.chat(
        model=LLM_MODEL,
        messages=[
            {"role": "system", "content": GATE_SYSTEM},
            {"role": "user", "content": f"Câu hỏi: {question}"}
        ],
        options={
            "temperature": 0,
            "num_predict": 5
        }
    )

    output = result["message"]["content"].strip().upper()

    if DEBUG:
        print("[gate]", repr(output))

    return output.startswith("CÓ")


def answer(question):
    """Trả về luồng trả lời và danh sách tài liệu tìm được."""

    if not question.strip():
        return iter(["Bạn hãy nhập câu hỏi."]), []

    if col.count() == 0:
        return iter(["Chưa có dữ liệu trong Vector Database."]), []

    hits, assumed = retrieve(question)
    top = hits[0]["score"] if hits else 0.0

    if DEBUG:
        print(f"[debug] top={top:.3f}")

    # Lớp 1: kiểm tra độ tương đồng
    if not hits or top < THRESHOLD:
        return iter([REFUSAL]), hits

    # Lớp 3: kiểm tra chủ đề ở vùng điểm trung gian
    if top < HIGH and not is_in_scope(question):
        return iter([REFUSAL]), hits

    note = ""
    if assumed:
        note = (
            f"Câu hỏi không nêu năm. "
            f"Hãy ghi rõ thông tin dưới đây thuộc năm {assumed}.\n\n"
        )

    context = "\n\n---\n\n".join(
        hit["text"] for hit in hits
    )

    messages = [
        {"role": "system", "content": SYSTEM},
        {
            "role": "user",
            "content": (
                f"{note}TÀI LIỆU:\n{context}\n\n"
                f"CÂU HỎI: {question}"
            )
        }
    ]

    def stream():
        for chunk in ollama.chat(
            model=LLM_MODEL,
            messages=messages,
            stream=True
        ):
            yield chunk["message"]["content"]

    return stream(), hits



if __name__ == "__main__":
    while True:
        question = input("\nCâu hỏi (Enter để thoát): ").strip()

        if not question:
            break

        start = time.perf_counter()

        try:
            stream, hits = answer(question)
            first = None

            for token in stream:
                if first is None:
                    first = time.perf_counter() - start

                print(token, end="", flush=True)

            total = time.perf_counter() - start

            print(
                f"\n\n[Token đầu: {first or 0:.1f}s"
                f" | Tổng: {total:.1f}s]"
            )

            # Chỉ hiển thị tài liệu khi điểm đạt ngưỡng
            if hits and hits[0]["score"] >= THRESHOLD:
                print("\n[Tài liệu tham khảo]")

                for hit in hits:
                    meta = hit["meta"]
                    print(
                        f"  {hit['score']:.3f} "
                        f"{meta.get('title', 'Không rõ tài liệu')} "
                        f"- trang {meta.get('page', '?')}"
                    )

        except Exception as error:
            print(f"\nLỗi: {error}")
