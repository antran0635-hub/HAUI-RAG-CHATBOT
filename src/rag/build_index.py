
import json
import math
from pathlib import Path

import chromadb
import ollama


# =========================
# CẤU HÌNH
# =========================

CHUNKS_PATH = Path("data/processed/chunks/haui_chunks.json")

DB_PATH = "vectordb"

COLLECTION = "tuyensinh"
STAGING_COLLECTION = "tuyensinh_staging"
BACKUP_COLLECTION = "tuyensinh_backup"

EMBED_MODEL = "bge-m3"
BATCH = 32


# =========================
# XỬ LÝ METADATA
# =========================

def flat_meta(chunk):
    """
    Chuyển metadata về các kiểu dữ liệu
    mà ChromaDB hỗ trợ.
    """

    meta = {}

    for key, value in chunk.items():

        if key == "text" or value is None:
            continue

        if isinstance(value, (str, int, float, bool)):
            if isinstance(value, float) and not math.isfinite(value):
                continue

            meta[key] = value

        else:
            meta[key] = json.dumps(
                value,
                ensure_ascii=False
            )

    return meta


# =========================
# ĐỌC VÀ KIỂM TRA CHUNKS
# =========================

def load_chunks():

    if not CHUNKS_PATH.exists():
        raise FileNotFoundError(
            f"Không tìm thấy file: {CHUNKS_PATH}"
        )

    chunks = json.loads(
        CHUNKS_PATH.read_text(encoding="utf-8")
    )

    if not isinstance(chunks, list) or not chunks:
        raise ValueError(
            "File chunks không có dữ liệu hợp lệ."
        )

    seen_ids = set()

    for index, chunk in enumerate(chunks):

        if not isinstance(chunk, dict):
            raise ValueError(
                f"Chunk thứ {index} không phải object."
            )

        chunk_id = chunk.get("chunk_id")
        text = chunk.get("text")

        if not isinstance(chunk_id, str) or not chunk_id.strip():
            raise ValueError(
                f"Chunk thứ {index} thiếu chunk_id hợp lệ."
            )

        if chunk_id in seen_ids:
            raise ValueError(
                f"Phát hiện chunk_id bị trùng: {chunk_id}"
            )

        seen_ids.add(chunk_id)

        if not isinstance(text, str) or not text.strip():
            raise ValueError(
                f"Chunk {chunk_id} không có nội dung."
            )

    return chunks


# =========================
# KIỂM TRA EMBEDDING
# =========================

def validate_embeddings(embeddings, expected_count):

    if not isinstance(embeddings, list):
        raise ValueError(
            "Ollama không trả về danh sách embeddings hợp lệ."
        )

    if len(embeddings) != expected_count:
        raise ValueError(
            f"Số embedding không khớp: "
            f"cần {expected_count}, nhận {len(embeddings)}."
        )

    dimension = None

    for index, embedding in enumerate(embeddings):

        if not isinstance(embedding, list) or not embedding:
            raise ValueError(
                f"Embedding thứ {index} không hợp lệ."
            )

        if dimension is None:
            dimension = len(embedding)

        elif len(embedding) != dimension:
            raise ValueError(
                "Các embedding có số chiều không đồng nhất."
            )

        for value in embedding:

            if not isinstance(value, (int, float)):
                raise ValueError(
                    "Embedding chứa giá trị không phải số."
                )

            if not math.isfinite(value):
                raise ValueError(
                    "Embedding chứa giá trị không hợp lệ."
                )

    return dimension


# =========================
# TẠO VECTOR INDEX
# =========================

def build_collection(client, chunks):

    # Xóa collection tạm cũ nếu còn tồn tại.
    try:
        client.delete_collection(STAGING_COLLECTION)
    except Exception:
        pass

    col = client.create_collection(
        name=STAGING_COLLECTION,
        metadata={"hnsw:space": "cosine"}
    )

    total = len(chunks)
    dimension = None

    print("\nBắt đầu tạo embedding...")
    print("Mô hình:", EMBED_MODEL)
    print("Batch:", BATCH)

    for i in range(0, total, BATCH):

        batch = chunks[i:i + BATCH]

        texts = [
            chunk["text"]
            for chunk in batch
        ]

        # Gọi Ollama tạo embedding.
        response = ollama.embed(
            model=EMBED_MODEL,
            input=texts
        )

        embeddings = response.get("embeddings")

        current_dimension = validate_embeddings(
            embeddings,
            len(batch)
        )

        if dimension is None:
            dimension = current_dimension

        elif current_dimension != dimension:
            raise ValueError(
                "Số chiều embedding thay đổi giữa các batch."
            )

        # Thêm dữ liệu vào ChromaDB.
        col.add(
            ids=[
                chunk["chunk_id"]
                for chunk in batch
            ],
            documents=texts,
            embeddings=embeddings,
            metadatas=[
                flat_meta(chunk)
                for chunk in batch
            ]
        )

        processed = min(i + BATCH, total)

        print(
            f"Đã xử lý {processed}/{total} chunks"
        )

    # Kiểm tra số lượng vector sau khi tạo.
    vector_count = col.count()

    if vector_count != total:
        raise RuntimeError(
            f"Số vector không khớp: "
            f"cần {total}, nhận {vector_count}."
        )

    print("\nĐã tạo xong collection tạm.")
    print("Số vector:", vector_count)
    print("Số chiều embedding:", dimension)

    return col


# =========================
# THAY THẾ COLLECTION AN TOÀN
# =========================

def replace_collection(client):

    old_moved = False
    new_moved = False

    try:

        # Chuyển collection cũ thành bản backup.
        try:
            old_col = client.get_collection(COLLECTION)

            old_col.modify(
                name=BACKUP_COLLECTION
            )

            old_moved = True

            print("Đã sao lưu collection cũ.")

        except Exception:
            print("Chưa có collection cũ để sao lưu.")

        # Đưa collection mới vào tên chính thức.
        new_col = client.get_collection(
            STAGING_COLLECTION
        )

        new_col.modify(
            name=COLLECTION
        )

        new_moved = True

        print("Đã chuyển collection mới thành công.")

    except Exception:

        print("\nCó lỗi khi thay thế collection.")

        # Nếu collection mới đã được chuyển tên,
        # xóa nó để khôi phục collection cũ.
        if new_moved:
            try:
                client.delete_collection(COLLECTION)
            except Exception:
                pass

        # Khôi phục collection cũ nếu đã sao lưu.
        if old_moved:
            try:
                backup = client.get_collection(
                    BACKUP_COLLECTION
                )

                backup.modify(name=COLLECTION)

                print("Đã khôi phục collection cũ.")

            except Exception as recovery_error:
                print(
                    "Không thể tự khôi phục collection cũ:",
                    recovery_error
                )

        raise

    # Chỉ xóa backup sau khi collection mới đã thay thế thành công.
    if old_moved:
        try:
            client.delete_collection(BACKUP_COLLECTION)
            print("Đã xóa bản backup cũ.")
        except Exception as error:
            print(
                "Cảnh báo: Không xóa được backup cũ:",
                error
            )


# =========================
# CHƯƠNG TRÌNH CHÍNH
# =========================

def main():

    print("================================")
    print("   BUILD HAUI VECTOR DATABASE")
    print("================================")

    # 1. Đọc và kiểm tra dữ liệu.
    chunks = load_chunks()

    print("Số chunks:", len(chunks))

    # 2. Kết nối ChromaDB.
    client = chromadb.PersistentClient(
        path=DB_PATH
    )

    # Nếu lần chạy trước bị gián đoạn khi đổi tên,
    # khôi phục backup khi collection chính không còn.
    try:
        client.get_collection(COLLECTION)

    except Exception:

        try:
            backup = client.get_collection(
                BACKUP_COLLECTION
            )

            backup.modify(name=COLLECTION)

            print("Đã khôi phục collection từ backup.")

        except Exception:
            pass

    try:

        # 3. Tạo collection mới ở khu vực tạm.
        build_collection(client, chunks)

        # 4. Chỉ thay collection cũ sau khi tạo thành công.
        replace_collection(client)

        # 5. Kiểm tra kết quả cuối cùng.
        final_col = client.get_collection(
            COLLECTION
        )

        print("\n================================")
        print("       HOÀN THÀNH")
        print("================================")
        print("Collection:", COLLECTION)
        print("Tổng số vector:", final_col.count())
        print("Database:", DB_PATH)

    except Exception as error:

        print("\nTẠO VECTOR DATABASE THẤT BẠI!")
        print("Nguyên nhân:", error)

        # Xóa collection tạm nếu quá trình tạo thất bại.
        # Không xóa collection chính thức.
        try:
            client.delete_collection(
                STAGING_COLLECTION
            )
        except Exception:
            pass

        raise


if __name__ == "__main__":
    main()
