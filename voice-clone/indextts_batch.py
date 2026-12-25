# -*- coding: utf-8 -*-
"""IndexTTS-2.5 批量合成（单参考音色克隆，中文）。
用法: .venv/Scripts/python.exe indextts_batch.py jobs.json outdir [ref.wav] [lang] [emo]
"""
import os, sys, json, time
REPO = os.environ.get("INDEXTTS_REPO", r"E:/tools/index-tts")
REF_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "voice-src", "refs")
os.chdir(REPO); sys.path.insert(0, REPO)
os.environ.setdefault("HF_HUB_OFFLINE", "1")
from indextts.infer_v2_5 import IndexTTS2
jobs = json.load(open(sys.argv[1], encoding="utf-8"))
outdir = sys.argv[2]; os.makedirs(outdir, exist_ok=True)
ref = sys.argv[3] if len(sys.argv) > 3 else os.path.join(REF_DIR, "ref_soft.wav")
lang = sys.argv[4] if len(sys.argv) > 4 else "ZH"
t0 = time.time()
tts = IndexTTS2(cfg_path="checkpoints/config.yaml", model_dir="checkpoints", use_bf16=False, use_cuda_kernel=False, use_torch_compile=False, use_qwen_emo=False)
print(f"model loaded {time.time()-t0:.1f}s", flush=True)
for j in jobs:
    out = os.path.join(outdir, j["key"] + ".wav")
    if os.path.exists(out) and os.path.getsize(out) > 1000:
        print("skip", j["key"], flush=True); continue
    t = time.time()
    tts.infer(spk_audio_prompt=ref, text=j["text"], lang=lang, output_path=out, verbose=False)
    print(f"{j['key']} ok ({time.time()-t:.1f}s) | {j['text']}", flush=True)
