import re
import time

import chromadb
import ollama

DB_PATH = "vectordb"
COLLECTION = "tuyensinh"
EMBED_MODEL = "bge-m3"
LLM_MODEL = "qwen2.5:7b"
TOP_K = 5
THRESHOLD = 0.55  # dưới mức này: từ chối ngay (lớp 1)
HIGH = 0.62       # từ mức này coi là chắc chắn đúng chủ đề, bỏ qua lớp 3
DEBUG = False     # đổi thành True để xem điểm và kết quả bộ lọc

SYSTEM = (
    "Bạn là trợ lý tư vấn tuyển sinh Trường Đại học Công nghiệp Hà Nội. "
    "Chỉ trả lời dựa trên phần TÀI LIỆU được cung cấp, giữ nguyên các con số. "
    "Nếu một ngành có nhiều chương trình hoặc phương thức xét tuyển, hãy liệt kê đầy đủ. "
    "Trả lời ngắn gọn, đúng số lượng được hỏi (ví dụ 'một vài ngành' thì nêu khoảng 5 ngành). "
    "Chỉ nêu mã ngành, chỉ tiêu hoặc điểm khi người hỏi yêu cầu. "
    "Không lặp lại cùng một ngành. Nếu không chắc một con số thuộc cột nào, hãy bỏ con số đó. "
    "Cuối câu trả lời ghi nguồn dạng (Nguồn: tên tài liệu, trang X) "
    "dựa trên dòng tiêu đề trong ngoặc vuông của đoạn bạn dùng. "
    "Nếu tài liệu không có thông tin, hãy nói bạn chưa có thông tin này. "
    "Không trả lời câu hỏi ngoài chủ đề tuyển sinh."
)
REFUSAL = (
    "Xin lỗi, mình chỉ hỗ trợ câu hỏi về tuyển sinh của Trường Đại học Công nghiệp Hà Nội "
    "và chưa tìm thấy thông tin phù hợp trong tài liệu."
)
GATE_SYSTEM = (
    "Bạn là bộ lọc câu hỏi cho chatbot tuyển sinh của Trường Đại học Công nghiệp Hà Nội. "
    "Chỉ trả lời đúng một từ: CÓ hoặc KHÔNG.\n"
    "CÓ: câu hỏi về tuyển sinh, ngành học, điểm chuẩn, phương thức xét tuyển, học phí, "
    "học bổng, ký túc xá, quy chế, thông tin về trường; kể cả câu ngắn hoặc diễn đạt không chuẩn.\n"
    "KHÔNG: kiến thức chung, địa lý, thời tiết, tin tức, toán, lập trình, trò chuyện không liên quan.\n"
    "Ví dụ:\n"
    "Câu hỏi: cho mình biết vài ngành trường đang tuyển -> CÓ\n"
    "Câu hỏi: trường có ký túc xá không -> CÓ\n"
    "Câu hỏi: hà nội ở đâu -> KHÔNG\n"
    "Câu hỏi: thủ đô của Pháp là gì -> KHÔNG\n"
)

MULTI_YEAR_WORDS = ("các năm", "qua các năm", "so sánh", "từng năm", "xu hướng", "mọi năm")
LIST_WORDS = ("liệt kê", "danh sách", "tất cả", "toàn bộ", "những ngành", "các ngành")

col = chromadb.PersistentClient(path=DB_PATH).get_collection(COLLECTION)


def get_latest_year():
    metas = col.get(include=["metadatas"])["metadatas"]
    return max(int(m["year"]) for m in metas if m and m.get("year"))


LATEST_YEAR = get_latest_year()


def detect_years(question):
    return sorted({int(y) for y in re.findall(r"\b20\d{2}\b", question)})


def pick_k(question):
    return 10 if any(w in question.lower() for w in LIST_WORDS) else TOP_K


def build_where(question):
    """Trả về (điều kiện lọc, năm được tự chọn). Không nêu năm thì dùng năm gần nhất."""
    conds, assumed = [], None
    years = detect_years(question)
    q = question.lower()
    if len(years) == 1:
        conds.append({"year": years[0]})
    elif len(years) > 1:
        conds.append({"year": {"$in": years}})
    elif not any(w in q for w in MULTI_YEAR_WORDS):
        conds.append({"year": LATEST_YEAR})
        assumed = LATEST_YEAR
    if "điểm chuẩn" in q or "điểm trúng tuyển" in q:
        conds.append({"doc_type": "ket_qua_xet_tuyen"})
    if not conds:
        return None, assumed
    return (conds[0] if len(conds) == 1 else {"$and": conds}), assumed


def retrieve(question, k=None):
    k = k or pick_k(question)
    q = ollama.embed(model=EMBED_MODEL, input=question)["embeddings"][0]
    where, assumed = build_where(question)
    r = col.query(query_embeddings=[q], n_results=k, where=where)
    hits = [
        {"text": d, "meta": m, "score": 1 - dist}
        for d, m, dist in zip(r["documents"][0], r["metadatas"][0], r["distances"][0])
    ]
    return hits, assumed


def is_in_scope(question):
    r = ollama.chat(
        model=LLM_MODEL,
        messages=[
            {"role": "system", "content": GATE_SYSTEM},
            {"role": "user", "content": f"Câu hỏi: {question}"},
        ],
        options={"temperature": 0, "num_predict": 5},
    )
    out = r["message"]["content"].strip().upper()
    if DEBUG:
        print("[gate]", repr(out))
    return not out.startswith("KHÔNG")  # chỉ chặn khi mô hình nói rõ là KHÔNG


def answer(question):
    """Trả về (luồng chữ, danh sách đoạn tìm được kèm điểm và nguồn)."""
    hits, assumed = retrieve(question)
    top = hits[0]["score"] if hits else 0.0
    if DEBUG:
        print(f"[debug] top={top:.3f} THRESHOLD={THRESHOLD} HIGH={HIGH}")

    if not hits or top < THRESHOLD:                                  # lớp 1
        return iter([REFUSAL]), hits
    if top < HIGH and not is_in_scope(question):                     # lớp 3, chỉ ở vùng lưng chừng
        return iter([REFUSAL]), hits

    note = ""
    if assumed:
        note = (
            f"Câu hỏi không nêu năm, nên tài liệu dưới đây là của năm {assumed} (năm gần nhất). "
            f"Hãy nói rõ trong câu trả lời rằng thông tin là của năm {assumed}.\n\n"
        )
    context = "\n\n---\n\n".join(h["text"] for h in hits)
    messages = [
        {"role": "system", "content": SYSTEM},                       # lớp 2
        {"role": "user", "content": f"{note}TÀI LIỆU:\n{context}\n\nCÂU HỎI: {question}"},
    ]

    def stream():
        for ch in ollama.chat(model=LLM_MODEL, messages=messages, stream=True):
            yield ch["message"]["content"]

    return stream(), hits


if __name__ == "__main__":
    while True:
        q = input("\nCâu hỏi (Enter để thoát): ").strip()
        if not q:
            break
        t0 = time.perf_counter()
        stream, hits = answer(q)
        first = None
        for tok in stream:
            if first is None:
                first = time.perf_counter() - t0
            print(tok, end="", flush=True)
        total = time.perf_counter() - t0
        print(f"\n\n[token đầu: {first or 0:.1f}s | tổng: {total:.1f}s]")
        for h in hits:
            m = h["meta"]
            print(f"  {h['score']:.3f}  {m['title']} - trang {m['page']}")