"""Nhiệm vụ 3: chia bản ghi trang (haui_documents.json) thành chunk cho vector DB.

- Văn bản thường: nối các dòng bị PDF ngắt cứng, rồi chia đệ quy theo đoạn -> dòng -> câu -> từ.
  Mỗi chunk dài tối đa CHUNK_SIZE ký tự, trong đó có tối đa OVERLAP ký tự lặp lại từ cuối chunk trước.
- Bảng Markdown: gom theo HÀNG (không bao giờ cắt đôi một hàng); dòng tiêu đề bảng được
  lặp lại ở đầu mỗi chunk để các con số luôn đi kèm tên cột. Phần tiêu đề không tính vào CHUNK_SIZE.
- Mỗi chunk có thêm dòng ngữ cảnh "[tên tài liệu - trang N]" để embedding biết đó là năm nào, văn bản nào.
- Bảng điểm chuẩn (kết quả xét tuyển) được extract_scores.py chuyển thành câu khẳng định + chunk nhóm ngành
  + chunk lịch sử điểm; file này gộp chúng vào và KHÔNG chia lại các bảng đó (tránh trùng lặp).
- Ghi thống kê chunk thực tế vào haui_chunks_stats.json để đưa vào báo cáo.
"""
import json
import re
import statistics
from collections import Counter
from pathlib import Path

IN_PATH = Path("data/processed/haui_documents.json")
OUT_PATH = Path("data/processed/chunks/haui_chunks.json")
SCORE_CHUNKS = Path("data/processed/chunks/haui_score_chunks.json")
STATS_PATH = Path("data/processed/chunks/haui_chunks_stats.json")

CHUNK_SIZE = 400  # ký tự (phần nội dung, chưa tính dòng ngữ cảnh và tiêu đề bảng)
OVERLAP = 50      # ký tự gối đầu giữa các chunk văn bản
MIN_CHARS = 20    # chunk ngắn hơn mức này bị bỏ (rác như số trang)

SEPARATORS = ["\n\n", "\n", ". ", "; ", ", ", " "]
SEPARATOR_ROW = re.compile(r"\|[\s:\-|]+\|")


# ---------- chia văn bản thường ----------

def _units(text, size, seps, tail=""):
    """Trả về list[(đoạn, dấu_phân_cách_đứng_sau)], mỗi đoạn dài <= size."""
    if len(text) <= size:
        return [(text, tail)]
    if not seps:  # chuỗi quá dài không có dấu cách (ví dụ URL): cắt cứng
        return [
            (text[i:i + size], "" if i + size < len(text) else tail)
            for i in range(0, len(text), size)
        ]
    sep = seps[0]
    if sep not in text:
        return _units(text, size, seps[1:], tail)

    keep = sep.rstrip() if sep.strip() else ""  # giữ lại dấu câu: ". " -> "."
    parts = text.split(sep)
    out = []
    for i, part in enumerate(parts):
        last = i == len(parts) - 1
        piece = part + ("" if last else keep)
        if not piece.strip():
            continue
        out.extend(_units(piece, size, seps[1:], tail if last else sep[len(keep):]))
    return out


def _length(items):
    return sum(len(t) for t, _ in items) + sum(len(s) for _, s in items[:-1])


def _join(items):
    return "".join(t + s for t, s in items[:-1]) + items[-1][0]


def _pack(units, size):
    """Gom các đoạn nhỏ thành chunk <= size ký tự (chưa gối đầu)."""
    chunks, cur = [], []
    for unit in units:
        if cur and _length(cur + [unit]) > size:
            chunks.append(_join(cur).strip())
            cur = []
        cur.append(unit)
    if cur:
        chunks.append(_join(cur).strip())
    return [c for c in chunks if c]


def _tail(text, n):
    """Lấy khoảng n ký tự cuối của text, bắt đầu từ đầu một từ nguyên vẹn."""
    if len(text) <= n:
        return text
    tail = text[-n:]
    if not text[-n - 1].isspace():  # đang cắt giữa từ -> bỏ phần từ dở
        cut = tail.find(" ")
        tail = tail[cut + 1:] if cut != -1 else ""
    return tail.strip()


def split_text(text, size=CHUNK_SIZE, overlap=OVERLAP):
    """Chunk <= size ký tự, trong đó đã gồm tối đa `overlap` ký tự lặp lại từ chunk trước."""
    body = size - overlap - 1  # trừ 1 ký tự cho dấu cách nối phần gối đầu với chunk
    chunks = _pack(_units(text.strip(), body, SEPARATORS), body)
    out = chunks[:1]
    for prev, cur in zip(chunks, chunks[1:]):
        tail = _tail(prev, overlap)
        out.append(f"{tail} {cur}" if tail else cur)
    return out


STRUCTURE = re.compile(
    r"\s*(\*\*|_\*|#|>|\||[-+*•]\s|\d+[.)]\s|[a-zđ][.)]\s|Điều\s+\d+|Chương\s+[IVXLC\d]+|Mục\s+\d+)"
)
SENTENCE_END = (".", ";", ":", "!", "?")


def unwrap(text):
    """PDF ngắt dòng cứng ~80 ký tự giữa câu: nối các dòng bị ngắt lại thành đoạn liền."""
    out = []
    for line in text.split("\n"):
        if (
            out
            and line.strip()
            and out[-1].strip()
            and not out[-1].rstrip().endswith(SENTENCE_END)
            and not STRUCTURE.match(line)
        ):
            out[-1] = out[-1].rstrip() + " " + line.strip()
        else:
            out.append(line)
    return "\n".join(out)


# ---------- chia bảng Markdown ----------

def first_cell(row):
    return row.strip().strip("|").split("|")[0].strip()


def looks_like_header(row):
    """Hàng dữ liệu bắt đầu bằng số thứ tự; hàng tiêu đề thì không."""
    return not re.match(r"\d", first_cell(row))


def is_separator(line):
    return bool(SEPARATOR_ROW.fullmatch(line.strip())) and "-" in line


def split_blocks(text):
    """Tách trang thành các khối ('text', str) hoặc ('table', [dòng])."""
    blocks, buf, kind = [], [], None
    for line in text.splitlines():
        k = "table" if line.lstrip().startswith("|") else "text"
        if buf and k != kind:
            blocks.append((kind, buf))
            buf = []
        kind = k
        buf.append(line)
    if buf:
        blocks.append((kind, buf))
    return [(k, b if k == "table" else "\n".join(b)) for k, b in blocks]


def split_table(lines, carried_header, size=CHUNK_SIZE):
    """Trả về (danh sách chunk, tiêu đề dùng cho các bảng tiếp theo)."""
    lines = [l for l in lines if l.strip()]
    header, rows = None, lines
    if len(lines) >= 2 and is_separator(lines[1]):
        if looks_like_header(lines[0]):
            header, rows = [lines[0], lines[1]], lines[2:]
        else:  # trang nối tiếp: hàng đầu thực ra là dữ liệu
            rows = [lines[0]] + lines[2:]
    if header is None and carried_header and rows:
        if carried_header[0].count("|") == rows[0].count("|"):
            header = carried_header  # mượn tiêu đề của bảng trang trước

    chunks, group, group_len = [], [], 0
    for row in rows:
        if group and group_len + len(row) + 1 > size:
            chunks.append("\n".join((header or []) + group))
            group, group_len = [], 0
        group.append(row)
        group_len += len(row) + 1
    if group:
        chunks.append("\n".join((header or []) + group))
    return chunks, (header or carried_header)


# ---------- chạy toàn bộ ----------

def length_stats(values):
    values = sorted(values)
    return {
        "n": len(values), "min": values[0], "mean": round(statistics.mean(values), 1),
        "median": statistics.median(values), "p95": values[int(0.95 * (len(values) - 1))], "max": values[-1],
    }


def main():
    docs = json.loads(IN_PATH.read_text(encoding="utf-8"))
    score_chunks = json.loads(SCORE_CHUNKS.read_text(encoding="utf-8")) if SCORE_CHUNKS.exists() else []
    replaced_types = {"ket_qua_xet_tuyen"} if score_chunks else set()
    chunks_out, dropped, replaced_blocks = [], 0, 0
    carried, current_source = None, None

    for doc in docs:
        if doc["source"] != current_source:  # sang tài liệu mới thì bỏ tiêu đề bảng cũ
            carried, current_source = None, doc["source"]
        context = f"[{doc['title']} - trang {doc['page']}]"

        pieces = []  # (loại, nội dung)
        for kind, content in split_blocks(doc["text"]):
            if kind == "table":
                if doc["doc_type"] in replaced_types:  # đã có chunk câu khẳng định từ extract_scores.py
                    replaced_blocks += 1
                    continue
                table_chunks, carried = split_table(content, carried)
                pieces.extend(("table", c) for c in table_chunks)
            elif content.strip():
                pieces.extend(("text", c) for c in split_text(unwrap(content)))

        for idx, (kind, body) in enumerate(pieces):
            if len(body.strip()) < MIN_CHARS:
                dropped += 1
                continue
            chunks_out.append({
                "chunk_id": f"{doc['id']}_c{idx}",
                "doc_id": doc["id"],
                "source": doc["source"],
                "title": doc["title"],
                "doc_type": doc["doc_type"],
                "year": doc["year"],
                "page": doc["page"],
                "kind": kind,
                "chunk_index": idx,
                "n_chars": len(body),
                "text": f"{context}\n{body}",
            })

    chunks_out.extend(score_chunks)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(chunks_out, ensure_ascii=False, indent=2), encoding="utf-8")

    kinds = sorted({c["kind"] for c in chunks_out})
    stats = {
        "parameters": {"chunk_size": CHUNK_SIZE, "overlap": OVERLAP, "min_chars": MIN_CHARS, "unit": "ký tự"},
        "n_documents": len(docs),
        "n_chunks": len(chunks_out),
        "n_score_chunks_merged": len(score_chunks),
        "table_blocks_replaced_by_sentences": replaced_blocks,
        "dropped_too_short": dropped,
        "overall": length_stats([c["n_chars"] for c in chunks_out]),
        "by_kind": {k: length_stats([c["n_chars"] for c in chunks_out if c["kind"] == k]) for k in kinds},
        "by_doc_type": dict(Counter(c["doc_type"] for c in chunks_out)),
        "by_source": dict(Counter(c["source"] for c in chunks_out
                                  if c["kind"] not in ("score_group", "score_history"))),
        "aggregated_score_chunks": sum(1 for c in chunks_out if c["kind"] in ("score_group", "score_history")),
    }
    STATS_PATH.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Đã ghi {len(chunks_out)} chunk từ {len(docs)} bản ghi trang -> {OUT_PATH}")
    print(f"  (bỏ {dropped} chunk quá ngắn; {replaced_blocks} khối bảng điểm chuẩn đã thay bằng "
          f"{len(score_chunks)} chunk câu khẳng định/nhóm ngành/lịch sử)")
    print("\nTheo tài liệu (chưa tính chunk tổng hợp nhóm ngành/lịch sử điểm):")
    for source, n in stats["by_source"].items():
        print(f"  {source}: {n} chunk")
    print(f"  + {stats['aggregated_score_chunks']} chunk tổng hợp (nhóm ngành, lịch sử điểm) lấy từ nhiều trang/năm")
    print("\n| Loại chunk | Số chunk | Độ dài TB | Trung vị | Lớn nhất |")
    print("|---|---|---|---|---|")
    for k, v in stats["by_kind"].items():
        print(f"| {k} | {v['n']} | {v['mean']} | {v['median']} | {v['max']} |")
    o = stats["overall"]
    print(f"| **Tổng** | **{o['n']}** | **{o['mean']}** | **{o['median']}** | **{o['max']}** |")
    long_text = sum(1 for c in chunks_out if c["kind"] == "text" and c["n_chars"] > CHUNK_SIZE)
    print(f"\nChunk văn bản vượt {CHUNK_SIZE} ký tự: {long_text}  | thống kê đầy đủ: {STATS_PATH}")


if __name__ == "__main__":
    main()
