# AmanogawaSaya · 天之川沙夜

围绕《A Sky Full of Stars》角色**天之川沙夜**的两个独立子项目，一个子项目一个文件夹。

```
AmanogawaSaya/
├── desktop-pet/    桌宠：Electron 桌面伴侣（帧动画 / 情绪 / 记忆 / 离线对话 / 桌面物理）
└── voice-clone/    声音克隆：沙夜中文语音独立合成工具（IndexTTS-2.5，独立小窗）
```

两个子项目互不依赖：`voice-clone` 不会改动桌宠的悬浮窗代码，桌宠也不依赖语音环境。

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

## 仓库说明

- Git 仓库根目录即本目录；两个子项目同属一个仓库。
- `.workbuddy-ai/` 为工作区私有记忆与中间产物，不进版本库。
