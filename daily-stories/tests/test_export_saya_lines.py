#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""export_saya_lines.py 的单元测试（纯标准库 unittest）。"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SUBPROJECT_DIR = TESTS_DIR.parent
REPO_ROOT = SUBPROJECT_DIR.parent
sys.path.insert(0, str(SUBPROJECT_DIR / "tools"))

import export_saya_lines as exp  # noqa: E402


class RefResolutionTests(unittest.TestCase):
    def test_alias_and_filename_forms(self):
        self.assertEqual(exp.resolve_ref_name(None), "ref_soft.wav")
        self.assertEqual(exp.resolve_ref_name("playful"), "ref_playful.wav")
        self.assertEqual(exp.resolve_ref_name("ref_warm"), "ref_warm.wav")
        self.assertEqual(exp.resolve_ref_name("ref_wistful.wav"), "ref_wistful.wav")
        self.assertEqual(exp.resolve_ref_name("gentle"), "ref_gentle.wav")


class BlockAndSelectionTests(unittest.TestCase):
    SAMPLE = """# 标题

> 编号：999
> 元信息里就算有 “沙夜说：‘你好’” 也不该进正文

---

“沙夜说：‘元信息’。”沙夜说。

<!-- saya -->
“……嗯。先吃这个吧。”

<!-- saya: playful -->
“嘿嘿，谁让你在”
后面继续写也没问题，跨行合成一段“今天笨蛋才吃这个。”

<!-- skip -->
“沙夜说：跳过这一段。”

“晓斗摆了摆手：“我不饿。”沙夜看了他一眼。“……不行。”

“普通引号且没有说话人标签的一句。”

## 写作备忘
<!-- saya -->
“备忘里的内容绝对不许导出。”
"""

    def test_annotated_only_and_metadata_exclusion(self):
        jobs, _ = exp.extract_jobs_from_text(self.SAMPLE, mode="annotated", include_short=True)
        texts = [j.text for j in jobs]
        self.assertTrue(any("先吃这个吧" in t for t in texts))
        self.assertTrue(any("今天笨蛋才吃这个" in t for t in texts), f"跨行段落未合并：{texts}")
        self.assertFalse(any("跳过这一段" in t for t in texts))
        self.assertFalse(any("元信息" in t for t in texts))
        self.assertFalse(any("备忘" in t for t in texts))
        # 参考音分组正确
        refs = {j.text: j.ref for j in jobs}
        self.assertTrue(any(r == "ref_playful.wav" for r in refs.values()))

    def test_auto_catches_saya_cues_and_rejects_akito(self):
        sample = (
            "晓斗说：“我今天不想吃饭。”\n\n"
            "沙夜皱了皱眉，低声说：“……饭团在微波炉里转，也不会变成关东煮的。”\n\n"
            "“今天天气不错吧。”晓斗抬头看了一眼窗外。\n\n"
            "“……那至少把汤喝掉。”沙夜说，“一滴都不许剩。”\n"
        )
        jobs, _ = exp.extract_jobs_from_text(sample, mode="auto")
        texts = [j.text for j in jobs]
        self.assertTrue(any("也不会变成关东煮的" in t for t in texts), texts)
        self.assertTrue(any("那至少把汤喝掉" in t for t in texts), texts)
        self.assertTrue(any("一滴都不许剩" in t for t in texts), texts)
        self.assertFalse(any("我今天不想吃饭" in t for t in texts))
        self.assertFalse(any("今天天气不错吧" in t for t in texts))

        # annotated 模式不应收未标注的高置信度台词
        ajobs, _ = exp.extract_jobs_from_text(sample, mode="annotated")
        self.assertEqual(ajobs, [])

    def test_auto_no_false_positive_on_reaction_or_quoted_term(self):
        sample = (
            "沙夜反应了半秒，反应过来他把主语偷换成了“晓斗的眼睛”，轻轻抬手在他手臂上拍了一下：“我是说老师的眼睛。”\n\n"
            "他拎着桶出来，放到沙夜面前：“擦干了。提着不重，你放学或者明早顺手还给阿姨就行。”\n\n"
            "沙夜看着那个包好的保温桶，没有伸手。\n"
        )
        jobs, _ = exp.extract_jobs_from_text(sample, mode="auto")
        texts = [j.text for j in jobs]
        self.assertNotIn("晓斗的眼睛", texts, f"引号内的被提及词被误识别为台词：{texts}")
        self.assertFalse(any("擦干了" in t for t in texts), f"‘放到沙夜面前’的晓斗台词被误认成沙夜：{texts}")

    def test_content_hash_keys_change_when_text_changes(self):
        md1 = "<!-- saya -->\n“第一句话。”\n\n<!-- saya -->\n“第二句话。”\n"
        md2 = "<!-- saya -->\n“第一句话改过了。”\n\n<!-- saya -->\n“第二句话。”\n"
        j1, _ = exp.extract_jobs_from_text(md1, mode="annotated", id_prefix="001")
        j2, _ = exp.extract_jobs_from_text(md2, mode="annotated", id_prefix="001")
        self.assertNotEqual(j1[0].key, j2[0].key, "改词后必须换新 key，避免 TTS 因同名 wav 存在而跳过新台词")
        self.assertEqual(j1[1].key, j2[1].key, "未改动的台词应保持同 key 以复用已合成缓存")

        # 完全重复的两句也要分配不同 key
        dup_md = "<!-- saya -->\n“嗯，好的。”\n\n<!-- saya -->\n“嗯，好的。”\n"
        jd, _ = exp.extract_jobs_from_text(dup_md, mode="annotated", id_prefix="001")
        self.assertEqual(len(jd), 2)
        self.assertNotEqual(jd[0].key, jd[1].key)


class CleaningAndRiskTests(unittest.TestCase):
    def test_stage_directions_ellipsis_and_pure_punct(self):
        md = (
            "<!-- saya -->\n“……”\n\n"
            "<!-- saya -->\n“嗯。（低下头）……很好吃。”\n\n"
            "<!-- saya -->\n“哼！”\n"
        )
        jobs, skipped = exp.extract_jobs_from_text(md, mode="annotated", min_chars=3)
        # 纯省略号跳过；“哼！”只有1个可见字跳过；“嗯。（低下头）……很好吃。” -> “嗯……很好吃。”
        self.assertEqual(len(skipped), 2, skipped)
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].text, "嗯……很好吃。")
        self.assertTrue(jobs[0].warnings, "剔除舞台提示应给出提示")

    def test_include_short_and_redup_warning(self):
        md = "<!-- saya -->\n“嗯。”\n\n<!-- saya -->\n“我们看看星星吧。”\n"
        jobs, skipped = exp.extract_jobs_from_text(md, mode="annotated", include_short=True)
        self.assertEqual(skipped, [])
        self.assertEqual(jobs[0].text, "嗯。")
        redup_job = next(j for j in jobs if "看看星星" in j.text)
        self.assertTrue(any("看看" in w for w in redup_job.warnings))
        # 默认不篡改用户正文
        self.assertEqual(redup_job.text, "我们看看星星吧。")

    def test_long_line_splits_on_sentence_end_without_duplicated_keys(self):
        long_md = "<!-- saya -->\n“" + "第一句很长。" * 12 + "第二句也很长。" * 12 + "”\n"
        jobs, _ = exp.extract_jobs_from_text(long_md, mode="annotated", max_chars=30)
        self.assertGreater(len(jobs), 2)
        keys = [j.key for j in jobs]
        self.assertEqual(len(keys), len(set(keys)))
        joined = "".join(j.text for j in jobs)
        self.assertEqual(joined, ("第一句很长。" * 12 + "第二句也很长。" * 12))


class RealStoriesSmokeTests(unittest.TestCase):
    STORIES_DIR = SUBPROJECT_DIR / "stories"
    REFS_DIR = REPO_ROOT / "voice-clone" / "voice-src" / "refs"

    def test_real_stories_export_clean_and_dry_run_writes_nothing(self):
        files = sorted(self.STORIES_DIR.glob("00[123]-*.md"))
        self.assertEqual(len(files), 3, "应有 001~003 三篇第三人称试写稿")

        with tempfile.TemporaryDirectory() as tmp:
            out_root = Path(tmp) / "out"
            rc = exp.main([
                *[str(p) for p in files],
                "--mode", "annotated",
                "--out", str(out_root),
            ])
            self.assertEqual(rc, 0)
            report_path = out_root / "report.json"
            self.assertTrue(report_path.exists())
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertGreater(report["total_jobs"], 8)

            seen_groups = 0
            for ref_key in report["refs"]:
                ref_stem = ref_key[:-4] if ref_key.endswith(".wav") else ref_key
                jobs_file = out_root / ref_stem / "jobs.json"
                payload = json.loads(jobs_file.read_text(encoding="utf-8"))
                self.assertTrue(payload)
                keys = [j["key"] for j in payload]
                self.assertEqual(len(keys), len(set(keys)))
                for item in payload:
                    self.assertEqual(set(item.keys()), {"key", "text"}, "jobs.json 每项只含 key/text，兼容 indextts_batch.py")
                    self.assertNotIn("“", item["text"])
                    self.assertNotIn("”", item["text"])
                    self.assertNotIn("（", item["text"])
                ref_wav = self.REFS_DIR / f"{ref_stem}.wav"
                if self.REFS_DIR.is_dir():
                    self.assertTrue(ref_wav.is_file(), f"参考音文件不存在：{ref_wav}")
                seen_groups += 1
            self.assertGreaterEqual(seen_groups, 2)

            dry_out = Path(tmp) / "dry_out"
            rc2 = exp.main([str(files[0]), "--mode", "annotated", "--out", str(dry_out), "--dry-run"])
            self.assertEqual(rc2, 0)
            self.assertFalse(dry_out.exists(), "--dry-run 绝不能创建目录或写文件")

    def test_story_004_handbook_has_zero_auto_jobs(self):
        f004 = self.STORIES_DIR / "004-观测手账-晴有时云.md"
        self.assertTrue(f004.is_file())
        jobs, _ = exp.extract_jobs_from_text(
            f004.read_text(encoding="utf-8"), mode="auto"
        )
        self.assertEqual(jobs, [], "手账体默认不应误提对白去配音")


if __name__ == "__main__":
    unittest.main(verbosity=2)
