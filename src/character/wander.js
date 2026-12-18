/**
 * 自主漫游（VPet 式桌面行走）：
 *  - 只在地面（工作区底边）做水平行走，不再“爬墙 / 空中平移”；
 *  - 窗口位移由主进程物理层驱动（pet:walk），带起步/停止缓动、走到屏幕边缘自动停；
 *  - 这里只负责「什么时候走、往哪走、配什么动画」，以及收到 walk-end 后的收尾。
 *  - hop 为原地小跳，不移动窗口。
 */

/** px per second while walking (screen space) */
const WALK_SPEED_MIN = 78;
const WALK_SPEED_MAX = 112;
/**
 * Roam planner cadence — she takes a small walk now and then, but not
 * constantly. Mean check ≈ 31s; walks stay short (a few seconds each).
 */
const ROAM_MIN_MS = 16000;
const ROAM_MAX_MS = 32000;
/** chance to actually start a roam when timer fires */
const ROAM_CHANCE = 0.5;
/**
 * Among roams: probability of walk (window translates) vs hop (in place).
 * Slight preference for walk so she visibly moves, hops keep it varied.
 */
const WALK_VS_HOP = 0.62;
/** min / max walk duration (ms) when planner starts a walk */
const WALK_MS_MIN = 2800;
const WALK_MS_MAX = 5000;
/** keep a small safety margin so the pet does not press into the edge */
const EDGE_MARGIN_PX = 16;
/** minimum room required to start a walk in a direction */
const MIN_ROOM_PX = 24;

/**
 * Actions that may auto-roam (zone may favor look/alert — must not hard-block roam).
 * sit / sleep / crouch / lie / prone / talk / etc. still block.
 */
const CALM_FOR_ROAM = new Set([
  "idle",
  "breathe",
  "sway",
  "look",
  "calm",
  "soft",
  "smile",
  "alert",
  "nod",
  "peek",
  "think",
  "giggle",
  "yawn",
  "hum",
  "fidget",
  "stargaze",
]);
// crouch / lie / prone / sit / rest intentionally omitted — low postures stay put

/**
 * @typedef {{
 *   motion: {
 *     play: (id: string, opts?: object) => void,
 *     playBehavior?: (id: string, opts?: object) => void,
 *     getAction: () => string,
 *     setFacing: (dir: "left"|"right"|number) => void,
 *     setContext?: (ctx: string) => void,
 *     isPaused?: () => boolean,
 *     isEnabled?: () => boolean,
 *     lockFor?: (ms: number) => void,
 *     getFacing?: () => string,
 *   },
 *   walk?: (opts: { dir: number, speed: number, duration: number }) =>
 *     Promise<{ ok?: boolean, reason?: string } | null> | { ok?: boolean, reason?: string } | null,
 *   walkStop?: () => void,
 *   getBounds?: () => Promise<{ x: number, y: number, width: number, height: number } | null>,
 *   getWorkArea?: () => Promise<{ x: number, y: number, width: number, height: number } | null>,
 *   getRoamBias?: (opts?: { ensureFresh?: boolean }) => Promise<{
 *     roamChanceMul?: number,
 *     walkVsHop?: number,
 *     preferDir?: number|null,
 *     zoneId?: string|null,
 *   } | null>,
 *   isBlocked?: () => boolean,
 *   onRoamStart?: (kind: "walk" | "hop") => void,
 * }} WanderDeps
 */

/**
 * @param {WanderDeps} deps
 */
export function createWanderController(deps) {
  const {
    motion,
    walk,
    walkStop,
    getBounds,
    getWorkArea,
    getRoamBias,
    isBlocked = () => false,
    onRoamStart,
  } = deps;

  function isCalmAction(act) {
    return CALM_FOR_ROAM.has(act);
  }

  let enabled = true;
  let roamTimer = null;
  /** 是否正由本控制器发起行走（用于打断时通知主进程停步） */
  let walking = false;

  function clearRoamTimer() {
    if (roamTimer) {
      clearTimeout(roamTimer);
      roamTimer = null;
    }
  }

  function requestWalkStop() {
    try {
      walkStop?.();
    } catch {
      /* ignore */
    }
  }

  /**
   * Hard blocks: user is dragging / motion paused — window must not auto-move.
   * Does NOT include auto-wander off or sleep (user menu can interrupt those).
   */
  function isHardBlocked() {
    if (typeof isBlocked === "function" && isBlocked()) return true;
    if (motion.isPaused?.()) return true;
    if (motion.isEnabled && !motion.isEnabled()) return true;
    const act = motion.getAction?.();
    if (act === "drag") return true;
    return false;
  }

  /** Soft gate for the auto-roam planner only. */
  function canAutoRoam() {
    if (!enabled) return false;
    if (isHardBlocked()) return false;
    const act = motion.getAction?.();
    if (act === "sleep") return false;
    return true;
  }

  /**
   * Called from motion actionChange.
   * - walk 启动：标记行走中（位移由主进程驱动，这里不再自建 rAF）
   * - 其他动作：如果正在走，让主进程停下（用户点击/菜单切走了动作）
   * @param {string} actionId
   * @param {{ holdMs?: number|null }} [meta]
   */
  function onAction(actionId) {
    if (actionId === "walk") {
      walking = true;
      return;
    }
    if (walking) {
      walking = false;
      requestWalkStop();
    }
  }

  /**
   * 主进程发来 walk-end（到边 / 走完 / 被停）时调用：把动作收回来。
   * @param {"time"|"edge"|"stopped"|"drag"} [reason]
   */
  function noteWalkEnd(reason) {
    if (motion.getAction?.() !== "walk") return;
    walking = false;
    if (reason === "stopped" || reason === "drag") return;
    motion.setContext?.("");
    if (reason === "edge") {
      if (typeof motion.playBehavior === "function") {
        motion.playBehavior("settleEdge", { force: true });
      } else {
        motion.play("idle", { force: true, fromIdle: true });
      }
      return;
    }
    if (typeof motion.playBehavior === "function") {
      motion.playBehavior("settle", { force: true });
    } else {
      motion.play("idle", { force: true, fromIdle: true });
    }
  }

  /**
   * 选方向与时长：只做水平行走。靠边时朝屏幕里有空间的一侧走；
   * 时长按可用空间封顶，避免走到屏幕边缘被硬挡住。
   * @param {number} preferredDir
   * @param {number} speed
   * @param {number} duration
   */
  async function resolveWalkPlan(preferredDir, speed, duration) {
    let dir = preferredDir === -1 ? -1 : 1;
    let ms = duration;

    try {
      if (getBounds && getWorkArea) {
        const [bounds, area] = await Promise.all([getBounds(), getWorkArea()]);
        if (bounds && area) {
          const leftRoom = Math.max(0, bounds.x - area.x - EDGE_MARGIN_PX);
          const rightRoom = Math.max(
            0,
            area.x + area.width - (bounds.x + bounds.width) - EDGE_MARGIN_PX,
          );

          // 靠边就朝里走
          if (leftRoom < MIN_ROOM_PX && rightRoom >= MIN_ROOM_PX) dir = 1;
          else if (rightRoom < MIN_ROOM_PX && leftRoom >= MIN_ROOM_PX) dir = -1;

          const room = dir < 0 ? leftRoom : rightRoom;
          if (room < MIN_ROOM_PX) {
            // 两边都挤：放弃这次行走（宁可原地小跳，也不贴着屏幕边“原地踏步”）
            return { dir, duration: 0, room: 0 };
          }
          // 缓动会损失约 18% 的距离，按 room 反推最长时长
          const maxMs = Math.max(700, (room / (speed * 0.82)) * 1000);
          ms = Math.min(ms, maxMs);
        }
      }
    } catch {
      // offline / no petApi — keep random dir
    }

    return { dir, duration: ms, room: 999 };
  }

  /**
   * Plan a walk along the ground (horizontal only).
   * @param {{ force?: boolean, preferDir?: number|null, zoneId?: string|null }} [opts]
   *   force=true: user menu — ignore auto-roam/sleep gates
   */
  async function planWalk(opts = {}) {
    const force = Boolean(opts.force);
    if (force) {
      if (isHardBlocked()) return false;
    } else if (!canAutoRoam()) {
      return false;
    }

    const facing = motion.getFacing?.();
    const preferredDir =
      opts.preferDir === 1 || opts.preferDir === -1
        ? opts.preferDir
        : facing === "left"
          ? -1
          : 1;
    let duration = WALK_MS_MIN + Math.random() * (WALK_MS_MAX - WALK_MS_MIN);
    const speed = WALK_SPEED_MIN + Math.random() * (WALK_SPEED_MAX - WALK_SPEED_MIN);

    // Corner walks are slightly shorter (before room clamp).
    const zoneId = opts.zoneId || null;
    if (zoneId && String(zoneId).startsWith("corner")) {
      duration *= 0.8;
    }

    const plan = await resolveWalkPlan(preferredDir, speed, duration);
    // Re-check after await: user may have started a drag.
    if (force ? isHardBlocked() : !canAutoRoam()) return false;
    if (!plan.room) return false;

    const dir = plan.dir;
    duration = plan.duration;
    const holdMs = Math.max(700, Math.round(duration));

    // 先让主进程开始位移；被拒绝（不在底面 / 拖拽中 / 贴边）就不播走路动画
    let res = null;
    try {
      res = await Promise.resolve(
        walk?.({ dir, speed, duration: holdMs }) ?? null,
      );
    } catch {
      res = null;
    }
    if (res && res.ok === false) return false;
    if (force ? isHardBlocked() : !canAutoRoam()) {
      requestWalkStop();
      return false;
    }

    motion.setFacing(dir);
    // Clear sleep / sit context so fallback after walk is idle, not sleep.
    motion.setContext?.("");
    motion.lockFor?.(holdMs + 200);
    motion.play("walk", { force: true, holdMs });
    walking = true;
    try {
      onRoamStart?.("walk");
    } catch {
      /* ignore */
    }
    return true;
  }

  /**
   * Happy hop in place — plays the hop clip without moving the window.
   * @param {{ force?: boolean }} [opts]
   */
  function planHop(opts = {}) {
    const force = Boolean(opts.force);
    if (force) {
      if (isHardBlocked()) return false;
    } else if (!canAutoRoam()) {
      return false;
    }

    motion.setContext?.("");
    motion.lockFor?.(1200);
    motion.play("hop", { force: true, holdMs: 1400 });
    try {
      onRoamStart?.("hop");
    } catch {
      /* ignore */
    }
    return true;
  }

  function scheduleRoam() {
    clearRoamTimer();
    if (!enabled) return;
    const wait = ROAM_MIN_MS + Math.random() * (ROAM_MAX_MS - ROAM_MIN_MS);
    roamTimer = setTimeout(() => {
      void tryRoam();
    }, wait);
  }

  async function tryRoam() {
    roamTimer = null;
    if (!enabled) return;

    if (!canAutoRoam()) {
      scheduleRoam();
      return;
    }

    let bias = {
      roamChanceMul: 1,
      walkVsHop: WALK_VS_HOP,
      preferDir: null,
      zoneId: null,
    };
    if (typeof getRoamBias === "function") {
      try {
        const b = await getRoamBias({ ensureFresh: true });
        if (b) {
          bias = {
            roamChanceMul: Number(b.roamChanceMul) > 0 ? Number(b.roamChanceMul) : 1,
            walkVsHop:
              Number(b.walkVsHop) > 0 && Number(b.walkVsHop) <= 1
                ? Number(b.walkVsHop)
                : WALK_VS_HOP,
            preferDir: b.preferDir === 1 || b.preferDir === -1 ? b.preferDir : null,
            zoneId: b.zoneId || null,
          };
        }
      } catch {
        /* keep defaults */
      }
    }

    // Post-await guards
    if (!canAutoRoam() || isHardBlocked()) {
      scheduleRoam();
      return;
    }

    const chance = ROAM_CHANCE * bias.roamChanceMul;
    if (Math.random() < chance) {
      const act = motion.getAction?.();
      // Don't interrupt talk / celebrate / sit mid-clip — only roam from calm states.
      if (isCalmAction(act)) {
        if (Math.random() < bias.walkVsHop) {
          const ok = await planWalk({
            force: false,
            preferDir: bias.preferDir,
            zoneId: bias.zoneId,
          });
          // 贴边没地方走：改成原地小跳（总比什么都不做好）
          if (!ok && canAutoRoam() && isCalmAction(motion.getAction?.())) {
            planHop({ force: false });
          }
        } else {
          planHop({ force: false });
        }
      }
    }

    scheduleRoam();
  }

  function start() {
    enabled = true;
    scheduleRoam();
  }

  function stop() {
    enabled = false;
    clearRoamTimer();
    if (walking) {
      walking = false;
      requestWalkStop();
    }
  }

  /** Pause planner + locomotion (user dragging). */
  function pause() {
    clearRoamTimer();
    if (walking) {
      walking = false;
      requestWalkStop();
    }
  }

  /** Resume after drag / interaction. */
  function resume() {
    if (!enabled) return;
    scheduleRoam();
  }

  return {
    start,
    stop,
    pause,
    resume,
    onAction,
    noteWalkEnd,
    planWalk,
    planHop,
  };
}
