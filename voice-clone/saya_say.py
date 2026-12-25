# -*- coding: utf-8 -*-
"""
沙夜中文语音生成（独立工具，与桌宠无关）
流程：Edge TTS 生成自然中文语气 -> Seed-VC v2 把音色转成沙夜（参考音频）

用法:
  E:/tools/seedvc-env/Scripts/python.exe E:/tools/saya-voice/saya_say.py --text "晚上好呀。" --out out.wav
  可选: --voice zh-CN-XiaoyiNeural  --ref <参考wav>  --steps 10  --cfg 0.7
"""
import os, sys, argparse, asyncio, time, tempfile
import numpy as np

SEEDVC_DIR = os.environ.get("SEEDVC_DIR", r"E:/tools/seed-vc")
REF_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "voice-src", "refs")
sys.path.insert(0, SEEDVC_DIR)
os.chdir(SEEDVC_DIR)
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

import soundfile as sf

def edge_tts_to_wav(text, voice, wav_path):
    import edge_tts
    mp3_path = wav_path + ".mp3"
    async def _run():
        comm = edge_tts.Communicate(text, voice)
        await comm.save(mp3_path)
    asyncio.run(_run())
    a, sr = sf.read(mp3_path, dtype="float32")
    if a.ndim > 1:
        a = a.mean(axis=1)
    sf.write(wav_path, a, sr)
    os.remove(mp3_path)
    return sr, len(a) / sr

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--text", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--voice", default="zh-CN-XiaoyiNeural")
    ap.add_argument("--ref", default=os.path.join(REF_DIR, "ref_soft.wav"))
    ap.add_argument("--steps", type=int, default=25)
    ap.add_argument("--cfg", type=float, default=0.7)
    ap.add_argument("--intelligibility", type=float, default=0.7)
    ap.add_argument("--similarity", type=float, default=0.7)
    a = ap.parse_args()

    import inference_v2
    from types import SimpleNamespace
    t0 = time.time()
    tmp = tempfile.mkdtemp(prefix="saya_")
    src = os.path.join(tmp, "src.wav")
    sr0, dur0 = edge_tts_to_wav(a.text, a.voice, src)
    t1 = time.time()
    ns = SimpleNamespace(diffusion_steps=a.steps, length_adjust=1.0,
                         intelligibility_cfg_rate=a.intelligibility, similarity_cfg_rate=a.similarity,
                         top_p=0.9, temperature=1.0, repetition_penalty=1.0,
                         convert_style=False, anonymization_only=False,
                         ar_checkpoint_path=None, cfm_checkpoint_path=None, compile=False)
    sr, audio = inference_v2.convert_voice_v2(src, a.ref, ns)
    t2 = time.time()
    audio = np.asarray(audio, dtype=np.float32).squeeze()
    peak = float(np.abs(audio).max())
    if peak > 0:
        audio = audio / peak * 0.95
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    sf.write(a.out, audio, sr)
    print(f"ok {a.out} | edge {dur0:.2f}s ({t1-t0:.1f}s) | vc {len(audio)/sr:.2f}s ({t2-t1:.1f}s) total {time.time()-t0:.1f}s | sr {sr}")

if __name__ == "__main__":
    main()
