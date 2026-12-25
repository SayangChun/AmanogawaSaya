#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从沙夜日常故事（Markdown）提取她的台词，导出给 voice-clone/indextts_batch.py 配音。

纯 Python 标准库、完全离线、不调用任何云端 API。
兼容约定：
- 正文里的 `“……”` 只用于说出口的话（拟声词/引用词请用 `「」` 或不加引号）。
- 在一整段台词正上方写 `<!-- saya -->` 可精确指定「这段话是沙夜说的」；
  写 `<!-- saya: playful -->`（或 `ref_playful.wav` 等）可指定参考音色；
  写 `<!-- skip -->` 可让某一段不被任何模式提取。
- 忽略标题、引用块（元信息）、分隔线，以及 `## 写作备忘` 之后的全部内容。

用法示例：
    python daily-stories/tools/export_saya_lines.py daily-stories/stories/001-梅干饭团与保温桶.md
    python daily-stories/tools/export_saya_lines.py <file.md> --mode annotated --dry-run
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

SUBPROJECT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TTS_SCRIPT = REPO_ROOT / "voice-clone" / "indextts_batch.py"
DEFAULT_REFS_DIR = REPO_ROOT / "voice-clone" / "voice-src" / "refs"
DEFAULT_INDEX_PYTHON = Path(r"E:/tools/index-tts/.venv/Scripts/python.exe")

# 已知的参考音色（短名 -> refs 目录下的文件名）
KNOWN_REF_ALIASES = {
    "friendly": "ref_friendly.wav",
    "gentle": "ref_gentle.wav",
    "calm_teach": "ref_calm_teach.wav",
    "warm": "ref_warm.wav",
    "playful": "ref_playful.wav",
    "calm_teach2": "ref_calm_teach2.wav",
    "soft": "ref_soft.wav",
    "wistful": "ref_wistful.wav",
}
DEFAULT_REF = "ref_soft.wav"

# 说话人名字 -> 内部代号（只把 saya 作为提取目标）
SPEAKER_NAMES = [
    ("saya", ("沙夜",)),
    ("akito", ("晓斗",)),
    ("hikari", ("小光",)),
    ("manager", ("店长",)),
    ("takeichi", ("小武", "武一")),
    ("miharu", ("美晴老师", "美晴")),
    ("orihime", ("白鸟", "织姬")),
    ("korona", ("来露娜",)),
    ("student", ("早坂同学", "早坂", "小女孩", "孩子")),
]
SPEECH_VERBS = (
    "低声说", "轻声说", "小声说", "慢慢说", "开口说", "接着说", "继续说",
    "说", "问", "答", "道", "开口", "回答", "嘀咕", "嘟囔", "喊", "叫",
    "纠正", "解释", "打断", "抱怨", "补充", "接话", "应声", "应道",
)
VERB_PATTERN = "(?:" + "|".join(SPEECH_VERBS) + ")"
MENTION_HINT_RE = re.compile(r"(换成|写成|提到|意思是|意思|牌子|标签|字样|叫作|叫做|写着)")

DIRECTIVE_RE = re.compile(r"^\s*<!--\s*(saya|skip)(?:\s*:\s*([A-Za-z0-9_.\-]+))?\s*-->\s*$")
QUOTE_RE = re.compile(r"“([^”]+)”")
RUBY_RE = re.compile(r"\{([^{}:]+):[^{}]*\}")
STAGE_PAREN_RE = re.compile(r"（[^（）]*）|\([^()]*\)")
REDUP_VERB_RE = re.compile(r"(看看|听听|闻闻|摸摸|尝尝|试试)(?=[\u4e00-\u9fff])")


@dataclass
class Job:
    key: str
    text: str
    ref: str
    source_file: str
    line_no: int
    warnings: list[str] = field(default_factory=list)


@dataclass
class SkippedLine:
    source_file: str
    line_no: int
    text: str
    reason: str


def resolve_ref_name(token: str | None) -> str:
    """把 short alias / ref_xxx / ref_xxx.wav 统一解析成 ref_xxx.wav。"""
    if not token:
        return DEFAULT_REF
    t = token.strip()
    if t in KNOWN_REF_ALIASES:
        return KNOWN_REF_ALIASES[t]
    if t.endswith(".wav"):
        return t
    if not t.startswith("ref_"):
        t = "ref_" + t
    return t + ".wav"


def iter_markdown_blocks(text: str):
    """产出 (directive_kind, directive_arg, paragraph_text, start_line_no)。

    directive 作用在紧跟着它的下一个非空段落上。
    忽略标题、引用块、分隔线、表格，以及「## 写作备忘」之后的全部内容。
    """
    lines = text.splitlines()
    pending_dir: tuple[str, str | None] | None = None
    buf: list[str] = []
    start_line = 0
    in_memo = False

    def flush():
        nonlocal buf, start_line, pending_dir
        if not buf:
            return None
        para = "\n".join(buf).strip()
        item = (
            pending_dir[0] if pending_dir else None,
            pending_dir[1] if pending_dir else None,
            para,
            start_line,
        )
        buf = []
        start_line = 0
        pending_dir = None
        return item

    for idx, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if re.match(r"^##+\s*写作备忘", stripped):
            block = flush()
            if block:
                yield block
            in_memo = True
            continue
        if in_memo:
            continue

        m = DIRECTIVE_RE.match(stripped)
        if m:
            block = flush()
            if block:
                yield block
            pending_dir = (m.group(1), m.group(2))
            continue

        if not stripped:
            block = flush()
            if block:
                yield block
            continue

        # 非正文行不进入段落，也不消耗 pending directive（例如注释后隔了标题行也不该把正文抢走）
        if (
            stripped.startswith("#")
            or stripped.startswith(">")
            or stripped in ("---", "***", "___")
            or stripped.startswith("|")
        ):
            block = flush()
            if block:
                yield block
            continue

        if not buf:
            start_line = idx
        buf.append(stripped)

    block = flush()
    if block:
        yield block


def detect_speaker_in_segment(segment: str, where: str) -> str | None:
    """在非引号片段里找明确的说话人信号（锚定紧邻引号的一侧，避开‘沙夜反应’‘偷换成了“…”’这类误判）。"""
    seg = segment.strip()
    if not seg or MENTION_HINT_RE.search(seg[-18:]):
        return None

    for who, names in SPEAKER_NAMES:
        for name in names:
            if where == "before":
                tail = seg[-24:]
                # ① 紧贴引号末尾的说话动词/冒号：「沙夜低声说：」「沙夜刚要说」
                if re.search(re.escape(name) + r"[^。！？!?]{0,16}?" + VERB_PATTERN + r"\s*[:：，,]?\s*$", tail):
                    return who
                # ② 紧贴引号且紧跟具体开口动作再接冒号：「沙夜抬起头：」；排除「放到沙夜面前：」这类宾语位置
                if re.search(
                    r"(?:^|[\s。！？，,])" + re.escape(name)
                    + r"(?:抬起头|低下头|抬起头来看着他|想了想|点点头|摇了摇头|点头|摇头|转身|停下|开口|笑了笑|笑了一声)\s*[:：]\s*$",
                    seg[-30:],
                ):
                    return who
            else:  # after
                # 必须紧跟在该引号后面（忽略引号与名字之间的标点）：「”沙夜说，“」「”沙夜低头…」
                m_head = re.match(r"^[\s，,。：:]*(.{0,24})", seg)
                tail = m_head.group(1) if m_head else ""
                if re.match(re.escape(name) + r"\s*" + VERB_PATTERN, tail):
                    return who
                if re.match(re.escape(name) + r"(?:把|将|从|抬|低|转|点|摇|停|站|坐|笑|叹)", tail):
                    return who
    return None


def is_explicit_saya_quote(para: str, quote_index: int) -> bool:
    """对非标注段落做保守判断：只在该引号前后紧邻片段明确指向沙夜时才认。"""
    tokens = re.split(r"“[^”]+”", para)
    # tokens 长度 = 引号数 + 1；第 i 个引号位于 tokens[i] 与 tokens[i+1] 之间
    before = tokens[quote_index]
    after = tokens[quote_index + 1] if quote_index + 1 < len(tokens) else ""

    b_who = detect_speaker_in_segment(before, "before")
    if b_who is not None:
        return b_who == "saya"

    a_who = detect_speaker_in_segment(after, "after")
    if a_who is not None:
        return a_who == "saya"

    # 纯引号独立成段且没有任何紧邻说话人标签时，保守不认领，交给显式 <!-- saya --> 注释。
    return False


def clean_tts_text(raw: str) -> tuple[str, list[str]]:
    """清洗单条引号台词，返回 (清洗后的文本, 提示列表)。"""
    notes: list[str] = []
    s = raw.strip()

    # 去 ruby 标记 {汉字:假名} -> 汉字
    s = RUBY_RE.sub(r"\1", s)

    # 去掉括号里的舞台提示（配音不该念出来）
    parens = STAGE_PAREN_RE.findall(s)
    if parens:
        notes.append(f"已剔除括号内舞台提示 {parens}，请确认不含必须保留的正文")
        s = STAGE_PAREN_RE.sub("", s)

    # 英文点省略号转中文省略号；1 个或多个连续省略号字符统一压成标准中文省略号「……」（2 个字符）
    s = re.sub(r"\.{3,}", "……", s)
    s = re.sub(r"…+", "……", s)
    # 「。……」双重停顿交给 TTS 容易顿得太碎，统一成省略号收尾
    s = re.sub(r"。+……", "……", s)

    # 去掉台词内部残留的引号符号（外层“”已在正则中剥离）
    s = s.replace("“", "").replace("”", "")
    s = re.sub(r"\s+", "", s)
    return s, notes


def split_long_text(text: str, max_chars: int) -> list[str]:
    """当可见字数超过 max_chars 时，优先按句末标点（。！？）切成多段配音。

    只在段内可见字数超限时切；单句本身超限则保留原句并交给警告提示，绝不硬切词。
    """
    visible = lambda s: len(re.findall(r"[\u4e00-\u9fffA-Za-z0-9]", s))
    if visible(text) <= max_chars:
        return [text]
    pieces = [p for p in re.split(r"(?<=[。！？!?])", text) if p]
    if len(pieces) <= 1:
        return [text]
    chunks: list[str] = []
    cur = ""
    for p in pieces:
        if cur and visible(cur + p) > max_chars:
            chunks.append(cur)
            cur = p
        else:
            cur += p
    if cur:
        chunks.append(cur)
    return chunks


def extract_jobs_from_text(
    md_text: str,
    *,
    source_name: str = "story.md",
    id_prefix: str = "001",
    mode: str = "auto",
    include_short: bool = False,
    min_chars: int = 3,
    max_chars: int = 70,
) -> tuple[list[Job], list[SkippedLine]]:
    jobs: list[Job] = []
    skipped: list[SkippedLine] = []
    used_keys: set[str] = set()

    for directive, arg, para, line_no in iter_markdown_blocks(md_text):
        if directive == "skip":
            continue
        matches = list(QUOTE_RE.finditer(para))
        if not matches:
            continue

        for qi, m in enumerate(matches):
            raw_line = m.group(1)
            if directive == "saya":
                selected = True
                ref = resolve_ref_name(arg)
            elif mode == "annotated":
                selected = False
                ref = DEFAULT_REF
            else:  # mode == "auto"
                selected = is_explicit_saya_quote(para, qi)
                ref = resolve_ref_name(None)

            if not selected:
                continue

            cleaned, notes = clean_tts_text(raw_line)
            visible_count = len(re.findall(r"[\u4e00-\u9fffA-Za-z0-9]", cleaned))
            if visible_count == 0:
                skipped.append(SkippedLine(source_name, line_no, raw_line, "纯省略号/标点，无需配音"))
                continue
            if visible_count < min_chars and not include_short:
                skipped.append(
                    SkippedLine(
                        source_name, line_no, cleaned,
                        f"可见字数 {visible_count} < {min_chars}（极短句易念糊，可用 --include-short 强制导出）",
                    )
                )
                continue

            parts = split_long_text(cleaned, max_chars)
            for part in parts:
                # key 带文本+参考音哈希：改词自动换 key（不会误播同名旧 wav），未改的词保持 key 复用合成缓存
                base_key = f"{id_prefix}_{hashlib.md5((ref + '|' + part).encode('utf-8')).hexdigest()[:8]}"
                key = base_key
                dup = 2
                while key in used_keys:
                    key = f"{base_key}_{dup}"
                    dup += 1
                used_keys.add(key)

                warns = list(notes)
                pv = len(re.findall(r"[\u4e00-\u9fffA-Za-z0-9]", part))
                if pv < min_chars:
                    warns.append(f"极短句（{pv}字），IndexTTS 可能念糊，建议与相邻短句合并后重试")
                if pv > max_chars:
                    warns.append(f"单句超长（{pv}字 > {max_chars}字），难以按句末标点切开，注意气息/漏字")
                redups = sorted(set(REDUP_VERB_RE.findall(part)))
                for rw in redups:
                    warns.append(f"连续叠词「{rw}」易念糊（例如‘看看星星’建议改成‘看星星’）")
                jobs.append(
                    Job(
                        key=key,
                        text=part,
                        ref=ref,
                        source_file=source_name,
                        line_no=line_no,
                        warnings=warns,
                    )
                )
    return jobs, skipped


def id_prefix_for(path: Path, fallback_index: int) -> str:
    m = re.match(r"(\d+)", path.stem)
    if m:
        return m.group(1)
    # 无数字编号时用安全 ASCII 前缀
    ascii_slug = re.sub(r"[^A-Za-z0-9]+", "-", path.stem).strip("-")
    return ascii_slug[:16] if ascii_slug else f"s{fallback_index:02d}"


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="从沙夜日常故事提取沙夜台词，按参考音色分组导出 IndexTTS-2.5 的 jobs.json（纯本地离线）"
    )
    p.add_argument("files", nargs="+", help="故事 Markdown 文件路径（可多个）")
    p.add_argument("--mode", choices=["auto", "annotated"], default="auto",
                   help="annotated：只导出 <!-- saya --> 标注段（最准）；auto：额外识别紧邻‘沙夜说/沙夜低声…’等高置信度台词（默认）")
    p.add_argument("--out", default=None,
                   help="输出根目录。单文件默认 daily-stories/out/<篇目>；多文件默认 daily-stories/out/batch")
    p.add_argument("--include-short", action="store_true",
                   help=f"允许导出可见字数少于 min-chars 的非纯标点短句（仍默认 min-chars=3）")
    p.add_argument("--min-chars", type=int, default=3, help="非纯标点台词的最少可见字数（默认 3）")
    p.add_argument("--max-chars", type=int, default=70,
                   help="单条任务最大可见字数，超过时按句末标点自动拆成多条（默认 70；--max-chars 0 表示不拆）")
    p.add_argument("--dry-run", action="store_true", help="只打印提取结果与警告，不创建或写入任何文件")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    paths = [Path(f).resolve() for f in args.files]
    missing = [str(p) for p in paths if not p.is_file()]
    if missing:
        for m in missing:
            print(f"错误：找不到文件 {m}", file=sys.stderr)
        return 2

    max_chars = args.max_chars if args.max_chars > 0 else 10**9
    groups: dict[str, list[Job]] = {}
    all_skipped: list[SkippedLine] = []

    for i, path in enumerate(paths):
        text = path.read_text(encoding="utf-8")
        jobs, skipped = extract_jobs_from_text(
            text,
            source_name=path.name,
            id_prefix=id_prefix_for(path, i + 1),
            mode=args.mode,
            include_short=args.include_short,
            min_chars=max(1, args.min_chars),
            max_chars=max_chars,
        )
        for j in jobs:
            groups.setdefault(j.ref, []).append(j)
        all_skipped.extend(skipped)

    # 单文件默认输出到 daily-stories/out/<stem>，多文件默认到 daily-stories/out/batch
    if args.out:
        out_root = Path(args.out).resolve()
    elif len(paths) == 1:
        out_root = SUBPROJECT_DIR / "out" / paths[0].stem
    else:
        out_root = SUBPROJECT_DIR / "out" / "batch"

    total_jobs = sum(len(v) for v in groups.values())
    print(f"模式：{args.mode} | 文件数：{len(paths)} | 导出任务：{total_jobs} 条 | 跳过：{len(all_skipped)} 条")
    print(f"输出目录：{out_root}{'（dry-run，未写盘）' if args.dry_run else ''}")

    for ref in sorted(groups):
        ref_jobs = groups[ref]
        ref_stem = ref[:-4] if ref.endswith(".wav") else ref
        ref_file = DEFAULT_REFS_DIR / ref
        ref_hint = str(ref_file) if ref_file.exists() else f"{ref_file}（警告：本机未找到该参考音！）"
        print(f"\n[{ref}] 共 {len(ref_jobs)} 条 -> 参考音 {ref_hint}")
        for j in ref_jobs:
            flag = " ⚠" if j.warnings else ""
            print(f"  {j.key}{flag}: {j.text}")
            for w in j.warnings:
                print(f"      - {w}")

        if not args.dry_run:
            group_dir = out_root / ref_stem
            group_dir.mkdir(parents=True, exist_ok=True)
            payload = [{"key": j.key, "text": j.text} for j in ref_jobs]
            (group_dir / "jobs.json").write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )

    if all_skipped:
        print("\n跳过的台词（供核对，未进 jobs.json）：")
        for s in all_skipped:
            print(f"  [{s.source_file}:{s.line_no}] {s.text} -> {s.reason}")

    if not args.dry_run:
        out_root.mkdir(parents=True, exist_ok=True)
        report = {
            "mode": args.mode,
            "files": [str(p) for p in paths],
            "total_jobs": total_jobs,
            "refs": {
                ref: {
                    "jobs": [j.key for j in groups[ref]],
                    "warnings": {j.key: j.warnings for j in groups[ref] if j.warnings},
                }
                for ref in sorted(groups)
            },
            "skipped": [
                {"file": s.source_file, "line": s.line_no, "text": s.text, "reason": s.reason}
                for s in all_skipped
            ],
        }
        (out_root / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

        py = str(DEFAULT_INDEX_PYTHON) if DEFAULT_INDEX_PYTHON.exists() else sys.executable
        tts_script = str(DEFAULT_TTS_SCRIPT)
        print("\n合成命令（本地 CPU 推理，按组逐个运行；不联网、零 API 费用）：")
        for ref in sorted(groups):
            ref_stem = ref[:-4]
            gdir = out_root / ref_stem
            ref_file = DEFAULT_REFS_DIR / ref
            cmd = (
                f'"{py}" "{tts_script}" '
                f'"{gdir / "jobs.json"}" "{gdir / "wav"}" "{ref_file}"'
            )
            print(f"  {cmd}")
        print(f"\n提示：任务 key 含文本与参考音的哈希——改过的句子会自动换新 key 重新合成，没改过的句子保持原 key 命中缓存。旧的废弃 wav 可定期手动清理。详细警告见 {out_root / 'report.json'}。")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
