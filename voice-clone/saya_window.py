# -*- coding: utf-8 -*-
"""
沙夜语音 · 独立小窗
输入一句话 -> IndexTTS-2.5（沙夜音色 ref_soft）本地合成 -> 直接播放。
与桌宠/悬浮窗完全无关的独立工具。
"""
import os, sys, json, time, queue, threading, wave, datetime, traceback
import tkinter as tk
from tkinter import ttk

REPO = os.environ.get("INDEXTTS_REPO", r"E:/tools/index-tts")
BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, "out")
REF_DIR = os.path.join(BASE, "voice-src", "refs")
LOG = os.path.join(BASE, "window.log")

REF_LABEL = {
    "ref_soft.wav": "温柔（默认）",
    "ref_friendly.wav": "明快",
    "ref_gentle.wav": "轻柔",
    "ref_calm_teach.wav": "讲解",
    "ref_calm_teach2.wav": "讲解·二",
    "ref_warm.wav": "温暖",
    "ref_playful.wav": "俏皮",
    "ref_wistful.wav": "感慨",
}

def log(msg):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}] {msg}\n")
    except Exception:
        pass

def wav_duration(path):
    try:
        with wave.open(path, "rb") as w:
            return w.getnframes() / float(w.getframerate() or 22050)
    except Exception:
        return 3.0

def play_wav(path):
    import winsound
    winsound.PlaySound(None, winsound.SND_PURGE)
    winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)

def stop_wav():
    import winsound
    winsound.PlaySound(None, winsound.SND_PURGE)

class Engine:
    def __init__(self, events):
        self.events = events
        self.tts = None
        self.ref = os.path.join(REF_DIR, "ref_soft.wav")
        self.refs = {}
        try:
            meta = json.load(open(os.path.join(REF_DIR, "refs.json"), encoding="utf-8"))
            self.refs = {k: REF_LABEL.get(k, k) for k in meta}
        except Exception:
            self.refs = {"ref_soft.wav": "温柔（默认）"}
        self.ready = False

    def load(self):
        try:
            os.chdir(REPO)
            if REPO not in sys.path:
                sys.path.insert(0, REPO)
            os.environ.setdefault("HF_HUB_OFFLINE", "1")
            # 速度配置（实测见 README「加速」一节）：12 线程 / 16 步扩散 / GPT+CFM bf16（BigVGAN 保持 fp32）
            os.environ["INDEXTTS_DIFFUSION_STEPS"] = "16"
            os.environ["INDEXTTS_BF16_ALL"] = "1"
            import torch
            torch.set_num_threads(12)
            from indextts.infer_v2_5 import IndexTTS2
            self.tts = IndexTTS2(cfg_path="checkpoints/config.yaml", model_dir="checkpoints",
                                 use_bf16=False, use_cuda_kernel=False, use_torch_compile=False,
                                 use_qwen_emo=False)
            self.tts.dtype = torch.bfloat16
            log("model loaded, warming up")
            # 预热：把 oneDNN 内核、参考音频缓存（ref_soft）和首句的冷启动开销提前付掉
            warm = os.path.join(BASE, "_warmup.wav")
            try:
                self.tts.infer(spk_audio_prompt=self.ref, text="嗯。", lang="ZH",
                               output_path=warm, verbose=False)
                if os.path.exists(warm):
                    os.remove(warm)
            except Exception:
                log("warmup skipped: " + traceback.format_exc())
            self.ready = True
            self.events.put(("ready",))
            log("model ready")
        except Exception:
            log("load error: " + traceback.format_exc())
            self.events.put(("error", "模型加载失败，详见 window.log"))

    def synth(self, text, ref_name, out_path):
        try:
            self.tts.infer(spk_audio_prompt=os.path.join(REF_DIR, ref_name), text=text,
                           lang="ZH", output_path=out_path, verbose=False)
            self.events.put(("done", text, out_path))
            log(f"synth ok: {text} -> {out_path}")
        except Exception:
            log("synth error: " + traceback.format_exc())
            self.events.put(("error", "合成出错了，详见 window.log"))

class App:
    def __init__(self, selftest=None):
        self.root = tk.Tk()
        self.selftest = selftest
        self.root.title("沙夜语音")
        self.root.geometry("600x470")
        self.root.minsize(520, 420)
        # 居中显示并短暂置顶，避免被别的窗口盖住
        self.root.update_idletasks()
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        self.root.geometry(f"600x470+{(sw - 600) // 2}+{(sh - 470) // 2 - 40}")
        self.root.lift()
        try:
            self.root.attributes("-topmost", True)
            self.root.after(400, lambda: self.root.attributes("-topmost", False))
        except Exception:
            pass
        self.root.configure(bg="#191a1f")
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        os.makedirs(OUT, exist_ok=True)
        self.events = queue.Queue()
        self.engine = Engine(self.events)
        self.busy = False
        self.history = []
        self._build_ui()
        self.status("模型加载中…（首次约 30–40 秒）")
        threading.Thread(target=self.engine.load, daemon=True).start()
        self.root.after(100, self._poll)

    # ---------- UI ----------
    def _build_ui(self):
        bg = "#191a1f"; fg = "#e8e6e3"; sub = "#9aa0a6"; accent = "#e58ea6"
        font = ("Microsoft YaHei UI", 10)
        self.root.configure(bg=bg)
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure("Saya.TCombobox", fieldbackground="#26272e", background="#26272e",
                        foreground=fg, arrowcolor=fg, bordercolor="#33343c")
        style.map("Saya.TCombobox", fieldbackground=[("readonly", "#26272e")],
                  foreground=[("readonly", fg)], selectbackground=[("readonly", "#26272e")],
                  selectforeground=[("readonly", fg)])

        top = tk.Frame(self.root, bg=bg); top.pack(fill="x", padx=16, pady=(14, 6))
        self.dot = tk.Label(top, text="●", bg=bg, fg=accent, font=("Microsoft YaHei UI", 11))
        self.dot.pack(side="left")
        self.status_lbl = tk.Label(top, text="", bg=bg, fg=sub, font=font, anchor="w")
        self.status_lbl.pack(side="left", padx=(6, 0))

        refrow = tk.Frame(self.root, bg=bg); refrow.pack(fill="x", padx=16, pady=(0, 6))
        tk.Label(refrow, text="语气参考", bg=bg, fg=sub, font=font).pack(side="left")
        self.ref_var = tk.StringVar()
        # 按 REF_LABEL 顺序排，默认选 ref_soft
        ordered = [k for k in REF_LABEL if k in self.engine.refs]
        ordered += [k for k in self.engine.refs if k not in ordered]
        self.engine.refs = {k: self.engine.refs[k] for k in ordered}
        labels = list(self.engine.refs.values())
        self.ref_box = ttk.Combobox(refrow, textvariable=self.ref_var, values=labels,
                                    state="readonly", width=16, style="Saya.TCombobox", font=font)
        self.ref_box.set(REF_LABEL["ref_soft.wav"])
        self.ref_box.pack(side="left", padx=(8, 0))

        self.txt = tk.Text(self.root, height=4, bg="#23242b", fg=fg, insertbackground=fg,
                           relief="flat", wrap="word", font=("Microsoft YaHei UI", 12),
                           padx=10, pady=8, highlightthickness=1, highlightbackground="#33343c",
                           highlightcolor=accent)
        self.txt.pack(fill="x", padx=16, pady=(2, 6))
        self.txt.bind("<Return>", self._on_enter)
        self.txt.focus_set()

        bar = tk.Frame(self.root, bg=bg); bar.pack(fill="x", padx=16, pady=(0, 8))
        tk.Label(bar, text="Enter 发送 · Shift+Enter 换行", bg=bg, fg="#6b7078", font=("Microsoft YaHei UI", 9)).pack(side="left")
        self.btn = tk.Button(bar, text="说", command=self.submit, bg=accent, fg="#191a1f",
                             activebackground="#f0a8bc", activeforeground="#191a1f",
                             relief="flat", font=("Microsoft YaHei UI", 11, "bold"),
                             padx=26, pady=4, cursor="hand2", state="disabled")
        self.btn.pack(side="right")

        hdr = tk.Frame(self.root, bg=bg); hdr.pack(fill="x", padx=16)
        tk.Label(hdr, text="历史（双击重播）", bg=bg, fg=sub, font=("Microsoft YaHei UI", 9)).pack(side="left")
        open_btn = tk.Label(hdr, text="打开输出目录", bg=bg, fg="#8ab4f8", font=("Microsoft YaHei UI", 9), cursor="hand2")
        open_btn.pack(side="right")
        open_btn.bind("<Button-1>", lambda e: os.startfile(OUT))

        self.lst = tk.Listbox(self.root, bg="#202127", fg=fg, selectbackground="#3a3b45",
                              relief="flat", font=("Microsoft YaHei UI", 10), highlightthickness=0,
                              activestyle="none")
        self.lst.pack(fill="both", expand=True, padx=16, pady=(4, 14))
        self.lst.bind("<Double-Button-1>", self._replay)

    # ---------- helpers ----------
    def status(self, text, color="#9aa0a6"):
        self.status_lbl.configure(text=text, fg=color)

    def _on_enter(self, event):
        if event.state & 0x1:  # Shift+Enter -> newline
            return None
        self.submit()
        return "break"

    def _current_ref(self):
        label = self.ref_var.get()
        for k, v in self.engine.refs.items():
            if v == label:
                return k
        return "ref_soft.wav"

    def submit(self):
        if self.busy or not self.engine.ready:
            return
        text = self.txt.get("1.0", "end").strip()
        if not text:
            return
        self.busy = True
        self.btn.configure(state="disabled", text="…")
        self.status("沙夜正在酝酿…（约 10–15 秒）", "#e58ea6")
        stop_wav()
        ref_name = self._current_ref()
        out_path = os.path.join(OUT, datetime.datetime.now().strftime("%Y%m%d_%H%M%S") + ".wav")
        threading.Thread(target=self.engine.synth, args=(text, ref_name, out_path), daemon=True).start()

    def _replay(self, event):
        sel = self.lst.curselection()
        if not sel:
            return
        _, path = self.history[sel[0]]
        if os.path.exists(path):
            play_wav(path)
            dur = wav_duration(path)
            self.status("正在说…", "#e58ea6")
            self.root.after(int(dur * 1000) + 400, lambda: self.status("就绪", "#9aa0a6") if not self.busy else None)

    def _poll(self):
        try:
            while True:
                ev = self.events.get_nowait()
                kind = ev[0]
                if kind == "ready":
                    self.status("就绪，输入一句话吧", "#8fd694")
                    self.btn.configure(state="normal")
                    if self.selftest:
                        self.txt.insert("1.0", self.selftest)
                        log("selftest submit: " + self.selftest)
                        self.submit()
                elif kind == "done":
                    _, text, path = ev
                    self.history.insert(0, (text, path))
                    self.lst.insert(0, f"  {text}")
                    self.txt.delete("1.0", "end")
                    self.busy = False
                    self.btn.configure(state="normal", text="说")
                    play_wav(path)
                    dur = wav_duration(path)
                    self.status(f"正在说…（{dur:.1f} 秒）", "#e58ea6")
                    self.root.after(int(dur * 1000) + 400, self._after_speak)
                    if self.selftest:
                        log(f"selftest done: dur={dur:.2f}s history={len(self.history)}")
                        self.root.after(int(dur * 1000) + 800, self.on_close)
                elif kind == "error":
                    self.busy = False
                    self.btn.configure(state="normal", text="说")
                    self.status(ev[1], "#f28b82")
                    if self.selftest:
                        log("selftest error: " + ev[1])
                        self.root.after(500, self.on_close)
        except queue.Empty:
            pass
        self.root.after(100, self._poll)

    def _after_speak(self):
        if not self.busy:
            self.status("就绪，输入一句话吧", "#8fd694")

    def on_close(self):
        try:
            stop_wav()
        except Exception:
            pass
        self.root.destroy()

    def run(self):
        self.root.mainloop()

if __name__ == "__main__":
    # 单实例锁：模型占 7GB+ 内存，开两个会炸
    import socket
    _lock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        _lock.bind(("127.0.0.1", 53921))
    except OSError:
        try:
            r = tk.Tk(); r.withdraw()
            from tkinter import messagebox
            messagebox.showinfo("沙夜语音", "沙夜语音已经在运行了，看看任务栏。")
            r.destroy()
        except Exception:
            pass
        sys.exit(0)

    selftest = None
    if "--selftest" in sys.argv:
        i = sys.argv.index("--selftest")
        selftest = sys.argv[i + 1] if len(sys.argv) > i + 1 else "晚上好，今天也辛苦了。"
    log("window start" + (" (selftest)" if selftest else ""))
    App(selftest).run()
    log("window closed")
