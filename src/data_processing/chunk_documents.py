
"""
Nhiệm vụ 3: Chia bản ghi trang thành các chunk cho vector DB.

- Văn bản thường: chia theo đoạn, dòng, câu và từ.
- Các chunk văn bản có overlap với chunk trước.
- Bảng Markdown: chia theo hàng, không cắt đôi hàng.
- Tiêu đề bảng được lặp lại trong các chunk.
- Mỗi chunk có dòng ngữ cảnh tên tài liệu và số trang.
"""

import json
import re
from collections import Counter
from pathlib import Path


# =========================
# 1. CẤU HÌNH
# =========================

IN_PATH = Path("data/processed/haui_documents.json")
OUT_PATH = Path("data/processed/chunks/haui_chunks.json")

CHUNK_SIZE = 400
OVERLAP = 50
MIN_CHARS = 20

# Thứ tự ưu tiên vị trí ngắt văn bản
SEPARATORS = [
    "\n\n",
    "\n",
    ". ",
    "; ",
    ", ",
    " "
]

SENTENCE_END = (".", ";", ":", "!", "?")


# =========================
# 2. CHUẨN HÓA VĂN BẢN
# =========================

def clean_text(text: str) -> str:
    """Chuẩn hóa văn bản trước khi chia chunk."""

    text = text.replace("\u00a0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def unwrap(text: str) -> str:
    """
    Nối các dòng bị PDF ngắt cứng.
    Giữ nguyên các dòng tiêu đề, danh sách và bảng.
    """

    output = []

    structure = re.compile(
        r"^\s*(\*\*|_\*|#|>|"
        r"\||[-+*•]\s|"
        r"\d+[.)]\s|"
        r"[a-zđ][.)]\s|"
        r"Điều\s+\d+|"
        r"Chương\s+[IVXLC\d]+|"
        r"Mục\s+\d+)",
        re.IGNORECASE
    )

    for line in text.splitlines():

        current = line.strip()

        if not current:
            output.append("")
            continue

        if (
            output
            and output[-1].strip()
            and not output[-1].rstrip().endswith(SENTENCE_END)
            and not structure.match(current)
        ):
            output[-1] = output[-1].rstrip() + " " + current

        else:
            output.append(current)

    return "\n".join(output)


# =========================
# 3. TÌM VỊ TRÍ NGẮT
# =========================

def find_cut(text: str, limit: int) -> int:
    """
    Tìm vị trí ngắt tốt nhất trong giới hạn limit.

    Ưu tiên:
    đoạn -> dòng -> câu -> dấu phẩy -> khoảng trắng.
    """

    if len(text) <= limit:
        return len(text)

    if limit <= 0:
        return 0

    window = text[:limit + 1]

    for separator in SEPARATORS:

        position = window.rfind(separator)

        if position > 0:
            cut = position + len(separator)

            # Không để chunk quá giới hạn
            if cut <= limit:
                return cut

    # Không tìm được dấu phân cách: cắt cứng
    return limit


# =========================
# 4. LẤY PHẦN OVERLAP
# =========================

def get_overlap(text: str, size: int = OVERLAP) -> str:
    """Lấy phần cuối chunk trước để đưa sang chunk sau."""

    if size <= 0 or not text:
        return ""

    if len(text) <= size:
        return text.strip()

    tail = text[-size:]

    # Không bắt đầu overlap giữa một từ
    first_space = re.search(r"\s", tail)

    if first_space:
        tail = tail[first_space.end():]

    else:
        tail = ""

    return tail.strip()


# =========================
# 5. CHIA VĂN BẢN THƯỜNG
# =========================

def split_text(
    text: str,
    size: int = CHUNK_SIZE,
    overlap: int = OVERLAP
):
    """
    Chia văn bản thành các chunk.

    Mỗi chunk không vượt quá size ký tự.
    Overlap chỉ được thêm từ chunk thứ hai.
    """

    if size <= 0:
        raise ValueError("CHUNK_SIZE phải lớn hơn 0.")

    if overlap < 0 or overlap >= size:
        raise ValueError(
            "OVERLAP phải >= 0 và nhỏ hơn CHUNK_SIZE."
        )

    text = clean_text(text)

    if not text:
        return []

    chunks = []
    remaining = text
    previous_tail = ""

    while remaining:

        prefix = previous_tail

        # Dành chỗ cho phần overlap và dấu cách
        separator_len = 1 if prefix else 0
        available = size - len(prefix) - separator_len

        if available <= 0:
            prefix = ""
            available = size

        # Nếu phần còn lại vừa với giới hạn
        if len(remaining) <= available:

            chunk = (
                f"{prefix} {remaining}"
                if prefix else remaining
            ).strip()

            if chunk:
                chunks.append(chunk)

            break

        # Tìm vị trí ngắt phù hợp
        cut = find_cut(remaining, available)

        if cut <= 0:
            cut = available

        content = remaining[:cut].strip()
        remaining = remaining[cut:].strip()

        chunk = (
            f"{prefix} {content}"
            if prefix else content
        ).strip()

        if chunk:
            chunks.append(chunk)

        # Tạo overlap cho chunk tiếp theo
        previous_tail = get_overlap(chunk, overlap)

    return chunks


# =========================
# 6. TÁCH VĂN BẢN VÀ BẢNG
# =========================

def split_blocks(text: str):
    """
    Tách nội dung thành các khối:
    ('text', nội dung văn bản)
    ('table', danh sách các dòng bảng)
    """

    blocks = []
    buffer = []
    current_kind = None

    for line in text.splitlines():

        kind = (
            "table"
            if line.lstrip().startswith("|")
            else "text"
        )

        if buffer and kind != current_kind:

            if current_kind == "table":
                blocks.append((current_kind, buffer))
            else:
                blocks.append(
                    (current_kind, "\n".join(buffer))
                )

            buffer = []

        current_kind = kind
        buffer.append(line)

    if buffer:

        if current_kind == "table":
            blocks.append((current_kind, buffer))
        else:
            blocks.append(
                (current_kind, "\n".join(buffer))
            )

    return blocks


# =========================
# 7. KIỂM TRA DÒNG PHÂN CÁCH
# =========================

def is_separator(line: str) -> bool:
    """Kiểm tra dòng phân cách trong bảng Markdown."""

    cells = line.strip().strip("|").split("|")

    if len(cells) < 2:
        return False

    return all(
        re.fullmatch(r"\s*:?-{3,}:?\s*", cell)
        is not None
        for cell in cells
    )


# =========================
# 8. XÁC ĐỊNH SỐ CỘT BẢNG
# =========================

def column_count(row: str) -> int:
    """Đếm số cột của một hàng Markdown."""

    return len(row.strip().strip("|").split("|"))


# =========================
# 9. CHIA BẢNG MARKDOWN
# =========================

def split_table(
    lines,
    carried_header=None,
    size=CHUNK_SIZE
):
    """
    Chia bảng theo hàng.

    Không cắt đôi một hàng.
    Tiêu đề được lặp lại trong từng chunk.

    Trả về:
    - Danh sách chunk bảng.
    - Tiêu đề bảng để dùng cho trang kế tiếp.
    """

    lines = [
        line.strip()
        for line in lines
        if line.strip()
    ]

    if not lines:
        return [], None

    header = None
    rows = lines

    # Trường hợp có tiêu đề và dòng phân cách
    if len(lines) >= 2 and is_separator(lines[1]):

        header = [lines[0], lines[1]]
        rows = lines[2:]

    # Trường hợp bảng nối tiếp từ trang trước
    elif carried_header:

        if column_count(carried_header[0]) == column_count(lines[0]):
            header = carried_header

    chunks = []
    group = []
    group_length = 0

    for row in rows:

        row_length = len(row) + 1

        # Hàng quá dài: vẫn giữ nguyên hàng
        # Không cắt đôi hàng bảng
        if group and group_length + row_length > size:

            content = "\n".join(group)

            if header:
                content = "\n".join(header) + "\n" + content

            chunks.append(content)

            group = []
            group_length = 0

        group.append(row)
        group_length += row_length

    if group:

        content = "\n".join(group)

        if header:
            content = "\n".join(header) + "\n" + content

        chunks.append(content)

    # Chỉ giữ header nếu đã nhận diện được tiêu đề
    return chunks, header


# =========================
# 10. KIỂM TRA DỮ LIỆU ĐẦU VÀO
# =========================

def validate_documents(docs):
    """Kiểm tra cấu trúc dữ liệu JSON đầu vào."""

    if not isinstance(docs, list):
        raise ValueError(
            "Dữ liệu đầu vào phải là một danh sách."
        )

    required_fields = {
        "id",
        "source",
        "title",
        "doc_type",
        "year",
        "page",
        "text"
    }

    seen_ids = set()

    for index, doc in enumerate(docs):

        if not isinstance(doc, dict):
            raise ValueError(
                f"Bản ghi thứ {index} không phải object."
            )

        missing = required_fields - doc.keys()

        if missing:
            raise ValueError(
                f"Bản ghi thứ {index} thiếu trường: {missing}"
            )

        if not isinstance(doc["text"], str):
            raise ValueError(
                f"Bản ghi {doc['id']} có text không hợp lệ."
            )

        if not doc["id"] or not doc["source"]:
            raise ValueError(
                f"Bản ghi thứ {index} thiếu ID hoặc source."
            )

        if doc["id"] in seen_ids:
            raise ValueError(
                f"ID tài liệu bị trùng: {doc['id']}"
            )

        seen_ids.add(doc["id"])


# =========================
# 11. TẠO CHUNK CHO MỘT TRANG
# =========================

def process_document(doc, carried_header=None):
    """Chuyển một bản ghi trang thành danh sách chunk."""

    context = (
        f"[{doc['title']} - trang {doc['page']}]"
    )

    pieces = []
    header = carried_header

    blocks = split_blocks(doc["text"])

    for block_index, (kind, content) in enumerate(blocks):

        if kind == "table":

            table_chunks, detected_header = split_table(
                content,
                carried_header=header
            )

            pieces.extend(
                ("table", chunk)
                for chunk in table_chunks
            )

            # Cập nhật tiêu đề bảng
            header = detected_header

        else:

            # Văn bản xen giữa các bảng có thể là nội dung
            # khác, không nên tự động dùng header cũ cho bảng sau.
            header = None

            if content.strip():

                text = unwrap(content)

                text_chunks = split_text(text)

                pieces.extend(
                    ("text", chunk)
                    for chunk in text_chunks
                )

    output = []

    for kind, body in pieces:

        body = body.strip()

        if len(body) < MIN_CHARS:
            continue

        # Độ dài nội dung chính, chưa tính context
        content_length = len(body)

        output.append({
            "doc_id": doc["id"],
            "source": doc["source"],
            "title": doc["title"],
            "doc_type": doc["doc_type"],
            "year": doc["year"],
            "page": doc["page"],
            "kind": kind,
            "n_chars": content_length,
            "text": f"{context}\n{body}"
        })

    # Đánh lại index liên tục sau khi lọc
    for index, chunk in enumerate(output):

        chunk["chunk_index"] = index

        chunk["chunk_id"] = (
            f"{doc['id']}_c{index}"
        )

    return output, header


# =========================
# 12. CHẠY TOÀN BỘ TÀI LIỆU
# =========================

def main():

    if not IN_PATH.is_file():
        raise FileNotFoundError(
            f"Không tìm thấy file đầu vào: {IN_PATH}"
        )

    docs = json.loads(
        IN_PATH.read_text(encoding="utf-8")
    )

    validate_documents(docs)

    chunks_out = []

    current_source = None
    carried_header = None
    previous_page = None

    failed = 0

    for doc in docs:

        source = doc["source"]
        page = doc["page"]

        # Sang tài liệu mới thì xóa header cũ
        if source != current_source:

            carried_header = None
            previous_page = None
            current_source = source

        # Chỉ kế thừa header từ trang ngay trước
        # Không kế thừa nếu bị nhảy trang
        if (
            previous_page is None
            or page != previous_page + 1
        ):
            carried_header = None

        try:

            page_chunks, new_header = process_document(
                doc,
                carried_header
            )

            chunks_out.extend(page_chunks)

            carried_header = new_header
            previous_page = page

            print(
                f"[OK] {source} - trang {page}: "
                f"{len(page_chunks)} chunk"
            )

        except Exception as error:

            failed += 1
            carried_header = None
            previous_page = page

            print(
                f"[ERROR] {source} - trang {page}: {error}"
            )

    # =========================
    # 13. KIỂM TRA CHUNK
    # =========================

    chunk_ids = [
        chunk["chunk_id"]
        for chunk in chunks_out
    ]

    if len(chunk_ids) != len(set(chunk_ids)):
        raise ValueError(
            "Phát hiện chunk_id bị trùng."
        )

    # Kiểm tra giới hạn chunk văn bản
    oversized_text = [
        chunk for chunk in chunks_out
        if (
            chunk["kind"] == "text"
            and chunk["n_chars"] > CHUNK_SIZE
        )
    ]

    # Kiểm tra bảng có hàng vượt giới hạn
    oversized_table = [
        chunk for chunk in chunks_out
        if (
            chunk["kind"] == "table"
            and chunk["n_chars"] > CHUNK_SIZE
        )
    ]

    # =========================
    # 14. GHI FILE JSON
    # =========================

    OUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temp_path = OUT_PATH.with_suffix(".json.tmp")

    temp_path.write_text(
        json.dumps(
            chunks_out,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    temp_path.replace(OUT_PATH)

    # =========================
    # 15. THỐNG KÊ
    # =========================

    print("\n" + "=" * 60)
    print("KẾT QUẢ CHIA CHUNK")
    print("=" * 60)

    print(f"Tổng số bản ghi trang: {len(docs)}")
    print(f"Tổng số chunk: {len(chunks_out)}")
    print(f"Số trang lỗi: {failed}")

    if chunks_out:

        sizes = [
            chunk["n_chars"]
            for chunk in chunks_out
        ]

        print(
            f"Độ dài trung bình: "
            f"{sum(sizes) / len(sizes):.1f} ký tự"
        )

        print(
            f"Độ dài lớn nhất: {max(sizes)} ký tự"
        )

        print(
            "Theo loại:",
            dict(Counter(
                chunk["kind"]
                for chunk in chunks_out
            ))
        )

        print("\nTheo tài liệu:")

        for source, count in Counter(
            chunk["source"]
            for chunk in chunks_out
        ).items():

            print(f"  {source}: {count} chunk")

    else:
        print("CẢNH BÁO: Không tạo được chunk nào.")

    print(
        f"\nChunk văn bản vượt giới hạn: "
        f"{len(oversized_text)}"
    )

    print(
        f"Chunk bảng vượt giới hạn: "
        f"{len(oversized_table)}"
    )

    print(f"\nĐã lưu tại: {OUT_PATH}")


if __name__ == "__main__":
    main()
