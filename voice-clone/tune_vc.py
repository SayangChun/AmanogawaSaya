import os, sys, time, tempfile
import numpy as np, soundfile as sf
SEEDVC=os.environ.get("SEEDVC_DIR", r"E:/tools/seed-vc"); sys.path.insert(0, SEEDVC); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); os.chdir(SEEDVC)
os.environ.setdefault("HF_HUB_OFFLINE","1"); os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING","1")
from types import SimpleNamespace
import inference_v2
src=sys.argv[1]; ref=sys.argv[2]; outdir=sys.argv[3]; os.makedirs(outdir, exist_ok=True)
for spec in sys.argv[4:]:
    steps,intel,sim,top_p=[float(x) for x in spec.split(',')]
    ns=SimpleNamespace(diffusion_steps=int(steps),length_adjust=1.0,intelligibility_cfg_rate=intel,similarity_cfg_rate=sim,top_p=top_p,temperature=1.0,repetition_penalty=1.0,convert_style=False,anonymization_only=False,ar_checkpoint_path=None,cfm_checkpoint_path=None,compile=False)
    t=time.time(); sr,audio=inference_v2.convert_voice_v2(src,ref,ns)
    a=np.asarray(audio,dtype=np.float32).squeeze(); p=float(abs(a).max()); a=a/p*0.95
    name=f"s{int(steps)}_i{intel}_r{sim}_p{top_p}.wav"; sf.write(os.path.join(outdir,name),a,sr)
    print(name, f"{time.time()-t:.1f}s", flush=True)
