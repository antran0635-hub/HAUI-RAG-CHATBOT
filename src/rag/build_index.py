import json
from pathlib import Path

import chromadb
import ollama

CHUNKS_PATH = Path("data/processed/chunks/haui_chunks.json")
DB_PATH = "vectordb"
COLLECTION = "tuyensinh"
EMBED_MODEL = "bge-m3"
BATCH = 32


def flat_meta(chunk):
    """ChromaDB chỉ nhận metadata dạng chữ/số."""
    meta = {}
    for k, v in chunk.items():
        if k == "text" or v is None:
            continue
        meta[k] = v if isinstance(v, (str, int, float, bool)) else json.dumps(v, ensure_ascii=False)
    return meta


def main():
    chunks = json.loads(CHUNKS_PATH.read_text(encoding="utf-8"))
    print("Số đoạn:", len(chunks))

    client = chromadb.PersistentClient(path=DB_PATH)
    try:
        client.delete_collection(COLLECTION)  # chạy lại sẽ tạo mới từ đầu
    except Exception:
        pass
    col = client.create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})

    for i in range(0, len(chunks), BATCH):
        batch = chunks[i:i + BATCH]
        texts = [c["text"] for c in batch]
        embs = ollama.embed(model=EMBED_MODEL, input=texts)["embeddings"]
        col.add(
            ids=[c["chunk_id"] for c in batch],
            documents=texts,
            embeddings=embs,
            metadatas=[flat_meta(c) for c in batch],
        )
        print(f"Đã xử lý {min(i + BATCH, len(chunks))}/{len(chunks)}")
    print("Xong. Tổng số vector:", col.count())


if __name__ == "__main__":
    main()