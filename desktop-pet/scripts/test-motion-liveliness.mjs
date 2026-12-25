/**
 * 动作鲜活度 / 连贯度相关检查（node scripts/test-motion-liveliness.mjs）。
 * 覆盖：新增组合动作与帧文件、即兴链的多样性与连招比例、防重复、
 * 动作切换弹簧冲量（坐下下沉 / 起身回弹 / 活跃动作弹一下）与弹簧收敛、
 * 分区权重包含新动作。
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { ANIM_MANIFEST } from "../src/character/anim-manifest.js";
import {
  IMPROV_GROUPS,
  improvChain,
  improvFidget,
} from "../src/character/motion-improv.js";
import {
  LOW_POSE_ACTIONS,
  transitionImpulse,
  createSpring,
  stepSpring,
  kickSpring,
  SPRING_CONFIG,
} from "../src/character/motion-flow.js";
import {
  ZONE_IDLE_ACTIONS,
  zoneIdleWeights,
} from "../src/character/screen-zone.js";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
let fail = 0;
const t = (name, cond, extra = "") => {
  console.log(cond ? "PASS" : "FAIL", name + (extra ? ` (${extra})` : ""));
  if (!cond) fail++;
};

const catalog = ANIM_MANIFEST.actions;
const NEW_ACTIONS = ["stargaze", "hum", "fidget", "cheer", "doze"];

// —— 1. 新动作与帧文件 ——
for (const id of NEW_ACTIONS) {
  const def = catalog[id];
  t(`manifest has ${id}`, Boolean(def));
  const allExist =
    def && def.frames.length >= 3 && def.frames.every((f) => fs.existsSync(path.join(root, f.replace(/^\.\//, ""))));
  t(`${id} frames exist`, allExist, def ? `${def.frames.length} frames` : "missing");
  t(`${id} fps in sane range`, Boolean(def) && def.fps >= 1.5 && def.fps <= 6);
}
for (const group of Object.keys(IMPROV_GROUPS)) {
  for (const a of IMPROV_GROUPS[group]) {
    if (!catalog[a]) t(`improv group ${group} action ${a} in catalog`, false);
  }
}
t(
  "new actions are reachable from improv groups",
  NEW_ACTIONS.every((a) => Object.values(IMPROV_GROUPS).some((list) => list.includes(a))),
);

// —— 2. 即兴链：分布 / 连招比例 / 动作存在 ——
function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let x = Math.imul(a ^ (a >>> 15), 1 | a);
    x = (x + Math.imul(x ^ (x >>> 7), 61 | x)) ^ x;
    return ((x ^ (x >>> 14)) >>> 0) / 4294967296;
  };
}
const rng = mulberry32(12345);
const seen = new Map();
let totalSteps = 0;
let single = 0;
let multi = 0;
let badAction = 0;
let shortHold = 0;
const N = 2000;
for (let i = 0; i < N; i++) {
  const chain = improvChain({ timeBucket: "evening", catalog, rng });
  const steps = chain.map((s) => (typeof s === "string" ? { action: s } : s));
  if (steps.length === 1) single++;
  else multi++;
  totalSteps += steps.length;
  for (const s of steps) {
    if (!catalog[s.action]) badAction++;
    seen.set(s.action, (seen.get(s.action) || 0) + 1);
    // 任何一步都不能短到 0.5s 以下（jitterHold 下限 400ms，只有极端 pace 才会接近）
    if (s.holdMs != null && s.holdMs < 500) shortHold++;
  }
}
const avgLen = totalSteps / N;
t("every improvised step exists in catalog", badAction === 0, `${badAction} bad`);
t("chains are mostly multi-step", multi / N > 0.55, `multi=${(multi / N).toFixed(2)}`);
t("chains are not too long", avgLen > 1.5 && avgLen < 3.0, `avg=${avgLen.toFixed(2)}`);
t("no pathologically short holds", shortHold === 0, `${shortHold}`);
t(
  "idle improvisation draws on a wide action vocabulary",
  seen.size >= 18,
  `${seen.size} distinct actions`,
);
t(
  "new actions show up in idle improvisation",
  NEW_ACTIONS.every((a) => (seen.get(a) || 0) >= 5),
  NEW_ACTIONS.map((a) => `${a}:${seen.get(a) || 0}`).join(" "),
);

// —— 3. 防重复：recent 命中时尽量避开 ——
let repeatWithRecent = 0;
const r2 = mulberry32(777);
for (let i = 0; i < 800; i++) {
  const prev = improvChain({ timeBucket: "evening", catalog, rng: r2 });
  const prevMain = (() => {
    const s = prev.map((x) => (typeof x === "string" ? x : x.action));
    return s[Math.min(1, s.length - 1)];
  })();
  const next = improvChain({ timeBucket: "evening", catalog, rng: r2, recent: [prevMain] });
  const nextMain = (() => {
    const s = next.map((x) => (typeof x === "string" ? x : x.action));
    return s[Math.min(1, s.length - 1)];
  })();
  if (nextMain === prevMain) repeatWithRecent++;
}
t(
  "recent main action is usually avoided",
  repeatWithRecent / 800 < 0.35,
  `repeat=${(repeatWithRecent / 800).toFixed(2)}`,
);

// —— 4. 弹簧冲量 ——
t("idle -> sit squashes (negative)", transitionImpulse("idle", "sit") < -0.02);
t("sit -> idle stretches (positive)", transitionImpulse("sit", "idle") > 0.02);
t(
  "active action pops harder than calm micro",
  transitionImpulse("idle", "hop") > transitionImpulse("idle", "soft"),
);
t("same action gives no impulse", transitionImpulse("soft", "soft") === 0);
t("turn/back gives no impulse", transitionImpulse("back", "idle") === 0 && transitionImpulse("idle", "back") === 0);
t("drag gives no impulse", transitionImpulse("drag", "idle") === 0 && transitionImpulse("idle", "drag") === 0);
t("all low poses squash from idle", [...LOW_POSE_ACTIONS].every((a) => transitionImpulse("idle", a) <= 0));

// 弹簧：收敛、有回弹（过零）、不越界
const sp = createSpring();
kickSpring(sp, transitionImpulse("sit", "idle"));
let peak = 0;
let crossed = false;
for (let i = 0; i < 90; i++) {
  stepSpring(sp, 1 / 60, SPRING_CONFIG);
  peak = Math.max(peak, Math.abs(sp.pos));
  if (sp.pos < -0.002) crossed = true;
}
t("spring overshoots then settles", crossed, `peak=${peak.toFixed(4)}`);
t("spring converges within ~1.5s", Math.abs(sp.pos) < 0.01 && Math.abs(sp.vel) < 0.05, `pos=${sp.pos.toFixed(4)}`);
t("spring respects bounds", peak <= Math.abs(SPRING_CONFIG.max) + 1e-6);

// —— 5. 分区权重包含新动作且为正 ——
const w = zoneIdleWeights("corner-br", { bootAt: 0, now: 1 });
t("zone idle weights include new actions", NEW_ACTIONS.every((a) => (w[a] || 0) > 0));
t(
  "zone idle action list exists in manifest",
  ZONE_IDLE_ACTIONS.every((a) => Boolean(catalog[a])),
);
// 角落不再被静态姿态霸占：活跃系（sway/smile/nod/giggle/hum/fidget）权重和不低于低位姿态
const activeSum = ["sway", "smile", "nod", "giggle", "hum", "fidget"].reduce((s, k) => s + (w[k] || 0), 0);
const lowSum = ["sit", "crouch", "lie", "prone", "rest"].reduce((s, k) => s + (w[k] || 0), 0);
t("corner active micro sum >= low-pose sum", activeSum >= lowSum, `active=${activeSum.toFixed(2)} low=${lowSum.toFixed(2)}`);

// —— 6. improvFidget 概率提升且可注入 rng ——
const always = improvFidget({ catalog, rng: () => 0.01 });
const never = improvFidget({ catalog, rng: () => 0.99 });
t("improvFidget returns chain at low roll", Array.isArray(always) && always.length > 0);
t("improvFidget returns null at high roll", never === null);

console.log(fail === 0 ? "ALL PASS" : `${fail} FAILED`);
process.exit(fail === 0 ? 0 : 1);
