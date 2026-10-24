import json
import random
import sys
from pathlib import Path

CHUNKS = Path("data/processed/chunks/haui_chunks.json")

source_kw = sys.argv[1].lower() if len(sys.argv) > 1 else ""
text_kw = sys.argv[2].lower() if len(sys.argv) > 2 else ""

chunks = json.loads(CHUNKS.read_text(encoding="utf-8"))
pool = [
    c for c in chunks
    if source_kw in c["source"].lower() and text_kw in c["text"].lower()
]
print(f"Có {len(pool)} chunk khớp bộ lọc")

random.seed(0)
for c in random.sample(pool, min(4, len(pool))):
    print("=" * 70)
    print(c["chunk_id"], "|", c["kind"], "|", c["n_chars"], "ký tự")
    print(c["text"])