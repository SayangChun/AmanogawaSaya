# -*- coding: utf-8 -*-
"""批量合成：读 JSON [{key,text},...]，模型只加载一次。"""
import os, sys, json, time, tempfile
from types import SimpleNamespace
import numpy as np
SEEDVC_DIR = os.environ.get("SEEDVC_DIR", r"E:/tools/seed-vc")
sys.path.insert(0, SEEDVC_DIR); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(SEEDVC_DIR)
os.environ.setdefault("HF_HUB_OFFLINE", "1"); os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
import soundfile as sf
from saya_say import edge_tts_to_wav, REF_DIR
import inference_v2
jobs = json.load(open(sys.argv[1], encoding="utf-8"))
outdir = sys.argv[2]; os.makedirs(outdir, exist_ok=True)
voice = sys.argv[3] if len(sys.argv) > 3 else "zh-CN-XiaoyiNeural"
ref = sys.argv[4] if len(sys.argv) > 4 else os.path.join(REF_DIR, "ref_soft.wav")
ns = SimpleNamespace(diffusion_steps=int(sys.argv[5]) if len(sys.argv)>5 else 10, length_adjust=1.0, intelligibility_cfg_rate=float(sys.argv[6]) if len(sys.argv)>6 else 0.7, similarity_cfg_rate=float(sys.argv[7]) if len(sys.argv)>7 else 0.7,
                     top_p=0.9, temperature=1.0, repetition_penalty=1.0, convert_style=False, anonymization_only=False,
                     ar_checkpoint_path=None, cfm_checkpoint_path=None, compile=False)
for j in jobs:
    t0 = time.time()
    tmp = tempfile.mkdtemp(prefix="saya_"); src = os.path.join(tmp, "src.wav")
    edge_tts_to_wav(j["text"], voice, src)
    sr, audio = inference_v2.convert_voice_v2(src, ref, ns)
    audio = np.asarray(audio, dtype=np.float32).squeeze()
    p = float(np.abs(audio).max())
    if p > 0: audio = audio / p * 0.95
    out = os.path.join(outdir, j["key"] + ".wav")
    sf.write(out, audio, sr)
    print(f"{j['key']} ok {len(audio)/sr:.2f}s ({time.time()-t0:.1f}s) | {j['text']}", flush=True)
