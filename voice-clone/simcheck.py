# 用 Seed-VC 自带的 CAM++ 音色编码器对比音色相似度
import os, sys, glob
import numpy as np, torch, librosa, soundfile as sf
SEEDVC=os.environ.get("SEEDVC_DIR", r"E:/tools/seed-vc"); sys.path.insert(0, SEEDVC); os.chdir(SEEDVC)
os.environ.setdefault("HF_HUB_OFFLINE","1"); os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING","1")
import inference_v2
from types import SimpleNamespace
ns=SimpleNamespace(diffusion_steps=10,length_adjust=1.0,intelligibility_cfg_rate=0.7,similarity_cfg_rate=0.7,top_p=0.9,temperature=1.0,repetition_penalty=1.0,convert_style=False,anonymization_only=False,ar_checkpoint_path=None,cfm_checkpoint_path=None,compile=False)
w=inference_v2.load_v2_models(ns)
def emb(path):
    a,_=librosa.load(path, sr=16000)
    t=torch.tensor(a).unsqueeze(0).float()
    s=w.compute_style(t)
    s=s.squeeze(0).detach().cpu().numpy().astype(np.float64)
    return s/np.linalg.norm(s)
ref_dir=os.path.join(os.path.dirname(os.path.abspath(__file__)), "voice-src", "refs")
refs={os.path.basename(p)[:-4]: emb(p) for p in sorted(glob.glob(ref_dir+"/*.wav"))}
def cos(a,b): return float(np.dot(a,b))
target=sys.argv[1]
print('==', os.path.basename(target))
for name,e in sorted(refs.items(), key=lambda kv:-cos(emb(target),kv[1])):
    pass
te=emb(target)
print('  vs refs:', {k: round(cos(te,v),3) for k,v in sorted(refs.items(), key=lambda kv:-cos(te,kv[1]))[:4]})
for p in sys.argv[2:]:
    if os.path.isdir(p): files=sorted(glob.glob(p+'/*.wav'))
    else: files=[p]
    for f in files:
        e=emb(f); print(f'  {os.path.basename(f):40s} sim(ref_soft)={cos(e,refs["ref_soft"]):.3f}')
