/**
 * 窗口物理控制器测试（node 直接跑，假时钟 / 假窗口）。
 * 覆盖：自由落体、抛掷撞墙、落地反弹、滑行、拖拽钳制、地面行走、到边停止。
 */
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { createWindowMotion } = require("../src/window-motion.js");

const WORK = { x: 0, y: 0, width: 1280, height: 720 };

function makeHarness(initial = { x: 400, y: 100, width: 136, height: 196 }) {
  let bounds = { ...initial };
  let t = 0;
  let nextId = 1;
  const timers = new Map();
  const events = [];

  const motion = createWindowMotion({
    getBounds: () => ({ ...bounds }),
    setBounds: (b) => {
      bounds = { ...b };
    },
    getWorkArea: () => WORK,
    onEvent: (ev) => events.push(ev),
    now: () => t,
    setTimer: (fn, ms) => {
      const id = nextId++;
      timers.set(id, { fn, at: t + ms });
      return id;
    },
    clearTimer: (id) => {
      timers.delete(id);
    },
  });

  function advance(ms, stepMs = 16) {
    const end = t + ms;
    while (t < end) {
      t = Math.min(end, t + stepMs);
      let guard = 0;
      while (guard++ < 50) {
        let ran = false;
        for (const [id, timer] of [...timers]) {
          if (timer.at <= t) {
            timers.delete(id);
            timer.fn();
            ran = true;
          }
        }
        if (!ran) break;
      }
    }
  }

  return {
    motion,
    events,
    advance,
    get bounds() {
      return bounds;
    },
    get now() {
      return t;
    },
    groundY: WORK.y + WORK.height - initial.height,
  };
}

let passed = 0;
function test(name, fn) {
  fn();
  passed += 1;
  console.log(`  ok - ${name}`);
}

console.log("window-motion");

test("自由落体：从半空松手会落到地面并触发 land", () => {
  const h = makeHarness();
  const res = h.motion.release({ vx: 0, vy: 0 });
  assert.equal(res.mode, "airborne");
  h.advance(1500);
  assert.equal(h.bounds.y, h.groundY, "应停在地面");
  const lands = h.events.filter((e) => e.type === "land");
  assert.ok(lands.length >= 1, "应发出 land 事件");
  assert.equal(h.motion.getState().mode, "rest");
});

test("地面静止松手：立即落地，不弹跳", () => {
  const h = makeHarness({ x: 400, y: 524, width: 136, height: 196 });
  h.motion.dragStart();
  h.motion.dragEnd();
  h.motion.release({ vx: 0, vy: 0 });
  assert.equal(h.motion.getState().mode, "rest");
  assert.equal(h.events.filter((e) => e.type === "land").length, 1);
  assert.equal(h.events.some((e) => e.type === "bounce"), false);
});

test("抛掷撞墙反弹：向左甩会撞到左边界并反向", () => {
  const h = makeHarness({ x: 120, y: 100, width: 136, height: 196 });
  h.motion.release({ vx: -1400, vy: 0 });
  let sawWall = false;
  for (let i = 0; i < 120 && !sawWall; i += 1) {
    h.advance(16);
    sawWall = h.events.some((e) => e.type === "wall" && e.side === "left");
  }
  assert.ok(sawWall, "应撞到左墙并发出 wall 事件");
  assert.ok(h.bounds.x >= 0, "不应越过左边界");
  h.advance(2000);
  assert.equal(h.motion.getState().mode, "rest");
});

test("落地水平滑行：大水平速度会滑一段再停", () => {
  const h = makeHarness({ x: 300, y: 524, width: 136, height: 196 });
  h.motion.release({ vx: 600, vy: 0 });
  assert.equal(h.motion.getState().mode, "slide");
  const startX = h.bounds.x;
  h.advance(800);
  assert.ok(h.bounds.x > startX + 20, "应向右滑行一段");
  assert.equal(h.motion.getState().mode, "rest");
});

test("拖拽钳制：不会拖出工作区", () => {
  const h = makeHarness({ x: 400, y: 300, width: 136, height: 196 });
  h.motion.dragStart();
  h.motion.dragMove(-2000, -2000);
  assert.equal(h.bounds.x, 0);
  assert.equal(h.bounds.y, 0);
  h.motion.dragMove(5000, 5000);
  assert.equal(h.bounds.x, WORK.width - 136);
  assert.equal(h.bounds.y, h.groundY);
  h.motion.dragEnd();
});

test("地面行走：走完时长发出 walk-end(time)", () => {
  const h = makeHarness({ x: 300, y: 524, width: 136, height: 196 });
  const res = h.motion.walk({ dir: 1, speed: 100, duration: 2000 });
  assert.equal(res.ok, true);
  const startX = h.bounds.x;
  h.advance(2400);
  const end = h.events.find((e) => e.type === "walk-end");
  assert.ok(end, "应发出 walk-end");
  assert.equal(end.reason, "time");
  assert.ok(h.bounds.x > startX + 100, "窗口应向右移动");
  assert.equal(h.bounds.y, h.groundY, "行走时贴地");
});

test("地面行走：走到屏幕边缘提前停下", () => {
  const h = makeHarness({ x: 1000, y: 524, width: 136, height: 196 });
  const res = h.motion.walk({ dir: 1, speed: 120, duration: 5000 });
  assert.equal(res.ok, true);
  h.advance(4000);
  const end = h.events.find((e) => e.type === "walk-end");
  assert.ok(end, "应发出 walk-end");
  assert.equal(end.reason, "edge");
  assert.equal(h.bounds.x, WORK.width - 136);
});

test("不在地面 / 拖拽中：拒绝行走", () => {
  const air = makeHarness({ x: 400, y: 100, width: 136, height: 196 });
  assert.equal(air.motion.walk({ dir: 1, speed: 90, duration: 1000 }).ok, false);
  const drag = makeHarness({ x: 400, y: 524, width: 136, height: 196 });
  drag.motion.dragStart();
  assert.equal(drag.motion.walk({ dir: 1, speed: 90, duration: 1000 }).ok, false);
});

test("贴着屏幕边：该方向无空间时拒绝行走", () => {
  const h = makeHarness({ x: 0, y: 524, width: 136, height: 196 });
  assert.equal(h.motion.walk({ dir: -1, speed: 90, duration: 1000 }).reason, "edge");
  assert.equal(h.motion.walk({ dir: 1, speed: 90, duration: 1000 }).ok, true);
});

console.log(`\n${passed} tests passed`);
