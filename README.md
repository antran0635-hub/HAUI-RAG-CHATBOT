HAUI-RAG-CHATBOT — Trợ lý tư vấn tuyển sinh HaUI (Hybrid RAG)Hệ thống hỏi–đáp tuyển sinh đại học chính quy cho Trường Đại học Công nghiệp Hà Nội (HaUI) theo kiến trúc Hybrid RAG, kết hợp xử lý cục bộ (tiền xử lý có định lượng, nhúng vector BAAI/bge-m3 qua Ollama, lưu trữ ChromaDB, tầng Guardrails 3 lớp, xác thực/lưu lịch sử SQLite) với tầng sinh câu trả lời qua Gemini API và giao diện Streamlit.Kiến trúc tổng quanKho tri thức (Offline): 7 tài liệu PDF tuyển sinh (2024–2026) → chuẩn hóa Markdown & lọc nhiễu → 1.769 chunk (text, table, score_row, score_group, score_history) → mã hóa bằng Ollama + BAAI/bge-m3 → lưu tại vectordb/ (ChromaDB).Luồng hỏi–đáp (Online — 4 chặng):Kiểm tra đầu vào, xử lý lịch sử hội thoại & Guardrails lớp 1 (hỗ trợ cả tiếng Việt không dấu và mẫu injection/OOD).Truy xuất lai cục bộ (build_where, _keyword_boost, fallback metadata, khử trùng nguồn (title, page)).Kiểm tra ngưỡng/phạm vi và sinh câu trả lời qua Gemini API (streaming, gắn trích dẫn tài liệu + trang).Hiển thị trên Streamlit (st.write_stream, st.expander("Nguồn tham khảo"), ẩn điểm tương quan nội bộ).Xác thực & lưu trữ phiên: SQLite (src/auth/db.py, src/auth/service.py) với băm mật khẩu PBKDF2-HMAC-SHA256 + salt, quản lý hội thoại theo user_id, kèm chế độ Khách không ghi DB.Cấu trúc thư mục chínhHAUI-RAG-CHATBOT/
├── src/
│   ├── auth/              # SQLite init_db, đăng ký/đăng nhập, lưu lịch sử hội thoại
│   ├── rag/               # pipeline.py (retrieve, guardrails, streaming Gemini)
│   └── ui/                # app.py (Streamlit), rag_backend.py (khử trùng, routing, API key phiên)
├── scripts/               # run_benchmark.py và các script xử lý/kiểm định dữ liệu
├── data/                  # haui_documents.json, noise_report.json, benchmark_results.json
├── vectordb/              # Chỉ mục ChromaDB cục bộ (không commit dữ liệu lớn nếu có)
└── .env                   # Cấu hình GEMINI_API_KEY / GEMINI_MODEL (ngoài Git)
Cài đặt & chạy nhanh (Windows PowerShell)PowerShellSet-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
& D:\Git\HAUI-RAG-CHATBOT\venv\Scripts\Activate.ps1
$env:PYTHONPATH = "."

# 1. Kiểm tra cú pháp các module chính
python -m py_compile src\ui\rag_backend.py src\ui\app.py src\auth\db.py src\auth\service.py

# 2. Chạy bộ benchmark 15 câu hỏi
python scripts\run_benchmark.py

# 3. Khởi chạy giao diện Streamlit
python -m streamlit run src\ui\app.py
Biến môi trường & bảo mậtTạo file .env (đã đưa vào .gitignore) chứa GEMINI_API_KEY và tùy chọn GEMINI_MODEL (mặc định gemini-3.5-flash-lite / gemini-3.1-flash-lite).Khi demo/chia sẻ cho người khác: ưu tiên cấu hình key ở phía máy chủ/secrets; ô API Key tạm cho phiên trong mục Nâng cao chỉ giữ trong bộ nhớ phiên, không lưu vào SQLite hay GitHub.Đảm bảo Ollama đang chạy và đã tải mô hình BAAI/bge-m3 trước khi truy xuất.Đánh giá & lưu ý hiện tạiTrên bộ kiểm thử 15 câu (gemini-3.1-flash-lite): 0% ảo giác / 0% rò rỉ prompt; Guardrails lớp 1 chặn sớm 5/6 câu ngoài phạm vi/injection sau bản vá; danh sách nguồn đã khử trùng (title, page).Các hạn chế đã ghi nhận: một số bản ghi score_history thiếu metadata năm (year: None), bảng dài vỡ tiêu đề ở đề án 2024, và biến thể câu hỏi yêu cầu bịa điểm kèm số liệu giả định (TC-14) cần tiếp tục siết ở lớp đầu.
Thành viên nhóm 12 (Học phần Trí tuệ nhân tạo — HaUI)
Trần Bình An (Nhóm trưởng) — Điều phối, GitHub, tiền xử lý/chuẩn hóa bảng, chunking, tổng hợp & rà soát báo cáo, kiểm thử.
Bùi Ngọc Tấn Anh — RAG pipeline, embedding BGE-M3 + ChromaDB, Guardrails, truy xuất & tích hợp Gemini API.
Nguyễn Hoàng Hải Anh — Wireframe, giao diện Streamlit, streaming, hiển thị trích dẫn.