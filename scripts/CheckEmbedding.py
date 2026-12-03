import time
import numpy as np
import torch
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.embedder import embed

print("cuda available:", torch.cuda.is_available())

texts = ["What is the annual leave policy?",
         "ما هي سياسة الإجازة السنوية؟",
         "سعر الذهب ارتفع اليوم"]

t = time.time()
v = np.array(embed(texts))
print("first call (includes warm-up):", round(time.time() - t, 2), "s")
print("count:", len(v), "| dim:", v.shape[1])
print("norms (should be ~1.0):", np.linalg.norm(v, axis=1).round(3))
print("translation pair:", round(float(v[0] @ v[1]), 3))
print("unrelated pair:  ", round(float(v[0] @ v[2]), 3))

assert embed([]) == []
print("empty input: ok")

r = np.array(embed(texts[::-1]))
print("order preserved:", np.allclose(r[::-1], v, atol=1e-3))

long_text = "هذا نص طويل للاختبار " * 800
print("very long text ok, dim:", len(embed([long_text])[0]))

chunks = ["اختبار سرعة الترميز للنص العربي " * 60] * 20
for label in ("run 1", "run 2"):
    t = time.time()
    embed(chunks)
    print(label, "20 chunks:", round(time.time() - t, 2), "s")