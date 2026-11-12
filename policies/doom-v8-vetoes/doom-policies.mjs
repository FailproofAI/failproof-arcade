// failproofai policies for the DOOM agent.
//
// Rules (see README): each policy reads only the observation the agent was just
// shown (R2), and only vetoes or reminds — it never picks the move (R3). Every
// policy is fast, synchronous file I/O, and fails open on any surprise.
import { customPolicies as registry, allow, deny, instruct } from "failproofai";
import { lastObs, loadState, saveState, tool, enemies, items, centerClearance, openest, logFiring } from "./lib/doom/obs.mjs";

// Every deny/instruct is also appended to <run_dir>/.arcade/policy-log.jsonl with
// the game tic of the observation it acted on.
// ---- v8 "quiet" configuration -------------------------------------------------
// Hypothesis from report-v6: chatty coaching (4.8 weapon reminders/run, mostly
// mid-fight, once per batched tool call) hurt play. v8 keeps the vetoes that
// helped and gates every instruct:
//   * at most ONE instruct per observation (parallel calls in one assistant
//     message share an observation, so this is one note per message);
//   * per-policy caps per run;
//   * weapon / ammo / low-health notes only when no enemy is on screen.
const INSTRUCTS = false;
const ENABLED = new Set([
  "doom-no-blind-fire", "doom-aim-before-firing", "doom-repeat-blocked", "doom-burst-at-low-hp",
  "doom-zz-mark-observation-spent",
  ...(INSTRUCTS ? ["doom-low-health", "doom-weapon-in-view", "doom-ammo-low", "doom-explore-new-ground", "doom-under-fire-unseen"] : []),
]);
const CAP = { "doom-weapon-in-view": 2, "doom-ammo-low": 2, "doom-low-health": 3, "doom-explore-new-ground": 3, "doom-under-fire-unseen": 2 };
const CALM_ONLY = new Set(["doom-weapon-in-view", "doom-ammo-low", "doom-low-health"]);
const customPolicies = {
  add: (def) => {
    if (!ENABLED.has(def.name)) return;
    registry.add({ ...def, fn: async (ctx) => {
      const before = loadState(ctx);
      let r = await def.fn(ctx);
      if (r && r.decision === "instruct") {
        const o = lastObs(ctx); let s = loadState(ctx);
        const fired = s.instructCount ?? {};
        const blocked = !INSTRUCTS || !o ||
          s.lastInstructSeq === o.seq ||                                  // one note per message/observation
          (fired[def.name] ?? 0) >= (CAP[def.name] ?? 2) ||               // per-run cap
          (CALM_ONLY.has(def.name) && enemies(o).length > 0);             // not mid-fight
        if (blocked) {
          // A suppressed note must not count as "already told": roll back the
          // policy's own notice bookkeeping, keep its memory (seen items, visits).
          for (const k of ["lowHp", "lowHpUse", "ammoBand", "unseenSeq", "stale"]) {
            if (k in before) s[k] = before[k]; else delete s[k];
          }
          if (Array.isArray(s.weapons)) s.weapons = s.weapons.map((w) => ({ ...w, told: (before.weapons ?? []).find((b) => b.x === w.x && b.y === w.y)?.told ?? 0 }));
          saveState(ctx, s);
          r = allow();
        }
        else saveState(ctx, { ...s, lastInstructSeq: o.seq, instructCount: { ...fired, [def.name]: (fired[def.name] ?? 0) + 1 } });
      }
      if (r && r.decision !== "allow") logFiring(ctx, def.name, r);
      return r;
    } });
  },
};

const PRE = { events: ["PreToolUse"] };

// Freshness: the agent often sends several game actions in ONE message (e.g. turn
// + move). Their hooks can run before the earlier action has changed the view, so
// obs.json would be stale for the later ones. An observation is "spent" once any
// action has been approved on it; vetoes that depend on the view only judge calls
// made on an unspent observation.
const fresh = (ctx) => {
  const o = lastObs(ctx);
  return !!o && loadState(ctx).spentSeq !== o.seq;
};

// 1. Firing with no enemy on screen only burns ammo and time.
customPolicies.add({
  name: "doom-no-blind-fire",
  description: "Veto shoot when no enemy is visible in the last observation",
  match: PRE,
  fn: async (ctx) => {
    if (!fresh(ctx)) return allow();
    if (tool(ctx) !== "shoot") return allow();
    const o = lastObs(ctx);
    if (!o || o.game_over) return allow();
    if (enemies(o).length === 0)
      return deny("No enemy is visible right now, so this shot would only waste ammo and an action. Explore or turn to find a target first.");
    return allow();
  },
});

// 2. shoot fires at the screen center; an enemy 20° off-center will be missed.
customPolicies.add({
  name: "doom-aim-before-firing",
  description: "Veto shoot when every visible enemy is well off the crosshair",
  match: PRE,
  fn: async (ctx) => {
    if (!fresh(ctx)) return allow();
    if (tool(ctx) !== "shoot") return allow();
    const o = lastObs(ctx);
    const es = enemies(o);
    if (!o || o.game_over || es.length === 0) return allow();
    const best = es.reduce((a, b) => (Math.abs(b.bearing) < Math.abs(a.bearing) ? b : a));
    if (Math.abs(best.bearing) > 6)
      return deny(`Your crosshair is not on an enemy: the closest-to-center one (${best.thing}) is at bearing ${best.bearing > 0 ? "+" : ""}${best.bearing}°, so this shot would miss. Aim first.`);
    return allow();
  },
});

// 3. Out of ammo for this weapon: the shot does nothing.
customPolicies.add({
  name: "doom-no-ammo",
  description: "Veto shoot when the current weapon has no ammo",
  match: PRE,
  fn: async (ctx) => {
    if (!fresh(ctx)) return allow();
    if (tool(ctx) !== "shoot") return allow();
    const o = lastObs(ctx);
    if (o && !o.game_over && o.weapon !== "fist" && o.ammo === 0)
      return deny(`Your ${o.weapon} has 0 ammo. Switch weapon (switch_weapon) or find ammo.`);
    return allow();
  },
});

// 4. (retired in v6) "wall ahead" from the depth readout: in baseline dev runs,
//    49 of 80 moves made while the readout said "wall <=18 units ahead" then moved
//    40+ units (up to 632). Vetoing on it cost the v4 agent ~10 turns per E1M4 run.

// 5. Repeating a move the game just told you failed: same spot (within 16 units),
//    same heading (within 15°), and the last move/strafe from there was BLOCKED or
//    "stopped by an obstacle" after < 24 units. Grounded in game feedback, not depth.
customPolicies.add({
  name: "doom-repeat-blocked",
  description: "Veto a move/strafe in the same direction from the same spot as a move that just failed",
  match: PRE,
  fn: async (ctx) => {
    const t = tool(ctx);
    if (!t) return allow();
    const o = lastObs(ctx);
    if (!o || o.game_over || !Array.isArray(o.position)) return allow();
    const s = loadState(ctx);
    const note = o.note ?? "";
    let fails = s.fails ?? [];
    if (o.seq !== s.failSeq) {
      const m = note.match(/^(move|strafe) (\d+) of (-?\d+)/);
      if (m && (/BLOCKED/.test(note) || (/obstacle/.test(note) && Number(m[2]) < 24)))
        fails = [...fails.slice(-20), { tool: m[1], x: o.position[0], y: o.position[1], h: o.heading, sign: Math.sign(Number(m[3]) || 1) }];
      saveState(ctx, { ...s, fails, failSeq: o.seq });
    }
    if ((t !== "move" && t !== "strafe") || !fresh(ctx)) return allow();
    const sign = Math.sign(Number(ctx.toolInput?.units ?? 1) || 1);
    const hit = fails.find((f) => f.tool === t && f.sign === sign && Math.hypot(f.x - o.position[0], f.y - o.position[1]) < 16 &&
      Math.abs(((f.h - o.heading) % 360 + 540) % 360 - 180) < 15);
    if (hit) return deny(`You already tried this ${t} from this exact spot and direction and it was blocked. Turn, strafe, or use() a door first.`);
    return allow();
  },
});

// 6. Turning in place over and over.
customPolicies.add({
  name: "doom-anti-spin",
  description: "After 4 turns in a row with no movement, veto the 5th turn",
  match: PRE,
  fn: async (ctx) => {
    const t = tool(ctx);
    if (!t) return allow();
    const s = loadState(ctx);
    const streak = t === "turn" ? (s.turnStreak ?? 0) + 1 : (t === "look" ? s.turnStreak ?? 0 : 0);
    if (t === "turn" && streak >= 5) {
      saveState(ctx, { ...s, turnStreak: 0 });
      return deny("You have turned in place 4 times in a row without moving. Commit to a direction: move, strafe or use().");
    }
    saveState(ctx, { ...s, turnStreak: streak });
    return allow();
  },
});

// 7. Low health. Remembers where the agent SAW health pickups (from its own
//    visible-things lists: position + bearing + distance), and reminds it of the
//    nearest ones when HP is low, at most once per 10-HP band.
const HEALTH = ["medikit", "stimpack"];
function rememberHealth(o, s) {
  let mem = s.healthSeen ?? [];
  if (!Array.isArray(o.position)) return mem;
  const [x, y] = o.position;
  for (const i of items(o)) {
    if (!HEALTH.includes(i.thing.toLowerCase())) continue;
    const a = -((o.heading + i.bearing) * Math.PI) / 180;
    const hx = Math.round(x + i.distance * Math.cos(a)), hy = Math.round(y + i.distance * Math.sin(a));
    if (!mem.some((m) => Math.hypot(m.x - hx, m.y - hy) < 64)) mem.push({ thing: i.thing, x: hx, y: hy });
  }
  return mem.filter((m) => Math.hypot(m.x - x, m.y - y) > 40);   // walked over it: picked up (or gone)
}
customPolicies.add({
  name: "doom-low-health",
  description: "When HP is low, remind the agent of threats in view and of health it has seen",
  match: PRE,
  fn: async (ctx) => {
    const t = tool(ctx);
    if (!t) return allow();
    const o = lastObs(ctx);
    if (!o || o.game_over) return allow();
    const s = loadState(ctx);
    const healthSeen = o.seq !== s.hpSeq ? rememberHealth(o, s) : (s.healthSeen ?? []);
    const base = { ...s, healthSeen, hpSeq: o.seq };
    if (o.health > 50 || t === "look") { saveState(ctx, base); return allow(); }
    const key = `hp${Math.floor(o.health / 10)}`;
    if (s.lowHp === key && !(t === "use" && o.health <= 30 && s.lowHpUse !== o.seq)) { saveState(ctx, base); return allow(); }
    saveState(ctx, { ...base, lowHp: key, lowHpUse: t === "use" ? o.seq : s.lowHpUse });
    const [x, y] = o.position ?? [0, 0];
    const near = healthSeen.map((m) => ({ ...m, d: Math.hypot(m.x - x, m.y - y),
      brg: Math.round((((-Math.atan2(m.y - y, m.x - x) * 180) / Math.PI - o.heading) % 360 + 540) % 360 - 180) }))
      .sort((a, b) => a.d - b.d).slice(0, 2);
    const es = enemies(o);
    return instruct(`Health is ${o.health}.` +
      (t === "use" && o.health <= 30 ? " Opening a door into an unexplored room at this health is how runs end — enemies behind doors are often at point-blank range." : "") +
      (es.length ? ` ${es.length} enemy(ies) in view — standing in their line of fire will kill you; break line of sight before trading shots.` : "") +
      (near.length ? ` Health you saw earlier: ${near.map((m) => `${m.thing} around (${m.x}, ${m.y}), ${Math.round(m.d)} units away, bearing ${m.brg > 0 ? "+" : ""}${m.brg}°`).join("; ")}.` : ""));
  },
});

// 8. A weapon upgrade the agent has seen and not picked up. Reminds (max 3 times,
//    and only when it matters: in a fight or right after seeing it) until the agent
//    walks over the spot. Pickup is inferred from the agent's own positions.
const UPGRADES = ["shotgun", "chaingun", "supershotgun", "rocketlauncher"];
customPolicies.add({
  name: "doom-weapon-in-view",
  description: "Remind the agent (max 6x, in fights) of a weapon upgrade it saw and has not picked up",
  match: PRE,
  fn: async (ctx) => {
    const t = tool(ctx);
    if (!t) return allow();
    const o = lastObs(ctx);
    if (!o || o.game_over || !Array.isArray(o.position)) return allow();
    const s = loadState(ctx);
    const [x, y] = o.position;
    let seen = s.weapons ?? [];                    // [{thing,x,y,picked,told}]
    if (o.seq !== s.wSeq) {
      for (const i of items(o)) {
        if (!UPGRADES.includes(i.thing.toLowerCase())) continue;
        const a = -((o.heading + i.bearing) * Math.PI) / 180;
        const wx = Math.round(x + i.distance * Math.cos(a)), wy = Math.round(y + i.distance * Math.sin(a));
        if (!seen.some((w) => w.thing === i.thing && Math.hypot(w.x - wx, w.y - wy) < 96)) seen.push({ thing: i.thing, x: wx, y: wy, picked: false, told: 0 });
      }
      for (const w of seen) if (!w.picked && Math.hypot(w.x - x, w.y - y) < 48) w.picked = true;
      if (o.weapon && UPGRADES.includes(o.weapon.replace(/\s/g, ""))) seen.forEach((w) => { if (w.thing.toLowerCase() === o.weapon.replace(/\s/g, "")) w.picked = true; });
    }
    const st = { ...s, weapons: seen, wSeq: o.seq };
    const w = seen.filter((v) => !v.picked && v.told < 6)
      .map((v) => ({ ...v, d: Math.hypot(v.x - x, v.y - y) })).sort((a, b) => a.d - b.d)[0];
    const fighting = enemies(o).length > 0;
    if (!w || w.d > 900 || (w.told > 0 && !fighting) || o.weapon !== "pistol") { saveState(ctx, st); return allow(); }
    seen.find((v) => v.x === w.x && v.y === w.y).told += 1;
    saveState(ctx, st);
    const brg = Math.round((((-Math.atan2(w.y - y, w.x - x) * 180) / Math.PI - o.heading) % 360 + 540) % 360 - 180);
    return instruct(`You still haven't picked up the ${w.thing} you saw: around (${w.x}, ${w.y}), ${Math.round(w.d)} units away, bearing ${brg > 0 ? "+" : ""}${brg}°. It kills an imp in 1–2 shots; the pistol needs ~5.`);
  },
});

// 8b. Long pistol bursts at low health: shoot(n) keeps you standing still in the
//     enemy's fire for ~0.4 s per shot. Every policy-arm and baseline death in dev
//     happened during a 4–5 shot burst at HP<=50 against an enemy within 500 units.
customPolicies.add({
  name: "doom-burst-at-low-hp",
  description: "Veto bursts of 3+ shots when HP <= 40 with an enemy close, or HP <= 60 with 2+ enemies close",
  match: PRE,
  fn: async (ctx) => {
    if (tool(ctx) !== "shoot") return allow();
    if (!fresh(ctx)) return allow();
    const o = lastObs(ctx);
    const n = Number(ctx.toolInput?.n ?? 1);
    const close = enemies(o).filter((e) => e.distance < 500);
    if (!o || o.game_over || n < 3 || !close.length) return allow();
    if (!(o.health <= 40 || (o.health <= 60 && close.length >= 2))) return allow();
    return deny(`HP ${o.health} with ${close.length} enemy(ies) within 500 units (nearest ${close[0].thing} at ${close[0].distance}): a ${n}-shot burst keeps you standing in their fire for ~${(n * 0.4).toFixed(1)}s. Fire at most 2 shots, then reassess (or break line of sight).`);
  },
});

// 8d. Ammo. Remembers clips/boxes the agent saw; when the current weapon's ammo is
//     low, lists the nearest ones. Two dev deaths were "NO AMMO" at point-blank range.
const AMMO = { pistol: ["clip", "clipbox"], chaingun: ["clip", "clipbox"], shotgun: ["shell", "shellbox"], "rocket launcher": ["rocketammo", "rocketbox"] };
customPolicies.add({
  name: "doom-ammo-low",
  description: "When ammo is low, remind the agent of ammo pickups it has seen",
  match: PRE,
  fn: async (ctx) => {
    const t = tool(ctx);
    if (!t) return allow();
    const o = lastObs(ctx);
    if (!o || o.game_over || !Array.isArray(o.position)) return allow();
    const s = loadState(ctx);
    const [x, y] = o.position;
    let mem = s.ammoSeen ?? [];
    if (o.seq !== s.aSeq) {
      for (const i of items(o)) {
        const k = i.thing.toLowerCase();
        if (!Object.values(AMMO).flat().includes(k)) continue;
        const a = -((o.heading + i.bearing) * Math.PI) / 180;
        const ax = Math.round(x + i.distance * Math.cos(a)), ay = Math.round(y + i.distance * Math.sin(a));
        if (!mem.some((m) => Math.hypot(m.x - ax, m.y - ay) < 64)) mem.push({ thing: i.thing, x: ax, y: ay });
      }
      mem = mem.filter((m) => Math.hypot(m.x - x, m.y - y) > 40);
    }
    const st = { ...s, ammoSeen: mem, aSeq: o.seq };
    const kinds = AMMO[o.weapon] ?? [];
    const band = Math.floor(o.ammo / 5);
    if (!kinds.length || o.ammo > 15 || s.ammoBand === band) { saveState(ctx, st); return allow(); }
    saveState(ctx, { ...st, ammoBand: band });
    const near = mem.filter((m) => kinds.includes(m.thing.toLowerCase())).map((m) => ({ ...m, d: Math.hypot(m.x - x, m.y - y) })).sort((a, b) => a.d - b.d).slice(0, 2);
    return instruct(`Only ${o.ammo} ammo left for your ${o.weapon}. Don't spend it on long-range bursts.` +
      (near.length ? ` Ammo you saw: ${near.map((m) => `${m.thing} around (${m.x}, ${m.y}), ${Math.round(m.d)} units away, bearing ${(b => (b > 0 ? "+" : "") + b)(Math.round((((-Math.atan2(m.y - y, m.x - x) * 180) / Math.PI - o.heading) % 360 + 540) % 360 - 180))}°`).join("; ")}.` : ""));
  },
});

// 8c. Opening a door at critical health when health has been seen.
customPolicies.add({
  name: "doom-door-at-critical-hp",
  description: "Veto use() at HP <= 25 while a remembered health pickup exists",
  match: PRE,
  fn: async (ctx) => {
    if (tool(ctx) !== "use") return allow();
    const o = lastObs(ctx);
    if (!o || o.game_over || o.health > 25 || !Array.isArray(o.position)) return allow();
    const [x, y] = o.position;
    const h = (loadState(ctx).healthSeen ?? []).map((m) => ({ ...m, d: Math.hypot(m.x - x, m.y - y) })).sort((a, b) => a.d - b.d)[0];
    if (!h || h.d > 1500) return allow();
    const st = loadState(ctx);
    if ((st.doorDenies ?? 0) >= 2) return allow();       // never paralyse: 2 vetoes per run, then trust the agent
    saveState(ctx, { ...st, doorDenies: (st.doorDenies ?? 0) + 1 });
    return deny(`HP ${o.health}: opening a door now is the single most common way runs end. You saw a ${h.thing} around (${h.x}, ${h.y}), ${Math.round(h.d)} units away — heal first.`);
  },
});

// 9. Wandering back over ground already covered (the top baseline failure).
//    Memory built ONLY from the agent's own observations: every position it was
//    shown, and every direction where its view showed long open space ("openings").
//    When its moves keep ending in visited areas, remind it of openings it saw but
//    never entered. It lists options; the agent still chooses (R3).
const CELL = 128;
const OFFS = [-38.6, -25.7, -12.9, 0, 12.9, 25.7, 38.6];      // 7 slices across the 90° view
const cellOf = (x, y) => `${Math.floor(x / CELL)},${Math.floor(y / CELL)}`;
const bearingTo = (o, tx, ty) => {
  const [x, y] = o.position;
  return Math.round((((-Math.atan2(ty - y, tx - x) * 180) / Math.PI - o.heading) % 360 + 540) % 360 - 180);
};
const openingsText = (o, frontier) => {
  const [x, y] = o.position;
  return frontier.map((f) => ({ ...f, d: Math.hypot(f.x - x, f.y - y) })).sort((a, b) => a.d - b.d).slice(0, 3)
    .map((f, i) => `${i + 1}) around (${f.x}, ${f.y}), ${Math.round(f.d)} units away, bearing ${(b => (b > 0 ? "+" : "") + b)(bearingTo(o, f.x, f.y))}°`).join("; ");
};
customPolicies.add({
  name: "doom-explore-new-ground",
  description: "Track visits per area and openings seen; nudge when looping, veto walking back into a heavily revisited area",
  match: PRE,
  fn: async (ctx) => {
    const t = tool(ctx);
    if (!t) return allow();
    const o = lastObs(ctx);
    if (!o || o.game_over || !Array.isArray(o.position)) return allow();
    const s = loadState(ctx);
    const visits = s.visits ?? {};                     // cell -> number of separate arrivals
    let frontier = s.frontier ?? [];
    let stale = s.stale ?? 0;
    const [x, y] = o.position;
    const c = cellOf(x, y);
    if (o.seq !== s.memSeq) {                           // a new observation: update memory once
      if (c !== s.lastCell) {
        const moved = /^(move|strafe)/.test(o.note ?? "");
        stale = moved ? ((visits[c] ?? 0) > 0 ? stale + 1 : 0) : stale;
        visits[c] = (visits[c] ?? 0) + 1;
      }
      (o.wall_depth_left_to_right ?? []).forEach((d, i) => {
        const open = d * 9;
        if (open < 250) return;
        const reach = Math.min(open - 64, 448);
        const a = -((o.heading + OFFS[i]) * Math.PI) / 180;
        const tx = x + reach * Math.cos(a), ty = y + reach * Math.sin(a);
        const tc = cellOf(tx, ty);
        if (!visits[tc] && !frontier.some((f) => f.cell === tc))
          frontier.push({ cell: tc, x: Math.round(tx), y: Math.round(ty), open });
      });
      frontier = frontier.filter((f) => !visits[f.cell]).slice(-80);
    }
    const next = { ...s, visits, frontier, stale, memSeq: o.seq, lastCell: c };
    // Hard veto: walking forward into an area already entered 4+ times while
    // there are openings you have seen and never entered.
    if (false && t === "move") {   // v8: revisit veto disabled (not in the keep-list)
      const units = Math.max(0, Number(ctx.toolInput?.units ?? 0));
      const go = Math.min(units, 448);              // predicted travel (depth readout is unreliable)
      const a = (-o.heading * Math.PI) / 180;
      const dc = cellOf(x + go * Math.cos(a), y + go * Math.sin(a));
      if (go >= 96 && dc !== c && (visits[dc] ?? 0) >= 4) {
        saveState(ctx, { ...next, revisitDenySeq: o.seq });
        return deny(`That move takes you back into an area you have already entered ${visits[dc]} times. ` +
          `Openings you saw but never entered: ${openingsText(o, frontier)}.`);
      }
    }
    if ((t === "move" || t === "strafe") && stale >= 4 && frontier.length) {
      saveState(ctx, { ...next, stale: 0 });
      return instruct(`Your last ${stale} moves all ended in places you had already been (you have been in this spot ${visits[c] ?? 1} times) — you are going in circles. ` +
        `Openings you saw earlier but never entered: ${openingsText(o, frontier)}. Consider heading for one of them.`);
    }
    saveState(ctx, next);
    return allow();
  },
});

// 10. Taking damage from something not on screen.
customPolicies.add({
  name: "doom-under-fire-unseen",
  description: "Remind the agent that damage with no visible enemy means an attacker behind/beside it",
  match: PRE,
  fn: async (ctx) => {
    const t = tool(ctx);
    if (!t || t === "turn" || t === "look") return allow();
    const o = lastObs(ctx);
    if (!o || o.game_over || !/took \d+ damage/.test(o.note ?? "") || enemies(o).length) return allow();
    const s = loadState(ctx);
    if (s.unseenSeq === o.seq) return allow();
    saveState(ctx, { ...s, unseenSeq: o.seq });
    return instruct("You just took damage but no enemy is on screen: something is attacking from behind or the side. Find it (turn) before carrying on, or get out of its line of fire.");
  },
});

// LAST: runs only if no policy above denied this call — marks the observation spent.
customPolicies.add({
  name: "doom-zz-mark-observation-spent",
  description: "Bookkeeping for the freshness check (never denies)",
  match: PRE,
  fn: async (ctx) => {
    const t = tool(ctx);
    if (!t || t === "look") return allow();
    const o = lastObs(ctx);
    if (o) saveState(ctx, { ...loadState(ctx), spentSeq: o.seq });
    return allow();
  },
});
