# Chatbot tư vấn tuyển sinh HaUI (Local RAG)

Embedding `BAAI/bge-m3` → ChromaDB → LLM local (Qwen2.5-7B / PhoGPT qua Ollama) → giao diện Streamlit.

## Cài đặt
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
ollama pull qwen2.5:7b
```

## Chạy
```bash
# 1) Bỏ PDF/MD/TXT tuyển sinh vào data/ rồi nạp vào ChromaDB
python ingest.py
# 2) Mở giao diện
streamlit run app.py
```
Chưa có dữ liệu/Ollama? App tự chạy **DEMO mode** (hoặc ép bằng `DEMO_MODE=1`).

## Cấu trúc
- `app.py` – giao diện chat, quick prompts, streaming, trích dẫn nguồn
- `rag_backend.py` – guardrail 3 lớp, truy xuất, prompt, gọi Ollama
- `ingest.py` – làm sạch, chunking 400/50 từ, embedding, lưu ChromaDB
- `docs/wireframe.drawio` – wireframe (mở bằng draw.io); `docs/wireframe.png` – bản ảnh

## Biến môi trường
`LLM_MODEL`, `EMBED_MODEL`, `CHROMA_DIR`, `MIN_SCORE` (mặc định 0.35), `DEMO_MODE`.
