/**
 * Flow 层纯逻辑：动作切换的压缩/回弹冲量 + 阻尼弹簧步进。
 *
 * 帧动画只能硬切（任何透明度过渡都会让半透明粉边透出桌面背景），
 * 所以「连贯」靠两层程序化补间来做：
 *   1) 常驻微动（呼吸 / 重心 / 摆动 / 视线）—— motion.js 的 rAF 循环；
 *   2) 动作切换瞬间给身体一个弹簧冲量（坐下时下沉、起身时上弹、活跃动作弹一下），
 *      把硬切的突兀感盖过去，看起来像身体真的在动。
 *
 * 纯函数模块（不依赖 DOM / performance），node 可直接测。
 */

/** 低位姿态：坐下 / 蹲下 / 躺下 / 趴着 / 歇息 / 睡 */
export const LOW_POSE_ACTIONS = new Set(["sit", "crouch", "lie", "prone", "rest", "sleep"]);

/** 活跃动作的「弹一下」强度（0..1），没有列出的动作走默认小冲量 */
export const ACTIVE_IMPULSE = {
  hop: 1.0,
  bounce: 0.95,
  celebrate: 0.85,
  cheer: 0.85,
  giggle: 0.65,
  stretch: 0.7,
  yawn: 0.55,
  wave: 0.5,
  greet: 0.5,
  alert: 0.55,
  fidget: 0.45,
  talk: 0.3,
  nod: 0.35,
  hum: 0.3,
  walk: 0.18,
};

/**
 * 动作切换瞬间的弹簧位置冲量（作用在 scaleY 上，正 = 拉伸，负 = 压缩）。
 * @param {string} prev 上一个动作
 * @param {string} next 新动作
 * @returns {number}
 */
export function transitionImpulse(prev, next) {
  if (!next || prev === next) return 0;
  // 转身 / 拖拽由各自逻辑接管，中途给冲量会像抽了一下
  if (prev === "back" || next === "back") return 0;
  if (prev === "drag" || next === "drag") return 0;
  if (next === "sleep") return -0.02;
  const prevLow = LOW_POSE_ACTIONS.has(prev);
  const nextLow = LOW_POSE_ACTIONS.has(next);
  if (!prevLow && nextLow) return -0.042; // 坐下 / 蹲下 / 躺下：往下沉一下
  if (prevLow && !nextLow) return 0.05; // 起身：向上弹一下
  const active = ACTIVE_IMPULSE[next];
  if (active) return 0.014 + active * 0.04;
  if (next === "idle") return 0.01; // 回到待机：轻轻落定
  return 0.013;
}

/** 动作切换弹簧（欠阻尼，约 0.4–0.5s 收住） */
export const SPRING_CONFIG = { stiffness: 170, damping: 15, min: -0.09, max: 0.09 };
/** 重心转移弹簧（慢而软，像站着的人不自觉换重心） */
export const SHIFT_SPRING_CONFIG = { stiffness: 24, damping: 6, min: -1, max: 1 };

/** @returns {{ pos: number, vel: number }} */
export function createSpring() {
  return { pos: 0, vel: 0 };
}

/**
 * 半隐式欧拉步进一个阻尼弹簧（原地更新并返回）。
 * @param {{ pos: number, vel: number }} s
 * @param {number} dt 秒
 * @param {{ stiffness?: number, damping?: number, min?: number, max?: number }} [cfg]
 */
export function stepSpring(s, dt, cfg = SPRING_CONFIG) {
  const k = cfg.stiffness ?? SPRING_CONFIG.stiffness;
  const c = cfg.damping ?? SPRING_CONFIG.damping;
  const d = Math.max(0, Math.min(0.05, Number(dt) || 0));
  if (d <= 0) return s;
  const acc = -k * s.pos - c * s.vel;
  s.vel += acc * d;
  s.pos += s.vel * d;
  const min = cfg.min ?? SPRING_CONFIG.min;
  const max = cfg.max ?? SPRING_CONFIG.max;
  if (s.pos > max) {
    s.pos = max;
    s.vel = 0;
  } else if (s.pos < min) {
    s.pos = min;
    s.vel = 0;
  }
  if (Math.abs(s.pos) < 1e-5 && Math.abs(s.vel) < 1e-4) {
    s.pos = 0;
    s.vel = 0;
  }
  return s;
}

/**
 * 给弹簧加一次冲量（位置偏移 + 一点同向速度，让回弹更自然）。
 * @param {{ pos: number, vel: number }} s
 * @param {number} impulse
 */
export function kickSpring(s, impulse) {
  if (!Number.isFinite(impulse) || impulse === 0) return s;
  s.pos += impulse;
  s.vel += impulse * 2.2;
  return s;
}
