/**
 * 背身 / 转身相关内容的静态一致性检查（node scripts/test-back-scenes.mjs）。
 * 覆盖：背面立绘已进 manifest、文件存在；新台词场景与情绪脉冲齐全。
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { ANIM_MANIFEST } from "../src/character/anim-manifest.js";
import { speak } from "../src/character/dialogue.js";
import { MOOD_PULSES } from "../src/character/mood.js";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
let fail = 0;
const t = (name, cond) => {
  console.log(cond ? "PASS" : "FAIL", name);
  if (!cond) fail++;
};

const back = ANIM_MANIFEST.actions.back;
t("manifest has back action", Boolean(back));
t(
  "back is a single endless looping frame",
  Boolean(back) && back.frames.length === 1 && back.loop === true && back.duration == null,
);
t(
  "back frame file exists",
  Boolean(back) && fs.existsSync(path.join(root, back.frames[0].replace(/^\.\//, ""))),
);
const json = JSON.parse(fs.readFileSync(path.join(root, "assets/animations/manifest.json"), "utf8"));
t(
  "manifest.json and anim-manifest.js agree on back frames",
  JSON.stringify(json.actions.back?.frames) === JSON.stringify(back.frames),
);

for (const scene of ["turnAway", "gazeAway", "turnBack", "userBack"]) {
  let ok = true;
  for (let i = 0; i < 12; i++) {
    const line = speak(scene, { affinity: 30, userName: "小满" });
    if (!line || typeof line.text !== "string" || !line.text || line.text.includes("{name}")) {
      ok = false;
    }
  }
  t(`dialogue scene ${scene} has clean lines`, ok);
  t(`mood pulse ${scene}`, Boolean(MOOD_PULSES[scene]));
}

console.log(fail === 0 ? "ALL PASS" : `${fail} FAILED`);
process.exit(fail === 0 ? 0 : 1);
