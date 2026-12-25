/**
 * 桌宠窗口物理运动控制器（主进程，CJS——被 main.js require）。
 *
 * 参考 VPet 的桌面物理手感，负责窗口在桌面上的“真实”运动：
 *   - drag      拖拽跟随（位置由渲染进程增量驱动，这里记录速度采样）
 *   - airborne  松手抛掷 / 重力下落 / 左右撞墙反弹 / 落地弹跳
 *   - slide     落地后水平滑行（摩擦减速）
 *   - walk      地面水平行走（起步/停止缓动，走到屏幕边缘自动停下）
 *
 * 不直接依赖 electron：窗口读写、屏幕工作区、时钟、定时器全部通过 deps
 * 注入，核心逻辑可在 node 里用假时钟直接测（scripts/test-window-motion.mjs）。
 */

const DEFAULTS = {
  /** 重力加速度 px/s² —— 196px 高的窗口从半屏落下约 0.45s，接近 VPet 手感 */
  gravity: 2600,
  /** 终端下落速度 px/s */
  terminalVy: 2600,
  /** 撞左右屏幕边缘的反弹系数 */
  wallRestitution: 0.42,
  /** 落地反弹系数（只弹一下，不无限弹） */
  groundRestitution: 0.22,
  /** 落地竖直速度高于此值才反弹，否则直接站住 */
  groundBounceMin: 260,
  /** 落地后水平滑行摩擦 px/s² */
  floorFriction: 2400,
  /** 松手速度低于此值不抛，只做自由落体 */
  releaseThreshold: 140,
  /** 抛掷速度上限 */
  maxThrowSpeed: 2400,
  /** 落地后水平速度高于此值进入滑行 */
  slideMinSpeed: 70,
  /** 行走起步/停止缓动时长（秒） */
  walkRampSec: 0.24,
  /** 物理步进周期 */
  tickMs: 16,
};

function clamp(v, min, max) {
  return Math.max(min, Math.min(max, v));
}

function finiteOr(v, fallback) {
  const n = Number(v);
  return Number.isFinite(n) ? n : fallback;
}

/**
 * @param {{
 *   getBounds: () => { x:number, y:number, width:number, height:number } | null,
 *   setBounds: (b: { x:number, y:number, width:number, height:number }) => void,
 *   getWorkArea: (bounds: { x:number, y:number, width:number, height:number }) => { x:number, y:number, width:number, height:number } | null,
 *   onEvent?: (ev: object) => void,
 *   onMoved?: (b: { x:number, y:number, width:number, height:number }) => void,
 *   now?: () => number,
 *   setTimer?: (fn: () => void, ms: number) => any,
 *   clearTimer?: (id: any) => void,
 *   config?: Partial<typeof DEFAULTS>,
 * }} deps
 */
function createWindowMotion(deps) {
  if (!deps || typeof deps.getBounds !== "function" || typeof deps.setBounds !== "function") {
    throw new Error("createWindowMotion: getBounds / setBounds required");
  }
  const cfg = { ...DEFAULTS, ...(deps.config || {}) };
  const now = typeof deps.now === "function" ? deps.now : () => Date.now();
  const setTimer =
    typeof deps.setTimer === "function"
      ? deps.setTimer
      : (fn, ms) => setTimeout(fn, ms);
  const clearTimer =
    typeof deps.clearTimer === "function"
      ? deps.clearTimer
      : (id) => clearTimeout(id);

  /** @type {"rest"|"drag"|"airborne"|"slide"|"walk"} */
  let mode = "rest";
  let vx = 0;
  let vy = 0;
  let grounded = true;
  /** @type {any} */
  let loopTimer = null;
  let lastStepAt = 0;
  /** @type {null | { dir:number, speed:number, startAt:number, until:number, cur:number }} */
  let walk = null;
  /** 拖拽速度采样 @type {Array<{ t:number, x:number, y:number }>} */
  let dragSamples = [];
  let dragEndedAt = 0;

  function emit(ev) {
    try {
      deps.onEvent?.(ev);
    } catch {
      /* 事件回调失败不能影响物理循环 */
    }
  }

  function readBounds() {
    try {
      const b = deps.getBounds();
      if (!b || !Number.isFinite(b.x) || !Number.isFinite(b.y)) return null;
      return b;
    } catch {
      return null;
    }
  }

  function workAreaOf(bounds) {
    let wa = null;
    try {
      wa = deps.getWorkArea(bounds);
    } catch {
      wa = null;
    }
    if (
      !wa ||
      !Number.isFinite(wa.x) ||
      !Number.isFinite(wa.y) ||
      !Number.isFinite(wa.width) ||
      !Number.isFinite(wa.height)
    ) {
      return { x: 0, y: 0, width: 1920, height: 1080 };
    }
    return wa;
  }

  /** 工作区几何：窗口可移动范围与地面 y（窗口底边贴工作区底边）。 */
  function geometry(bounds) {
    const wa = workAreaOf(bounds);
    return {
      wa,
      minX: wa.x,
      maxX: wa.x + wa.width - bounds.width,
      minY: wa.y,
      maxY: wa.y + wa.height - bounds.height,
    };
  }

  function writeBounds(x, y, b) {
    const next = {
      x: Math.round(x),
      y: Math.round(y),
      width: b.width,
      height: b.height,
    };
    if (next.x === b.x && next.y === b.y) return false;
    try {
      deps.setBounds(next);
    } catch {
      return false;
    }
    try {
      deps.onMoved?.(next);
    } catch {
      /* ignore */
    }
    return true;
  }

  function stopLoop() {
    if (loopTimer != null) {
      try {
        clearTimer(loopTimer);
      } catch {
        /* ignore */
      }
      loopTimer = null;
    }
  }

  function isLoopingMode() {
    return mode === "airborne" || mode === "slide" || mode === "walk";
  }

  function ensureLoop() {
    if (loopTimer != null) return;
    lastStepAt = now();
    loopTimer = setTimer(tick, cfg.tickMs);
  }

  function tick() {
    loopTimer = null;
    if (!isLoopingMode()) return;
    const t = now();
    const dt = clamp((t - lastStepAt) / 1000, 0.001, 0.05);
    lastStepAt = t;
    step(dt, t);
    if (isLoopingMode()) {
      loopTimer = setTimer(tick, cfg.tickMs);
    }
  }

  /**
   * 物理步进（纯逻辑，可直接测试）。
   * @param {number} dt 秒
   * @param {number} t 当前时间（now 单位）
   */
  function step(dt, t) {
    const b = readBounds();
    if (!b) return;
    const g = geometry(b);
    let x = b.x;
    let y = b.y;

    if (mode === "airborne") {
      vy = Math.min(cfg.terminalVy, vy + cfg.gravity * dt);
      x += vx * dt;
      y += vy * dt;

      // 左右屏幕边缘：反弹并通知（用于渲染层轻反应）
      if (x < g.minX) {
        x = g.minX;
        if (vx < 0) {
          vx = -vx * cfg.wallRestitution;
          emit({ type: "wall", side: "left", speed: Math.abs(vx) });
        }
      } else if (x > g.maxX) {
        x = g.maxX;
        if (vx > 0) {
          vx = -vx * cfg.wallRestitution;
          emit({ type: "wall", side: "right", speed: Math.abs(vx) });
        }
      }

      // 顶部边缘：轻碰一下
      if (y < g.minY) {
        y = g.minY;
        if (vy < 0) vy = -vy * 0.25;
      }

      // 地面
      if (y >= g.maxY) {
        y = g.maxY;
        const impact = Math.abs(vy);
        if (impact > cfg.groundBounceMin) {
          vy = -impact * cfg.groundRestitution;
          vx *= 0.72;
          emit({ type: "bounce", impact });
        } else {
          vy = 0;
          grounded = true;
          const horizontal = vx;
          if (Math.abs(vx) > cfg.slideMinSpeed) {
            mode = "slide";
          } else {
            vx = 0;
            mode = "rest";
          }
          writeBounds(x, y, b);
          emit({ type: "land", impact, vx: horizontal });
          return;
        }
      }

      writeBounds(x, y, b);
      return;
    }

    if (mode === "slide") {
      const sign = Math.sign(vx) || 0;
      const speed = Math.max(0, Math.abs(vx) - cfg.floorFriction * dt);
      vx = sign * speed;
      x += vx * dt;
      y = g.maxY;
      if (x < g.minX) {
        x = g.minX;
        vx = 0;
        emit({ type: "wall", side: "left", speed: 0 });
      } else if (x > g.maxX) {
        x = g.maxX;
        vx = 0;
        emit({ type: "wall", side: "right", speed: 0 });
      }
      if (speed <= 0 || Math.abs(x - b.x) < 0.01) {
        vx = 0;
        mode = "rest";
        grounded = true;
      }
      writeBounds(x, y, b);
      return;
    }

    if (mode === "walk" && walk) {
      const totalSec = Math.max(0.001, (walk.until - walk.startAt) / 1000);
      const elapsed = Math.max(0, (t - walk.startAt) / 1000);
      const remain = totalSec - elapsed;
      const ramp = Math.max(0.02, cfg.walkRampSec);

      let target = walk.speed;
      if (elapsed < ramp) target *= elapsed / ramp;
      if (remain < ramp) target *= Math.max(0, remain / ramp);

      // 速度平滑趋近目标（起步/停止不是瞬间跳变）
      const k = Math.min(1, dt * 14);
      walk.cur += (target - walk.cur) * k;
      x += walk.dir * walk.cur * dt;
      y = g.maxY;

      let reason = null;
      if (x <= g.minX && walk.dir < 0) {
        x = g.minX;
        reason = "edge";
      } else if (x >= g.maxX && walk.dir > 0) {
        x = g.maxX;
        reason = "edge";
      }
      if (t >= walk.until) reason = reason || "time";

      writeBounds(x, y, b);

      if (reason) {
        const ended = walk;
        walk = null;
        mode = "rest";
        vx = 0;
        vy = 0;
        grounded = true;
        emit({ type: "walk-end", reason, dir: ended.dir });
      }
    }
  }

  /** —— 拖拽 —— */

  function dragStart() {
    stopLoop();
    walk = null;
    mode = "drag";
    vx = 0;
    vy = 0;
    dragSamples = [];
    dragEndedAt = 0;
  }

  /**
   * 拖拽增量移动：窗口跟随，同时记录采样用于松手抛掷。
   * @param {number} dx
   * @param {number} dy
   */
  function dragMove(dx, dy) {
    if (!Number.isFinite(dx) || !Number.isFinite(dy)) return;
    if (dx === 0 && dy === 0) return;
    if (mode !== "drag") dragStart();
    const b = readBounds();
    if (!b) return;
    const g = geometry(b);
    const nx = clamp(b.x + dx, g.minX, g.maxX);
    const ny = clamp(b.y + dy, g.minY, g.maxY);
    writeBounds(nx, ny, b);
    const t = now();
    dragSamples.push({ t, x: nx, y: ny });
    if (dragSamples.length > 16) dragSamples.shift();
    grounded = ny >= g.maxY - 0.5;
  }

  /**
   * 结束拖拽（不再跟随）——不触发物理，等待 release()。
   */
  function dragEnd() {
    if (mode !== "drag") return;
    dragEndedAt = now();
    mode = "rest";
  }

  /**
   * 松手：根据速度决定抛掷 / 自由落体 / 直接落地。
   * @param {{ vx?: number, vy?: number } | null} [velocity]
   * @returns {{ mode: string, vx: number, vy: number }}
   */
  function release(velocity) {
    const b = readBounds();
    if (!b) {
      mode = "rest";
      return { mode, vx: 0, vy: 0 };
    }
    const g = geometry(b);
    let rvx = finiteOr(velocity?.vx, 0);
    let rvy = finiteOr(velocity?.vy, 0);

    // 没有显式速度时，从拖拽采样里算（最近 140ms 的位移 / 时间）
    if (!velocity || (!Number.isFinite(velocity.vx) && !Number.isFinite(velocity.vy))) {
      const recent = dragSamples.filter((s) => now() - s.t <= 140);
      if (recent.length >= 2) {
        const a = recent[0];
        const z = recent[recent.length - 1];
        const dt = (z.t - a.t) / 1000;
        if (dt > 0.004) {
          rvx = (z.x - a.x) / dt;
          rvy = (z.y - a.y) / dt;
        }
      }
    }
    dragSamples = [];

    const speed = Math.hypot(rvx, rvy);
    if (speed < cfg.releaseThreshold) {
      rvx = 0;
      rvy = 0;
    } else {
      rvx = clamp(rvx, -cfg.maxThrowSpeed, cfg.maxThrowSpeed);
      rvy = clamp(rvy, -cfg.maxThrowSpeed, cfg.maxThrowSpeed);
    }

    const onGround = b.y >= g.maxY - 1;
    const movingUp = rvy < -40;
    const fastSide = Math.abs(rvx) > 80;

    if (onGround && !movingUp) {
      // 已经在地面：水平速度大就滑一小段，否则直接落地
      if (fastSide) {
        vx = rvx;
        vy = 0;
        mode = "slide";
        grounded = true;
        stopLoop();
        ensureLoop();
      } else {
        vx = 0;
        vy = 0;
        mode = "rest";
        grounded = true;
        stopLoop();
        emit({ type: "land", impact: 0, vx: 0 });
      }
      return { mode, vx, vy };
    }

    vx = rvx;
    vy = rvy;
    grounded = false;
    mode = "airborne";
    stopLoop();
    ensureLoop();
    return { mode, vx, vy };
  }

  /** —— 行走 —— */

  /**
   * 在地面水平走一段。不在地面 / 在拖拽 / 在飞行时拒绝。
   * @param {{ dir?: number, speed?: number, duration?: number }} [opts]
   * @returns {{ ok: boolean, reason?: string, room?: number }}
   */
  function walkStart(opts = {}) {
    const dir = Number(opts.dir) < 0 ? -1 : 1;
    const speed = clamp(finiteOr(opts.speed, 92), 24, 240);
    const duration = clamp(finiteOr(opts.duration, 3000), 300, 15000);
    const b = readBounds();
    if (!b) return { ok: false, reason: "no-bounds" };
    if (mode === "drag" || mode === "airborne") return { ok: false, reason: "busy" };
    const g = geometry(b);
    if (b.y < g.maxY - 2) return { ok: false, reason: "airborne" };

    const room = dir < 0 ? b.x - g.minX : g.maxX - b.x;
    if (room < 12) return { ok: false, reason: "edge" };

    // 若刚好略高于地面（取整误差），贴到地面
    if (b.y !== g.maxY) writeBounds(b.x, g.maxY, b);

    const t = now();
    walk = {
      dir,
      speed,
      startAt: t,
      until: t + duration,
      cur: 0,
    };
    vx = 0;
    vy = 0;
    grounded = true;
    mode = "walk";
    stopLoop();
    ensureLoop();
    return { ok: true, room };
  }

  /**
   * 中止行走（交互 / 拖拽 / 关掉漫游）。
   * @param {"stopped"|"drag"} [reason]
   */
  function stopWalk(reason = "stopped") {
    if (mode !== "walk") return;
    const ended = walk;
    walk = null;
    mode = "rest";
    vx = 0;
    vy = 0;
    stopLoop();
    emit({ type: "walk-end", reason, dir: ended?.dir || 0 });
  }

  /**
   * 窗口尺寸/模式变化后同步状态：保持“在地面”的语义。
   * 窗口变高/变矮时 setMode 已保持脚底锚点不变，这里只需校正取整误差，
   * 并让行走中的 y 对齐新地面。
   */
  function sync() {
    const b = readBounds();
    if (!b) return;
    const g = geometry(b);
    if (mode === "rest" && grounded) {
      if (Math.abs(b.y - g.maxY) <= 2 && b.y !== g.maxY) {
        writeBounds(b.x, g.maxY, b);
      }
    }
    if (mode === "walk" && b.y !== g.maxY) {
      writeBounds(b.x, g.maxY, b);
    }
  }

  function getState() {
    return {
      mode,
      vx,
      vy,
      grounded,
      walking: Boolean(walk),
    };
  }

  function dispose() {
    walk = null;
    mode = "rest";
    stopLoop();
  }

  return {
    dragStart,
    dragMove,
    dragEnd,
    release,
    walk: walkStart,
    stopWalk,
    sync,
    getState,
    dispose,
    /** 测试/调试用：直接推进物理 */
    _step: step,
    _config: cfg,
  };
}

module.exports = { createWindowMotion, DEFAULTS };
