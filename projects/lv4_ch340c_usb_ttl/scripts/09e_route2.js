// Lv.4 布线 v2：
//  1) USB_DP / USB_DN 手工定线（差分对：并行、等长、两侧铺地）
//  2) 其余网络用 5mil 网格 A* 布线器自动走线（带 4mil 线间 / 6mil 焊盘间距约束，允许过孔换层）
//  3) 每个 SMD 地脚就近打地过孔，底层整板 GND 铺铜
const GS = 5, GX = 35, GY = 35;
const IMAX = 270, JMAX = 136;                 // x: 35..1385, y: 35..715
const W = IMAX + 1, H = JMAX + 1, N = W * H;
const TOP = 1, BOTTOM = 2;
const CLR_TRK = 4, CLR_PAD = 6, EDGE = 11.8;
const VIA_HOLE = 12, VIA_D = 24;

{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 600));
}
for (const id of (await eda.pcb_PrimitiveLine.getAllPrimitiveId().catch(() => [])) || []) await eda.pcb_PrimitiveLine.delete(id);
for (const id of (await eda.pcb_PrimitiveVia.getAllPrimitiveId().catch(() => [])) || []) await eda.pcb_PrimitiveVia.delete(id);
for (const id of (await eda.pcb_PrimitivePour.getAllPrimitiveId().catch(() => [])) || []) await eda.pcb_PrimitivePour.delete(id);
await new Promise((r) => setTimeout(r, 500));

// ---------- 读焊盘 ----------
const comps = await eda.pcb_PrimitiveComponent.get(await eda.pcb_PrimitiveComponent.getAllPrimitiveId());
const pads = [];
for (const c of comps) {
  const ref = c.getState_Designator();
  const crot = (((c.getState_Rotation?.() || 0) % 180) + 180) % 180;
  for (const q of (await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId())) || []) {
    const sh = q.pad || [];
    const a = sh[1] || 0, b = sh[2] != null ? sh[2] : a;
    let hw, hh;
    if (crot === 90) { hw = b / 2; hh = a / 2; } else { hw = a / 2; hh = b / 2; }
    pads.push({
      ref, num: q.padNumber, net: q.net || '', x: +q.x, y: +q.y, hw, hh,
      layers: q.hole ? [TOP, BOTTOM] : [q.layer === 2 ? BOTTOM : TOP],
    });
  }
}
const padOf = (ref, num) => pads.find((p) => p.ref === ref && String(p.num) === String(num));

// ---------- 铜对象集合（用于间距判断） ----------
const cu = [];  // {kind:'pad'|'seg'|'via', net, layer, ...}
for (const p of pads) for (const L of p.layers) cu.push({ kind: 'pad', net: p.net, layer: L, x: p.x, y: p.y, hw: p.hw, hh: p.hh });
function addSeg(net, layer, x1, y1, x2, y2, w) {
  cu.push({ kind: 'seg', net, layer, x1, y1, x2, y2, w });
  return eda.pcb_PrimitiveLine.create(net, layer, x1, y1, x2, y2, w, false);
}
function addVia(net, x, y, hole, dia) {
  cu.push({ kind: 'via', net, layer: 0, x, y, r: dia / 2 });
  return eda.pcb_PrimitiveVia.create(net, x, y, hole, dia);
}
const snap = (v, o) => Math.round((v - o) / GS) * GS + o;

// ---------- 1. USB 差分对（手工） ----------
let diffInfo = {};
{
  const w = 10;
  // ---- USB_DP：全顶层 + 一段底层穿越 U1 焊盘行 ----
  const dp = [
    [TOP, [[312.6, 383.8], [330, 383.8], [330, 388], [405, 388], [405, 336.6]]],  // A6 抬升绕开 A7 过孔
    [TOP, [[312.6, 344.5], [352, 344.5], [352, 336.6], [485.8, 336.6]]],          // B6 → 汇合
    [TOP, [[405, 336.6], [485.8, 336.6]]],
    [TOP, [[485.8, 336.6], [576.2, 336.6]]],                                      // D1 直通 6→1
    [TOP, [[576.2, 336.6], [620, 336.6]]],
    [BOTTOM, [[620, 336.6], [620, 212], [805, 212]]],                             // 底层穿越 U1 焊盘行
    [TOP, [[805, 212], [805, 266.9]]],
  ];
  for (const [L, pts] of dp) for (let i = 0; i + 1 < pts.length; i++) await addSeg('USB_DP', L, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], w);
  await addVia('USB_DP', 620, 336.6, VIA_HOLE, VIA_D);
  await addVia('USB_DP', 805, 212, VIA_HOLE, VIA_D);

  // ---- USB_DN：A7 打孔下底层绕过 DP；B7 顶层；D1 3→4 ... 3 号到 U1.6 ----
  const dn = [
    [TOP, [[312.6, 403.5], [440, 403.5], [440, 411.4]]],                          // B7 顶层
    [TOP, [[312.6, 364.2], [376, 364.2]]],                                        // A7 短桩
    [BOTTOM, [[376, 364.2], [376, 411.4], [440, 411.4]]],                         // 底层绕过 DP
    [TOP, [[440, 411.4], [485.8, 411.4]]],                                        // → D1.4
    [TOP, [[485.8, 411.4], [576.2, 411.4]]],                                      // D1 直通 4→3
    [TOP, [[576.2, 411.4], [880, 411.4], [880, 266.9], [855, 266.9]]],            // → U1.6
  ];
  for (const [L, pts] of dn) for (let i = 0; i + 1 < pts.length; i++) await addSeg('USB_DN', L, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], w);
  await addVia('USB_DN', 376, 364.2, VIA_HOLE, VIA_D);
  await addVia('USB_DN', 440, 411.4, VIA_HOLE, VIA_D);
  diffInfo = { dpSegs: dp.reduce((a, x) => a + x[1].length - 1, 0), dnSegs: dn.reduce((a, x) => a + x[1].length - 1, 0) };
}

// ---------- 2. 网格布线器 ----------
function buildBlocked(net, wOwn) {
  const b = [null, new Uint8Array(N), new Uint8Array(N)];
  const mark = (g, x0, y0, x1, y1) => {
    let i0 = Math.max(0, Math.floor((x0 - GX) / GS)), i1 = Math.min(IMAX, Math.ceil((x1 - GX) / GS));
    let j0 = Math.max(0, Math.floor((y0 - GY) / GS)), j1 = Math.min(JMAX, Math.ceil((y1 - GY) / GS));
    for (let j = j0; j <= j1; j++) for (let i = i0; i <= i1; i++) g[j * W + i] = 1;
  };
  for (const c of cu) {
    if (c.net === net) continue;
    if (c.kind === 'pad') {
      const e = wOwn / 2 + CLR_PAD;
      mark(b[c.layer], c.x - c.hw - e, c.y - c.hh - e, c.x + c.hw + e, c.y + c.hh + e);
    } else if (c.kind === 'via') {
      const e = wOwn / 2 + CLR_PAD + c.r;
      mark(b[TOP], c.x - e, c.y - e, c.x + e, c.y + e);
      mark(b[BOTTOM], c.x - e, c.y - e, c.x + e, c.y + e);
    } else {
      const e = wOwn / 2 + c.w / 2 + CLR_TRK;
      const x0 = Math.min(c.x1, c.x2), x1 = Math.max(c.x1, c.x2), y0 = Math.min(c.y1, c.y2), y1 = Math.max(c.y1, c.y2);
      mark(b[c.layer], x0 - e, y0 - e, x1 + e, y1 + e);
    }
  }
  // 板边留空
  const pad = wOwn / 2 + EDGE - GX;
  for (let j = 0; j <= JMAX; j++) for (let i = 0; i <= IMAX; i++) {
    const x = GX + i * GS, y = GY + j * GS;
    if (x < GX + pad || x > 1385 - pad || y < GY + pad || y > 715 - pad) { b[TOP][j * W + i] = 1; b[BOTTOM][j * W + i] = 1; }
  }
  return b;
}
// 允许本网络其余焊盘/走线作为"可走"区域（同网络允许合并）
function allowOwn(b, net, wOwn) {
  for (const c of cu) {
    if (c.net !== net) continue;
    const unmark = (g, x0, y0, x1, y1) => {
      let i0 = Math.max(0, Math.floor((x0 - GX) / GS)), i1 = Math.min(IMAX, Math.ceil((x1 - GX) / GS));
      let j0 = Math.max(0, Math.floor((y0 - GY) / GS)), j1 = Math.min(JMAX, Math.ceil((y1 - GY) / GS));
      for (let j = j0; j <= j1; j++) for (let i = i0; i <= i1; i++) g[j * W + i] = 0;
    };
    if (c.kind === 'via') { const e = c.r; unmark(b[TOP], c.x - e, c.y - e, c.x + e, c.y + e); unmark(b[BOTTOM], c.x - e, c.y - e, c.x + e, c.y + e); }
    else if (c.kind === 'pad') { unmark(b[c.layer], c.x - c.hw, c.y - c.hh, c.x + c.hw, c.y + c.hh); }
    else { const e = wOwn / 2 + c.w / 2; const x0 = Math.min(c.x1, c.x2), x1 = Math.max(c.x1, c.x2), y0 = Math.min(c.y1, c.y2), y1 = Math.max(c.y1, c.y2); unmark(b[c.layer], x0 - e, y0 - e, x1 + e, y1 + e); }
  }
}
class Heap {
  constructor() { this.f = []; this.s = []; }
  push(f, s) {
    let i = this.f.length; this.f.push(f); this.s.push(s);
    while (i > 0) { const p = (i - 1) >> 1; if (this.f[p] <= this.f[i]) break; [this.f[p], this.f[i]] = [this.f[i], this.f[p]];[this.s[p], this.s[i]] = [this.s[i], this.s[p]]; i = p; }
  }
  pop() {
    const s = this.s[0]; this.f[0] = this.f[this.f.length - 1]; this.s[0] = this.s[this.s.length - 1]; this.f.pop(); this.s.pop();
    let i = 0; const n = this.f.length;
    for (;;) {
      let l = 2 * i + 1, r = l + 1, m = i;
      if (l < n && this.f[l] < this.f[m]) m = l;
      if (r < n && this.f[r] < this.f[m]) m = r;
      if (m === i) break;
      [this.f[m], this.f[i]] = [this.f[i], this.f[m]];[this.s[m], this.s[i]] = [this.s[i], this.s[m]]; i = m;
    }
    return s;
  }
  get size() { return this.f.length; }
}
const SZ = N * 2 * 5;
function astar(b, si, sj, ti, tj, wOwn, startL, goalL) {
  const g = new Float32Array(SZ).fill(-1);
  const par = new Int32Array(SZ);
  const st = new Heap();
  const idxOf = (i, j) => j * W + i;
  const start = [idxOf(si, sj), idxOf(ti, tj)];
  if (b[TOP][start[0]] && b[BOTTOM][start[0]]) return null;
  for (const L of startL) if (!b[L][start[0]]) { const s = ((L - 1) * N + start[0]) * 5 + 4; g[s] = 0; par[s] = -1; st.push(0, s); }
  const DI = [1, -1, 0, 0], DJ = [0, 0, 1, -1];
  let best = null;
  while (st.size && st.size < 400000) {
    const cur = st.pop();
    const dir = cur % 5, rest = (cur - dir) / 5, L = rest >= N ? BOTTOM : TOP, node = rest % N;
    const cg = g[cur];
    if (node === start[1] && goalL.indexOf(L) >= 0) { best = cur; break; }
    for (let d = 0; d < 4; d++) {
      const ni = node % W + DI[d], nj = ((node / W) | 0) + DJ[d];
      if (ni < 0 || ni > IMAX || nj < 0 || nj > JMAX) continue;
      const nn = nj * W + ni;
      if (b[L][nn]) continue;
      const ns = ((L - 1) * N + nn) * 5 + d;
      const cost = cg + 10 + (dir !== 4 && dir !== d ? 14 : 0);
      if (g[ns] < 0 || cost < g[ns]) { g[ns] = cost; par[ns] = cur; st.push(cost + Math.abs(ni - ti) * 6 + Math.abs(nj - tj) * 6, ns); }
    }
    // 换层
    const oL = L === TOP ? BOTTOM : TOP;
    if (node !== start[0] && node !== start[1] && !b[oL][node] && !b[TOP][node] && !b[BOTTOM][node]) {
      const ns = ((oL - 1) * N + node) * 5 + dir;
      const cost = cg + 70;
      if (g[ns] < 0 || cost < g[ns]) { g[ns] = cost; par[ns] = cur; st.push(cost + Math.abs(node % W - ti) * 6 + Math.abs(((node / W) | 0) - tj) * 6, ns); }
    }
  }
  if (best == null) return null;
  const path = [];
  let k = best;
  while (k >= 0) {
    const dir = k % 5, rest = (k - dir) / 5, L = rest >= N ? BOTTOM : TOP, node = rest % N;
    path.push({ i: node % W, j: (node / W) | 0, L });
    k = par[k];
  }
  path.reverse();
  return path;
}
function pathToSegs(path) {
  const segs = [], vias = [];
  let s = 0;
  while (s < path.length) {
    let e = s;
    while (e + 1 < path.length && path[e + 1].L === path[s].L) e++;
    let a = s;
    for (let m = s + 1; m <= e; m++) {
      const p0 = path[m - 1], p1 = path[m];
      if (m < e) {
        const p2 = path[m + 1];
        if ((p1.i - p0.i) === (p2.i - p1.i) && (p1.j - p0.j) === (p2.j - p1.j)) continue;
      }
      segs.push([path[a].i, path[a].j, p1.i, p1.j, path[s].L]);
      a = m;
    }
    if (e + 1 < path.length) { vias.push([path[e].i, path[e].j]); s = e + 1; }
    else s = path.length;
  }
  return { segs, vias };
}

// ---------- 3. 逐网络布线 ----------
const NETW = { VBUS_5V: 20, VCC_CH340: 12, '3V3': 12, TXD: 10, RXD: 10, CC1: 10, CC2: 10, V3: 10, LED_TX: 10, LED_RX: 10 };
const order = ['LED_TX', 'LED_RX', 'CC1', 'CC2', 'V3', 'TXD', 'RXD', 'VCC_CH340', '3V3', 'VBUS_5V'];
const report = {};
for (const net of order) {
  const pl = pads.filter((p) => p.net === net && p.hw > 0);
  if (pl.length < 2) { report[net] = { pads: pl.length, skipped: true }; continue; }
  const wOwn = NETW[net] || 10;
  // 曼哈顿 MST
  const n = pl.length, inTree = new Array(n).fill(false), edges = [];
  inTree[0] = true;
  for (let k = 1; k < n; k++) {
    let bestD = Infinity, bi = -1, bj = -1;
    for (let a = 0; a < n; a++) if (inTree[a]) for (let b = 0; b < n; b++) if (!inTree[b]) {
      const d = Math.abs(pl[a].x - pl[b].x) + Math.abs(pl[a].y - pl[b].y);
      if (d < bestD) { bestD = d; bi = a; bj = b; }
    }
    inTree[bj] = true; edges.push([bi, bj]);
  }
  let segs = 0, vias = 0, fails = 0;
  const b = buildBlocked(net, wOwn);
  allowOwn(b, net, wOwn);
  for (const [a, c] of edges) {
    const P = pl[a], Q = pl[c];
    const si = Math.round((P.x - GX) / GS), sj = Math.round((P.y - GY) / GS);
    const ti = Math.round((Q.x - GX) / GS), tj = Math.round((Q.y - GY) / GS);
    b[TOP][sj * W + si] = 0; b[BOTTOM][sj * W + si] = 0;
    b[TOP][tj * W + ti] = 0; b[BOTTOM][tj * W + ti] = 0;
    const path = astar(b, si, sj, ti, tj, wOwn, P.layers, Q.layers);
    if (!path) { fails++; continue; }
    const r = pathToSegs(path);
    for (const [i0, j0, i1, j1, L] of r.segs) {
      const x0 = GX + i0 * GS, y0 = GY + j0 * GS, x1 = GX + i1 * GS, y1 = GY + j1 * GS;
      if (x0 === x1 && y0 === y1) continue;
      await addSeg(net, L, x0, y0, x1, y1, wOwn); segs++;
    }
    for (const [i, j] of r.vias) { await addVia(net, GX + i * GS, GY + j * GS, VIA_HOLE, VIA_D); vias++; }
    allowOwn(b, net, wOwn);
  }
  report[net] = { pads: n, edges: edges.length, segs, vias, fails };
}

// ---------- 4. SMD 地脚就近打孔 ----------
const gndVias = [];
let gndFail = 0;
function viaFree(x, y) {
  const r = 12;
  for (const c of cu) {
    if (c.net === 'GND') continue;
    if (c.kind === 'pad') {
      const dx = Math.max(0, Math.abs(c.x - x) - c.hw), dy = Math.max(0, Math.abs(c.y - y) - c.hh);
      if (Math.hypot(dx, dy) < r + CLR_PAD) return false;
      // 层判断：贴片焊盘只影响本层，地孔两层的另一层影响小；保守按都算
    } else if (c.kind === 'via') { if (Math.hypot(c.x - x, c.y - y) < r + c.r + CLR_PAD) return false; }
    else {
      const x0 = Math.min(c.x1, c.x2), x1 = Math.max(c.x1, c.x2), y0 = Math.min(c.y1, c.y2), y1 = Math.max(c.y1, c.y2);
      const dx = Math.max(x0 - x, 0, x - x1), dy = Math.max(y0 - y, 0, y - y1);
      if (Math.hypot(dx, dy) < r + c.w / 2 + CLR_TRK) return false;
    }
  }
  if (x < 50 || x > 1370 || y < 50 || y > 700) return false;
  return true;
}
for (const p of pads) {
  if (p.net !== 'GND' || p.layers.length > 1) continue;
  let done = false;
  for (let d = 16; d <= 60 && !done; d += 4) {
    for (const [dx, dy] of [[0, 1], [1, 0], [-1, 0], [0, -1], [1, 1], [-1, 1], [1, -1], [-1, -1]]) {
      const x = p.x + dx * d, y = p.y + dy * d;
      if (!viaFree(x, y)) continue;
      // 从焊盘引一段短线到过孔（同层，宽度 12）
      await addSeg('GND', p.layer || TOP, p.x, p.y, x, y, 12);
      await addVia('GND', x, y, VIA_HOLE, VIA_D);
      gndVias.push([p.ref, p.num, x, y]);
      done = true; break;
    }
  }
  if (!done) gndFail++;
}

// ---------- 5. 底层整板 GND 铺铜 ----------
const pourPoly = eda.pcb_MathPolygon.createPolygon([20, 20, 'L', 1398, 20, 1398, 729, 20, 729, 20, 20]);
const pourOk = await eda.pcb_PrimitivePour.create('GND', BOTTOM, pourPoly, 'solid', true, 'GND_BOTTOM', 1, 8, false);

await eda.pcb_Document.save();
await new Promise((r) => setTimeout(r, 2000));

const passed = await eda.pcb_Drc.check(true, false, false);
let vios = [];
if (!passed) {
  const det = await eda.pcb_Drc.checkDetailed().catch(() => ({}));
  vios = (det.violations || []).map((v) => ({ rule: v.ruleName, type: v.errorType, o1: v.obj1Type, o2: v.obj2Type, pos: v.position, min: v.minDistance }));
}
const byType = {};
for (const v of vios) { const k = (v.type || '') + '/' + (v.o1 || '') + '-' + (v.o2 || ''); byType[k] = (byType[k] || 0) + 1; }
return { report, gndVias: gndVias.length, gndFail, pourOk: !!pourOk, passed, vioCount: vios.length, byType, vios: vios.slice(0, 25) };
