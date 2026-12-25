# AmanogawaSaya · 天之川沙夜

围绕《仰望夜空的星辰》（*A Sky Full of Stars*）角色**天之川沙夜**的三个独立子项目，一个子项目一个文件夹。

```
AmanogawaSaya/
├── desktop-pet/      桌宠：Electron 桌面伴侣（帧动画 / 情绪 / 记忆 / 离线对话 / 桌面物理）
├── voice-clone/      声音克隆：沙夜中文语音独立合成工具（IndexTTS-2.5，独立小窗）
└── daily-stories/    日常故事：贴合原作性格的沙夜短篇、角色/口吻档案与台词配音导出工具
```

三个子项目互不依赖：`voice-clone` 不改动桌宠的悬浮窗代码，桌宠不依赖语音环境；`daily-stories` 只存放故事与独立工具脚本，可选地把台词导出给 `voice-clone` 配音，但不修改另外两个子项目的文件。

## desktop-pet · 桌宠

- 入口：`desktop-pet/启动沙夜.bat`，或 `cd desktop-pet && npm install && npm start`
- 测试：`cd desktop-pet && npm test`（或根目录 `npm test`）
- 详细说明见 [`desktop-pet/README.md`](desktop-pet/README.md)

## voice-clone · 声音克隆

- 入口：`voice-clone/启动沙夜语音.bat`（双击后输入一句中文，沙夜音色直接念出来）
- 详细说明见 [`voice-clone/README.md`](voice-clone/README.md)
- 参考音频与解包语音库在 `voice-clone/voice-src/`（私有素材，已 gitignore，勿提交勿外传）
- 大模型环境仍在 `E:/tools/`（体积大、含 venv 绝对路径，不随仓库移动）：
  - IndexTTS-2.5：`E:/tools/index-tts`（`.venv` + `checkpoints`）
  - 早期 Seed-VC 方案：`E:/tools/seed-vc`、`E:/tools/seedvc-env`
  - 早期 GPT-SoVITS 方案：`E:/tools/GPT-SoVITS-v5-20261006`

## daily-stories · 沙夜日常故事

- 目录：`daily-stories/`，详细说明见 [`daily-stories/README.md`](daily-stories/README.md)
- 人设与口吻档案：`daily-stories/character-guide.md`（基于本机 Steam 版官方简中语料核实，区分原作与桌宠二设）、`daily-stories/voice-and-style.md`（真实句长/省略号/称呼统计与反 OOC 红线）
- 故事正文：`daily-stories/stories/`（`001`–`004` 为开篇试写稿，含便利店送饭、秘密天文台、成年教师观测会与观测手账体）
- 把故事里的沙夜台词导出给本地 IndexTTS-2.5 配音（离线零 API 费用，不改动 `voice-clone`）：
  - `python daily-stories/tools/export_saya_lines.py <故事.md> --mode annotated`
- 测试：`python daily-stories/tests/test_export_saya_lines.py`（或根目录 `npm run test:stories`）

## 仓库说明

- Git 仓库根目录即本目录；各子项目同属一个仓库（公开仓库，私有语音/剧本素材勿提交）。
- `.workbuddy-ai/` 为工作区私有记忆与中间产物，不进版本库。
