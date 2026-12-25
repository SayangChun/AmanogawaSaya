# 沙夜中文语音 · 独立合成工具

独立于桌宠（不碰悬浮窗代码）。两段式管线：

```
文字 → Edge TTS（zh-CN-XiaoyiNeural，自然中文语气）→ Seed-VC v2 音色转换（ref_soft.wav = 沙夜）→ wav
```

## 环境

- Seed-VC 仓库：`E:/tools/seed-vc`（已打补丁：CPU 上 dtype 用 float32；模型缓存在 `checkpoints/` 与 HF cache）
- Python 环境：`E:/tools/seedvc-env`（Python 3.10 + torch 2.7.1+cpu + torchvision 0.22.1 + edge-tts）
- 参考音频：`E:/project/AmanogawaSaya/voice-clone/voice-src/refs/ref_soft.wav`

## 用法

```bash
# 单句
env PATH="/e/tools/GPT-SoVITS-v5-20261006/runtime:$PATH" \
    http_proxy=http://127.0.0.1:7890 https_proxy=http://127.0.0.1:7890 \
  E:/tools/seedvc-env/Scripts/python.exe E:/project/AmanogawaSaya/voice-clone/saya_say.py \
  --text "晚上好呀，今天也辛苦了呢。" --out E:/tmp/out.wav

# 批量（模型只加载一次，约 20-30s/句）
E:/tools/seedvc-env/Scripts/python.exe E:/project/AmanogawaSaya/voice-clone/saya_batch.py <jobs.json> <outdir> [voice] [ref] [steps] [intel] [sim]

# 音色相似度（CAM++，同说话人基线约 0.72-0.77）
E:/tools/seedvc-env/Scripts/python.exe E:/project/AmanogawaSaya/voice-clone/simcheck.py <任一wav> <对比目录>
```

- `PATH` 里的 ffmpeg 是 Seed-VC 流式分支用 pydub 编 mp3 时需要的；代理是 Edge TTS 联网需要的。
- 默认 25 步（10 步会明显含糊）。约 20-25s/句（纯 CPU）。

## 实测经验

- 25 步才稳；10 步「笨蛋」「要不要」这类会念糊。
- 叠字/绕口短语容易糊（「看看星星」不行 → 改成「看星星」就好）。ASR 回验可发现。
- 输出 22.05kHz，峰值归一化到 0.95。

## 2026-12-16 傍晚更新：IndexTTS-2.5（当前推荐，替代 Seed-VC）

用户反馈 Seed-VC 版「有点机械、想更像沙夜更真实」。调 Seed-VC 参数（步数 40 / 相似度 1.0 / 长参考 / style 迁移 / 换 Edge 声线）CAM++ 相似度都卡在 0.74 左右 → 瓶颈在 Seed-VC 22k 转换架构。
改用 **IndexTTS-2.5**（B 站开源，2026-08 版，多语种零样本 TTS，音色-情感解耦）：
单段式，直接「沙夜日语参考音频 + 中文文本」→ 自然普通话 + 沙夜音色，不再需要 Edge TTS。

- 仓库：`E:/tools/index-tts`（`uv sync`，Python 3.11，torch 2.8.0+cu128 跑 CPU）
- 权重：`E:/tools/index-tts/checkpoints`（IndexTeam/IndexTTS-2.5，5.2GB）
- 脚本：`E:/project/AmanogawaSaya/voice-clone/indextts_batch.py <jobs.json> <outdir> [ref.wav] [lang]`
- 实测：约 20-36s/句 + 模型加载 18s；CAM++ 相似度 0.68-0.84（均值 ~0.77，Seed-VC 为 0.74）；ASR 回验 10/10
- 坑：极短句「哼，笨蛋。」会被念糊（「嗯,便带」），改「哼，你才是笨蛋。」正常
- 样音：`voice-clone/voice-src/demo_indextts/`

## 独立小窗：沙夜语音（输入一句 → 直接说出来）

双击 `E:/project/AmanogawaSaya/voice-clone/启动沙夜语音.bat`（或创建快捷方式放到桌面）。
它用 `pythonw.exe` 无控制台启动 `saya_window.py`（tkinter 深色小窗 + winsound 播放）。

- 界面：顶部状态（模型加载中 / 就绪 / 沙夜正在酝酿… / 正在说…）、语气参考下拉（8 个参考，默认「温柔」= ref_soft）、输入框（Enter 发送，Shift+Enter 换行）、「说」按钮、历史列表（双击重播）、「打开输出目录」。
- 流程：启动时后台加载 IndexTTS-2.5（热缓存约 30s，冷启动约 100s，内存 ~7.4GB）→ 就绪后可输入 → 每句约 25–40s（CPU）→ 合成完自动播放，wav 存到 `E:/project/AmanogawaSaya/voice-clone/out/YYYYMMDD_HHMMSS.wav`。
- 自检：`python.exe saya_window.py --selftest "测试文本"` 会在就绪后自动提交、播完自动关闭，结果写 `window.log`（2026-12-16 已验证：就绪 29s、合成 32.5s、历史 1 条、正常退出）。
- 单实例：端口 53921 已被占用时只弹提示不重复启动（两个进程各吃 7GB 会爆内存）。
- 日志：`E:/project/AmanogawaSaya/voice-clone/window.log`。等模型加载期间按钮是灰的，属正常。

## 2026-12-16 晚：小窗加速（约 2 倍）

本机配置：Ryzen 7 7840H（8C16T，Zen4 支持 AVX512-BF16）、32GB 内存、核显 780M（无 CUDA）。
原版 25 步 fp32 在窗口里首句要 30s+，现在小窗默认改成：

- `torch.set_num_threads(12)`（8 核 16 线程；实测 12 最好，16 反而慢一点）
- 扩散步数 25 → **16**（`INDEXTTS_DIFFUSION_STEPS=16`）
- GPT 与 CFM（s2mel 扩散）用 **bf16 autocast**（`INDEXTTS_BF16_ALL=1` + `tts.dtype = torch.bfloat16`）
- **BigVGAN 保持 fp32**（bf16 声码器更慢且音色相似度掉到 0.725；保持 fp32 是 0.770）
- 加载完成后先用「嗯。」预热一次（付掉冷启动 + 缓存 ref_soft 条件），再报「就绪」

对 `E:/tools/index-tts/indextts/infer_v2_5.py` 的改动只有三处、都由环境变量控制，
不设时行为与上游完全一致（25 步、cfg 0.7、无 bf16）：
`diffusion_steps` 读 `INDEXTTS_DIFFUSION_STEPS`、`inference_cfg_rate` 读 `INDEXTTS_CFG_RATE`、
s2mel 的 autocast dtype 读 `INDEXTTS_BF16_ALL`；并把 BigVGAN 调用移到该 autocast 块之外。

实测（安静机器，同一句「要不要休息一下？我去给你泡杯茶。」，12 线程 + GPT bf16）：

| 配置 | 端到端 |
|---|---|
| fp32 / 25 步（原版） | ~19–23s |
| fp32 / 16 步 | ~15–18s |
| CFM bf16 / 16 步（现用） | ~12–13s |
| CFM bf16 / 12 步 | ~11–14s（质量无显著差别，留作备用） |

质量回验（10 条测试句）：
- Whisper ASR：16 步与 12 步均 10/10 正确（与原版一致）
- CAM++ 音色相似度（对 ref_soft）：原版 25 步 0.754；GPT bf16 16 步 0.785；GPT+CFM bf16、BigVGAN fp32、16 步 **0.770**；CFM+BigVGAN 都 bf16 只有 0.725（已弃用该组合）
- 机器忙/省电模式时单句会涨到 16–19s，属正常波动；没有 CUDA 就只能到这了
