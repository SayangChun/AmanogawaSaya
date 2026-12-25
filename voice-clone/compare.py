# -*- coding: utf-8 -*-
"""多变体对比合成：spec.json 定义句子与变体，一次加载模型跑完。"""
import os, sys, json, time, tempfile
from types import SimpleNamespace
import numpy as np, soundfile as sf
SEEDVC = os.environ.get("SEEDVC_DIR", r"E:/tools/seed-vc")
sys.path.insert(0, SEEDVC); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(SEEDVC)
os.environ.setdefault("HF_HUB_OFFLINE", "1"); os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
from saya_say import edge_tts_to_wav, REF_DIR
import inference_v2
spec = json.load(open(sys.argv[1], encoding="utf-8"))
outroot = sys.argv[2]
for v in spec["variants"]:
    vdir = os.path.join(outroot, v["name"]); os.makedirs(vdir, exist_ok=True)
    ref = os.path.join(REF_DIR, v.get("ref", "ref_soft.wav"))
    voice = v.get("voice", "zh-CN-XiaoyiNeural")
    ns = SimpleNamespace(diffusion_steps=v.get("steps", 25), length_adjust=1.0,
                         intelligibility_cfg_rate=v.get("intel", 0.7), similarity_cfg_rate=v.get("sim", 0.7),
                         top_p=v.get("top_p", 0.9), temperature=v.get("temp", 1.0), repetition_penalty=v.get("rep", 1.0),
                         convert_style=v.get("style", False), anonymization_only=False,
                         ar_checkpoint_path=None, cfm_checkpoint_path=None, compile=False)
    for sid, text in spec["sents"]:
        t0 = time.time()
        tmp = tempfile.mkdtemp(prefix="saya_"); src = os.path.join(tmp, "src.wav")
        edge_tts_to_wav(text, voice, src)
        sr, audio = inference_v2.convert_voice_v2(src, ref, ns)
        a = np.asarray(audio, dtype=np.float32).squeeze()
        p = float(np.abs(a).max())
        if p > 0: a = a / p * 0.95
        sf.write(os.path.join(vdir, sid + ".wav"), a, sr)
        print(f"{v['name']} {sid} ok ({time.time()-t0:.1f}s)", flush=True)
