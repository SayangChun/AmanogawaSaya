# daily-stories · 沙夜日常故事

围绕 **天之川沙夜**（PULLTOP《仰望夜空的星辰》/ *A Sky Full of Stars*）写的日常向短篇合集与写作工作台。

默认写**原作世界观的日常**（早乙女便利店、送饭与关东煮、静泉女子的“漫画社团”、秘密天文台、三人组、成年教师时期），不是通用星空女神同人，也不把桌宠里的台词风格直接当成沙夜本人的性格。

## 目录

```
daily-stories/
├── README.md                      本说明
├── character-guide.md             角色档案：经历锚点、关系、称呼、时间线、与桌宠二设的区别
├── voice-and-style.md             口吻与文风指南：真实台词统计、节奏、反 OOC 红线、正误对照
├── ideas.md                       36 个具体日常选题钩子（带物件与性格落点）
├── templates/
│   └── story-template.md          新故事模板
├── stories/
│   ├── README.md                  作品索引与校准状态
│   ├── 001-梅干饭团与保温桶.md
│   ├── 002-远古邪恶之眼禁止外传.md
│   ├── 003-冬季的天鹅座β.md
│   └── 004-观测手账-晴有时云.md
├── tools/
│   └── export_saya_lines.py       从故事提取沙夜台词 → IndexTTS-2.5 的 jobs.json（纯本地、零 API）
└── tests/
    └── test_export_saya_lines.py  导出脚本单元测试
```

## 怎么写 / 怎么让我接着写

1. 先翻 [`character-guide.md`](character-guide.md) 和 [`voice-and-style.md`](voice-and-style.md)。里面的人设与口吻不是凭印象写的，而是对照本机 Steam 版游戏解出的官方简中语料核对过的。
2. 新故事复制 [`templates/story-template.md`](templates/story-template.md)，放进 `stories/` 按 `编号-标题.md` 命名（三位编号递增），并在 [`stories/README.md`](stories/README.md) 登记一行。
3. 写完后重点自检：
   - 沙夜有没有被写成只会温柔点头的“贤妻背景板”？（她还有小别扭、占有欲、笨拙、冷幽默）
   - 有没有让她骂「笨蛋」、自称桌宠、喊晓斗「学长」？
   - 食物与手艺有没有夸大？（高中时期关东煮/便当主力是妈妈，沙夜在学做菜、帮忙做）
4. 也可以直接给我一个**场景 + 时间线 + 你想看的性格侧面**（例如：「高一冬夜，刚重归于好还没交往，写她在便利店给晓斗补围巾」），我会按这套档案写，并说明哪里做了取舍。

## 作品定位与校准

`stories/` 里的 `001`–`004` 是**开篇试写稿**，用来校准两种口味：

- **沙夜日常感的浓淡**：多一点天文与社团，还是多一点吃饭与拌嘴？
- **关系甜度**：偏原作共通线的含蓄克制、刚互明心意的黏糊，还是成年后的安稳？

试写稿不是定稿。哪句不像她，直接指出来改人设档案或单篇台词，比盲目堆篇数更有用。

## 让沙夜把故事里的台词读出来（可选，本地离线）

项目里已有 `voice-clone/`（IndexTTS-2.5，纯 CPU 本地合成，**不花任何 API 费用**）。本子项目不改它的代码，只提供一个小脚本把故事里的沙夜台词导出成它认识的 `jobs.json`：

```bash
# 在仓库根目录执行：默认自动识别高置信度的沙夜台词，按参考语气分组
python daily-stories/tools/export_saya_lines.py daily-stories/stories/001-梅干饭团与保温桶.md

# 推荐方式：只导出用 <!-- saya --> 或 <!-- saya: playful --> 显式标注过的段落，最准
python daily-stories/tools/export_saya_lines.py daily-stories/stories/001-梅干饭团与保温桶.md --mode annotated --out daily-stories/out/001

# 先预览会提取哪些句子、哪些有风险，不写文件
python daily-stories/tools/export_saya_lines.py daily-stories/stories/001-梅干饭团与保温桶.md --dry-run
```

导出结果位于 `daily-stories/out/<篇目>/<参考音色>/jobs.json`（已被根目录 `.gitignore` 的 `out/` 规则忽略），详细的跳过原因与风险提示汇总在同级 `report.json`。脚本结束时会打印对应的合成命令（第三个参数必须带上，否则会默认全用 `ref_soft`），形如：

```bash
E:/tools/index-tts/.venv/Scripts/python.exe voice-clone/indextts_batch.py \
  daily-stories/out/001/ref_soft/jobs.json \
  daily-stories/out/001/ref_soft/wav \
  voice-clone/voice-src/refs/ref_soft.wav
```

**改台词重跑的小机制**：任务 `key` 里带有「清洗后文本 + 参考音」的短哈希——改过的句子会自动换新 `key` 重新合成，没改过的句子保持原 `key` 直接命中已有 `wav` 缓存，不会被错播成旧录音。旧的无用 `wav` 定期手动删掉即可。

注意 IndexTTS 是跨语种克隆（日语参考音 + 中文文本），实测经验见 [`../voice-clone/README.md`](../voice-clone/README.md)：

- 极短句（如「哼！」「嗯。」）容易念糊，脚本默认跳过并提示，`--include-short` 可强制导出；
- 「看看星星」这类叠词容易糊，建议正文或配音时改成「看星星」，脚本会标警告；
- 参考音色可选 `soft`（温柔，默认）、`playful`（俏皮/小老婆）、`warm`（温暖日常）、`wistful`（惆怅/轻声）、`friendly`（自然友好）、`gentle`（成年教师温柔讲述）等，对应 `voice-clone/voice-src/refs/` 下的参考音（私有素材，不进仓库）。

## 测试

```bash
python daily-stories/tests/test_export_saya_lines.py
# 或在仓库根目录
npm run test:stories
```

## 声明

本子项目为非商业个人向同人创作。角色与原作世界观版权归 PULLTOP 及相关权利方所有。仓库内只放原创故事与自建设定整理，**不放解包的游戏剧本原文、语音或图片素材**；引用原作设定仅作创作参考。
