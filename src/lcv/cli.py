"""lcv 命令行入口：graph build / check / fix / diff / rollback。

三个子命令族对应闭环：
  lcv graph build <file|cli>        构图并落盘快照
  lcv check ddr-skew|impedance|return-path|diff-pair  核查出报告
  lcv fix ddr-skew|return-path      修复（--dry-run / --commit）
  lcv diff <before.json> <after.json>
  lcv rollback --to <hash>

所有输出 JSON 写到 outputs/，可复现、可比对。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .graph.builder import build_from_file
from .graph.model import SemanticGraph
from .tx import Transaction, FixOp
from .solvers.ddr import (
    extract_byte_lanes, check_skew, ddr_report, fix_skew,
)
from .solvers.impedance import solve_stackup_report
from .solvers.returnpath import scan_return_path, inject_split_fault
from .solvers.si import si_report
from .solvers.pdn import pdn_report, Capacitor
from .solvers.thermal import thermal_report, thermal_fixes
from .solvers.eco import fanout_bga, eco_local_reroute

# 仓库内 outputs 的绝对路径：从任意工作目录运行 lcv 都能找到默认图/写出报告。
# 与 FIXTURE_MFG 同一基准(__file__)；此前用相对 Path("outputs")，从项目根外
# 运行任何默认路径命令都会失败（2026-12-11 收尾修正）。
ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT_DIR / "outputs"
# 仓库内自带的真实制造样本（clone 后无需外部路径即可复现，阶段5验收）
FIXTURE_MFG = Path(__file__).resolve().parents[2] / "fixtures" / "manufacturing"
FIXTURE_GERBER = FIXTURE_MFG / "Gerber.zip"
FIXTURE_ENET = FIXTURE_MFG / "网表.enet"


def _dump(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # sort_keys: 报告字节级确定性（验收门⑤重复运行一致），防止 dict 插入序漂移
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    print(f"[written] {path}")


def _load(path: str) -> SemanticGraph:
    return build_from_file(Path(path))


def cmd_graph(args: argparse.Namespace) -> int:
    src = Path(args.source)
    g = _load(str(src))
    snap = {
        "name": g.name, "source": g.source, "graph_hash": g.hash(),
        "netlist_signature": g.netlist_signature(), "metrics": g.metrics(),
    }
    _dump(DEFAULT_OUT / "graph_snapshot.json", snap)
    if args.save_canonical:
        _dump(Path(args.save_canonical), json.loads(g.to_json()))
    print(f"graph={g.name} hash={g.hash()[:16]} metrics={g.metrics()}")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    g = _load(args.graph)
    report_path = Path(args.report) if args.report else DEFAULT_OUT / f"check_{args.kind}.json"
    if args.kind == "ddr-skew":
        rep = ddr_report(g, threshold_ps=args.threshold)
    elif args.kind == "impedance":
        rep = solve_stackup_report(g, fd_check=getattr(args, "fd2d", False))
    elif args.kind == "return-path":
        rep = scan_return_path(g)
    elif args.kind == "diff-pair":
        from .solvers.diffpair import diff_pair_report
        rep = diff_pair_report(g, getattr(args, "pos_net", "USB_DP"),
                               getattr(args, "neg_net", "USB_DN"))
    elif args.kind == "emi":
        from .solvers.emi import emi_report
        rep = emi_report(g, freq_hz=args.freq_hz, current_a=args.current_a)
    elif args.kind == "erc":
        from .erc import erc_from_semantic_graph
        rep = erc_from_semantic_graph(g).to_dict()
    else:
        print(f"unknown check kind: {args.kind}", file=sys.stderr)
        return 2
    _dump(report_path, rep)
    print(f"check={args.kind} -> {report_path}")
    return 0


def _ops_for(kind: str, g: SemanticGraph, threshold: float) -> list[FixOp]:
    if kind == "ddr-skew":
        lanes = extract_byte_lanes(g)
        ops: list[FixOp] = []
        for lane in lanes:
            res = check_skew(g, lane, threshold_ps=threshold)
            if res.violations:
                fixed = fix_skew(g, lane, res)
                # 用 diff 提取修复后的走线作为 FixOp
                old = {t.id: t for t in g.tracks}
                new = {t.id: t for t in fixed.tracks}
                removed = set(old) - set(new)
                added = set(new) - set(old)
                def apply_dDR(x: SemanticGraph, _lane=lane, _res=res) -> None:
                    gf = fix_skew(x, _lane, _res)
                    x.tracks = gf.tracks
                    x.meta = gf.meta
                ops.append(FixOp(f"skew_fix:{lane.name}:{','.join(res.violations)}", apply_dDR,
                                 affected_ids=list(removed | added)))
        return ops
    if kind == "return-path":
        # 回流修复：在断裂处附近补回流过孔（GND via）
        rep = scan_return_path(g)
        ops = []
        for s in rep["splits"]:
            if s["nearest_return_via"]:
                continue  # 已有近回流孔，不重复补
            mid = ((s["split_start"][0] + s["split_end"][0]) / 2,
                   (s["split_start"][1] + s["split_end"][1]) / 2)
            def apply_rp(x: SemanticGraph, _mid=mid, _net=s["net"]) -> None:
                from .graph.model import Via
                x.vias.append(Via(
                    id=f"rv_{int(_mid[0])}_{int(_mid[1])}", net="GND",
                    x=_mid[0], y=_mid[1], diameter=24, drill=12,
                ))
            ops.append(FixOp(f"return_via:{s['track_id']}", apply_rp))
        return ops
    return []


def cmd_fix(args: argparse.Namespace) -> int:
    g = _load(args.graph)
    locked = set(args.lock.split(",")) if args.lock else set()
    # 多轮迭代修复（立项护栏：3轮上限 + 原子回滚）
    if getattr(args, "iterative", False):
        from .iterative import iterative_fix
        from .drc import make_drc_backend
        from .solvers.ddr import extract_byte_lanes, check_skew, fix_skew
        if args.kind != "ddr-skew":
            print("[iterative] only ddr-skew supported currently")
            return 1

        def detector(graph):
            total = 0
            for lane in extract_byte_lanes(graph):
                total += len(check_skew(graph, lane, threshold_ps=args.threshold).violations)
            return total

        def fixer(graph):
            ops = []
            for lane in extract_byte_lanes(graph):
                res = check_skew(graph, lane, threshold_ps=args.threshold)
                if not res.violations:
                    continue
                fixed = fix_skew(graph, lane, res)
                def apply(x, _f=fixed):
                    x.tracks = _f.tracks
                    x.meta = _f.meta
                ops.append(FixOp(f"iterative:{lane.name}", apply))
            return ops

        def tx_factory(graph):
            return Transaction(graph, locked_ids=locked,
                               drc_check=make_drc_backend(getattr(args, "drc", "geometry")))

        rep = iterative_fix(g, detector, fixer, max_rounds=args.round,
                            tx_factory=tx_factory, locked_ids=locked)
        _dump(Path(args.report or (DEFAULT_OUT / "iterative_report.json")), rep.to_dict())
        print(f"[iterative] ok={rep.ok} converged={rep.converged} rounds={len(rep.rounds)} "
              f"rollback={rep.rollback_performed} reason={rep.reason}")
        if rep.ok and args.commit:
            canonical = json.loads(rep.final_graph.to_json())
            _dump(Path(args.output or (DEFAULT_OUT / "iterative_fixed.json")), canonical)
        return 0 if rep.ok else 1
    ops = _ops_for(args.kind, g, args.threshold)
    if not ops:
        print(f"no fix needed for {args.kind}")
        return 0
    from .drc import make_drc_backend
    drc_kind = getattr(args, "drc", "geometry")
    erc_check = None
    if getattr(args, "erc_netlist", None):
        from .erc import check_erc
        erc_check = lambda: check_erc(args.erc_netlist)
    tx = Transaction(g, drc_check=make_drc_backend(drc_kind, session=getattr(args, "eda_session", None)),
                     erc_check=erc_check)
    # FixOp 用锁定集合过滤：把锁定图元从 affected 中剔除并阻止修改
    safe_ops = []
    for op in ops:
        if any(x in locked for x in op.affected_ids):
            print(f"[skip] {op.name} touches locked object")
            continue
        safe_ops.append(op)
    trial, report = tx.dry_run(safe_ops, round=args.round)
    report_path = Path(args.report) if args.report else DEFAULT_OUT / f"fix_{args.kind}_{'dry' if args.dry_run else 'commit'}.json"
    _dump(report_path, report.to_dict())
    if not report.ok:
        print(f"[BLOCKED] guards failed -> rollback to {report.rollback_to}")
        return 1
    if args.commit:
        canonical = json.loads(trial.to_json())
        _dump(Path(args.output or (DEFAULT_OUT / f"fixed_{args.kind}.json")), canonical)
        print(f"[COMMIT] new graph -> {args.output or DEFAULT_OUT / f'fixed_{args.kind}.json'}")
    else:
        print(f"[DRY-RUN OK] guards passed, no write. {report_path}")
    return 0


def cmd_advanced(args: argparse.Namespace) -> int:
    """进阶项报告：案例 B（SI/PDN/电热/版图优化）+ 案例 D（BGA/ECO）。"""
    from .cases.case_b import build_case_b, capacitors_from_case, CURRENT_BY_NET
    from .solvers.emi import emi_report
    from .solvers.kelvin import kelvin_sense_check, inject_kelvin_fix

    rep: dict[str, Any] = {"cases": {}}

    # 案例 B：故障态 vs 优化态
    b_before = build_case_b(faults=True)
    b_after = build_case_b(faults=False)
    caps_before = capacitors_from_case(b_before)
    caps_after = capacitors_from_case(b_after)

    th_before = thermal_report(b_before, current_by_net=CURRENT_BY_NET)
    th_fix = thermal_fixes(b_before, target_net="VCC")
    th_after = thermal_report(th_fix["graph"], current_by_net=CURRENT_BY_NET)
    # 4.2 离散电阻网格 IR-Drop（案例B铜皮 4000×2500mil, VRM角落→负载对角）
    from .solvers.pdn_grid import ir_drop_report as _irdrop
    ird_before = _irdrop(4000 * 0.0254, 2500 * 0.0254,
                         load_current_a=3.0, load_x_mm=4000 * 0.0254 * 0.9,
                         load_y_mm=2500 * 0.0254 * 0.9, supply_v=1.2)
    pdn_before = pdn_report(caps_before, ir_drop_grid=ird_before)
    pdn_after = pdn_report(caps_after, ir_drop_grid=ird_before)  # 铜皮几何未变，同一网格
    si_before = si_report(b_before, "FB")
    si_after = si_report(b_after, "FB")
    # SI 眼图对照：理想 vs 含噪声+串扰（验收4.1精度提升）
    si_impair = si_report(b_before, "FB", noise_v=0.03, coupling=0.08,
                          include_crosstalk=True)
    # 5.2 开尔文采样：故障态检出 + 修复建议生效对照（几何判定 + 故障注入）
    kelvin_before = kelvin_sense_check(b_before)
    kelvin_fixed = kelvin_sense_check(inject_kelvin_fix(b_before))

    rep["cases"]["B"] = {
        "thermal_before": th_before,
        "thermal_after_optimize": th_after,
        "thermal_improvement_c": round(th_before["temperature_rise_c"] - th_after["temperature_rise_c"], 2),
        "optimization": {k: v for k, v in th_fix.items() if k != "graph"},
        "pdn_before": pdn_before,
        "pdn_after": pdn_after,
        "si_before": si_before,
        "si_after": si_after,
        "si_with_impairments": si_impair,
        "emi": emi_report(b_before, freq_hz=5.0e5, current_a=3.0),
        "kelvin_sense_before": kelvin_before,
        "kelvin_sense_after_fix": kelvin_fixed,
    }

    # 案例 D：BGA 扇出 + ECO 局部重布线（锁定哈希不变）
    from .graph.model import Component, Net, Track, Via, Pin
    st = b_before.stackup
    d = SemanticGraph("caseD-ECO", st)
    d.nets = [Net("NET0"), Net("NET1"), Net("LOCKED")]
    d.components = [Component("U1", "BGA", "FPGA", 1000, 1000)]
    d.tracks = [Track("locked_t", "LOCKED", 1, 0, 0, 500, 0, 10),
                Track("net0_t", "NET0", 1, 100, 100, 300, 100, 10)]
    d.vias = [Via("locked_v", "LOCKED", 200, 200, 24, 12)]
    fo = fanout_bga(d, "U1", pitch_mm=0.5, mode="dogbone")
    eco = eco_local_reroute(d, "NET0", locked_ids={"locked_t", "locked_v"},
                            new_path=[(100, 100), (400, 100), (400, 300)])
    rep["cases"]["D"] = {
        "bga_fanout": fo.to_dict(),
        "eco": {k: v for k, v in eco.items() if k != "graph"},
        "locked_objects_intact": eco["locked_objects_intact"],
        "netlist_equiv": eco["netlist_signature_before"] == eco["netlist_signature_after"],
    }

    _dump(Path(args.output or (DEFAULT_OUT / "advanced_report.json")), rep)
    b = rep["cases"]["B"]
    print(f"[B] 温升 {b['thermal_before']['temperature_rise_c']}C -> "
          f"{b['thermal_after_optimize']['temperature_rise_c']}C "
          f"(改善 {b['thermal_improvement_c']}C), "
          f"PDN 谐振峰 {len(b['pdn_before']['resonance_peaks'])} -> {len(b['pdn_after']['resonance_peaks'])}")
    print(f"[D] BGA 扇出 DRC={rep['cases']['D']['bga_fanout']['drc_pass']}, "
          f"ECO 锁定不变={rep['cases']['D']['locked_objects_intact']}")
    return 0


def _serve_mcp() -> int:
    from .mcp_server import serve
    serve()
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    """制造包反向核验：解析真实 Gerber.zip → 重建网表 → 五类错误拦截。"""
    import zipfile
    from .manufacturing.gerber import parse_gerber, parse_excellon
    from .manufacturing.verify import verification_report, rebuild_netlist

    z = zipfile.ZipFile(args.gerber_zip)
    layers = []
    for n in z.namelist():
        if n.endswith((".GTL", ".GBL")):
            layers.append(parse_gerber(z.read(n).decode("utf-8", errors="replace"), n))
    drills = []
    for n in z.namelist():
        if n.endswith(".DRL") and "PTH_Through" in n:
            drills.extend(parse_excellon(z.read(n).decode("utf-8", errors="replace"), n))
    rep = verification_report(layers, drills)
    # 钢网（Paste Mask）解析：验收 7.1 字面要求的第五类制造文件
    stencil_layers = [parse_gerber(z.read(n).decode("utf-8", errors="replace"), n)
                      for n in z.namelist() if n.endswith((".GTP", ".GBP"))]
    if stencil_layers:
        from .manufacturing.stencil import stencil_report
        rep["stencil"] = stencil_report(stencil_layers, layers)
    # 接入真实原理图网表基准（如有）
    schematic_path = getattr(args, "schematic", None)
    if schematic_path and Path(schematic_path).exists():
        from .manufacturing.netlist import parse_schematic_netlist, compare_rebuilt_to_schematic
        sch = parse_schematic_netlist(schematic_path)
        rebuilt = rebuild_netlist(layers, drills)
        cmp = compare_rebuilt_to_schematic(rebuilt, sch)
        rep["schematic_baseline"] = {
            "source": sch["source"], "stats": sch["stats"],
            "comparison": cmp,
            "note": "真实原理图网表基准（替代自比对）；拓扑层比对，语义层限制已披露",
        }
        # 飞针测试点：位号级精确核验（制造包自带位号-引脚-网络映射）
        import zipfile as _zf
        fp_name = next((n for n in _zf.ZipFile(args.gerber_zip).namelist()
                        if "FlyingProbe" in n and n.endswith(".json")), None)
        if fp_name:
            from .manufacturing.flying_probe import (
                parse_flying_probe_dict, compare_flying_probe_to_schematic, detect_rotation_errors,
            )
            fp_data = json.loads(_zf.ZipFile(args.gerber_zip).read(fp_name).decode("utf-8"))
            fp = parse_flying_probe_dict(fp_data, source=f"{args.gerber_zip}::{fp_name}")
            rep["flying_probe_check"] = {
                "source": fp["source"], "stats": fp["stats"],
                "pin_level_comparison": compare_flying_probe_to_schematic(fp, sch),
                "rotation_errors": detect_rotation_errors(fp, sch),
            }
            # 语义重建：用飞针+原理图真实网络标注 Gerber 焊盘，替代纯几何 130 假网络
            from .manufacturing.semantic_rebuild import semantic_rebuild
            rep["semantic_rebuild"] = semantic_rebuild(layers, drills, fp, sch)
            # 五类错误真实注入：基于真实 BOM / 飞针 / .enet 三份文件
            bom_path = Path(args.gerber_zip).parent / "BOM.csv"
            if bom_path.exists():
                from .manufacturing.real_faults import real_fault_report
                rep["real_fault_injection"] = real_fault_report(
                    bom_path.read_text(encoding="utf-8", errors="replace"),
                    str(bom_path), fp, sch)

    _dump(Path(args.output), rep)
    i = rep["interception"]
    print(f"Gerber层={len(layers)} 钻孔={len(drills)} 重建网络={rep['rebuild_stats']['network_count']}")
    print(f"五类错误拦截率={i['rate_pct']}% 误报={i['false_positive_count']} "
          f"爬电告警={rep['clearance']['violation_count']}")
    return 0


def cmd_eprj3(args: argparse.Namespace) -> int:
    """解析 .eprj3 离线工程文件，输出版本探测与 5 项构图指标。"""
    from .graph.eprj3 import load_eprj3_dir
    rep = load_eprj3_dir(args.path)
    if rep.get("graph") is not None:
        rep["metrics"] = rep["graph"].metrics()
        rep.pop("graph") if not args.save_graph else None
        if args.save_graph:
            Path(args.save_graph).parent.mkdir(parents=True, exist_ok=True)
            Path(args.save_graph).write_text(rep["graph"].to_json(indent=2), encoding="utf-8")
            rep["saved_graph"] = args.save_graph
            rep.pop("graph")
    _dump(Path(args.report), rep)
    print(f"[eprj3] files={rep.get('file_count', 0)} metrics={rep.get('metrics', {})}")
    return 0 if "error" not in rep else 1


def cmd_dual_check(args: argparse.Namespace) -> int:
    """真实 EDA 双通道交叉校验：两条独立 API 路径实测指标一致性。"""
    from .dual_channel_live import live_cross_check_from_files
    rep = live_cross_check_from_files(args.channel_a, args.channel_b)
    _dump(Path(args.report), rep)
    ok = rep["cross_check_passed"]
    print(f"dual-check passed={ok} comparisons={len(rep['gate']['comparisons'])}")
    if not ok:
        for c in rep["gate"]["comparisons"]:
            if not c["within"]:
                print(f"  [MISMATCH] {c['name']}: A={c['cli']} B={c['alt']}")
    return 0 if ok else 1


def cmd_plan(args: argparse.Namespace) -> int:
    """阻抗规划求解：目标阻抗 → 反推线宽与建议线距。"""
    from .solvers.impedance_plan import impedance_plan
    rep = impedance_plan(args.target, args.height, args.er, args.copper_oz,
                         min_width_mil=args.min_width)
    _dump(Path(args.report), rep)
    best = rep["recommended"]
    print(f"target={args.target}Ω candidates={len(rep['candidates'])} "
          f"recommended={best['kind'] if best else 'none'} "
          f"width={best['width_mil'] if best else '-'}mil")
    for c in rep["candidates"]:
        if not c["feasible"]:
            print(f"  [infeasible] {c['kind']}: {c['reasons'][0]}")
    return 0


def cmd_eco(args: argparse.Namespace) -> int:
    """ECO 一键闭环：局部重布 → 护栏 → 双通道门禁 → 写回。"""
    from .eco_flow import eco_write_back
    from .drc import make_drc_backend
    before = _load(args.graph)
    locked = set(args.lock.split(",")) if args.lock else set()
    path = None
    if args.path:
        path = [tuple(float(v) for v in pt.split(",")) for pt in args.path.split(";") if pt]
    alt = _load(args.alt_graph) if args.alt_graph else None
    rep = eco_write_back(before, args.net, locked_ids=locked, new_path=path,
                         session=args.session, alt_graph=alt,
                         drc_check=make_drc_backend("geometry"))
    _dump(Path(args.report), rep.to_dict())
    print(f"[eco] ok={rep.ok} stage={rep.stage} reason={rep.reason}")
    if args.output and rep.guards:
        # 保存 ECO 后的图（若护栏通过）
        from .solvers.eco import eco_local_reroute
        ec = eco_local_reroute(before, args.net, locked_ids=locked, new_path=path)
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output).write_text(ec["graph"].to_json(indent=2), encoding="utf-8")
        print(f"[written] {args.output}")
    return 0 if rep.ok else 1


def cmd_offline(args: argparse.Namespace) -> int:
    """离线通道：制造包独立构图（不依赖 EDA 客户端）。"""
    from .offline import build_offline_from_package
    g, src = build_offline_from_package(args.gerber_zip, args.schematic)
    _dump(Path(args.report), {"channel": src, "metrics": g.metrics(),
                              "net_count": len(g.net_names()),
                              "component_count": len(g.components)})
    if args.save_graph:
        Path(args.save_graph).parent.mkdir(parents=True, exist_ok=True)
        Path(args.save_graph).write_text(g.to_json(indent=2), encoding="utf-8")
        print(f"[written] {args.save_graph}")
    print(f"offline channel={src['channel']} metrics={g.metrics()}")
    return 0


def cmd_write_back(args: argparse.Namespace) -> int:
    """闭环写回：双通道门禁 → 语义图 diff → EDA 图元 API → 回读核对。"""
    from .writeback import write_back
    from .dual_channel import gate_for_write_back
    before = _load(args.before)
    after = _load(args.after)
    # 立项硬要求：双通道构图比对，超阈值拒绝写回
    alt = _load(args.alt_graph) if getattr(args, "alt_graph", None) else None
    gate = gate_for_write_back(before, after, alt)
    _dump(Path(args.report).with_name("dual_channel_gate.json"), gate.to_dict())
    if not gate.allow_write_back:
        print(f"[GATE BLOCKED] {gate.reason}")
        _dump(Path(args.report), {"ok": False, "gate": gate.to_dict()})
        return 1
    rep = write_back(args.session, before, after)
    _dump(Path(args.report), rep.to_dict())
    print(f"write-back ok={rep.ok} ops={rep.op_count} verified={rep.verified} "
          f"readback={rep.readback}")
    if rep.errors:
        print(f"[errors] {rep.errors[:3]}")
    return 0 if rep.ok else 1


def cmd_diff(args: argparse.Namespace) -> int:
    a, b = json.loads(Path(args.before).read_text()), json.loads(Path(args.after).read_text())
    diff: dict[str, Any] = {}
    for key in set(a) | set(b):
        if a.get(key) != b.get(key):
            diff[key] = {"before": a.get(key), "after": b.get(key)}
    _dump(Path(args.output or (DEFAULT_OUT / "diff.json")), diff)
    print(f"diff keys: {list(diff)}")
    return 0


def cmd_rollback(args: argparse.Namespace) -> int:
    snap = json.loads((DEFAULT_OUT / "graph_snapshot.json").read_text())
    print(f"rollback target={args.to} current={snap['graph_hash'][:16]}")
    if args.to != snap["graph_hash"] and not args.to.startswith(snap["graph_hash"][:8]):
        print("[WARN] target hash mismatch with current snapshot", file=sys.stderr)
        return 1
    # 诚实说明：快照只存哈希/指标，不含完整图数据，CLI 只能验证回滚点；
    # 真正的原子回滚在 Transaction 内（护栏失败时自动恢复到初始图），非本命令。
    print("[OK] rollback point verified (snapshot stores hash/metrics only, "
          "not full graph).")
    print("     Full restore is automatic inside Transaction when guards fail; "
          "to rebuild the same graph, re-run the original import/build step.")
    return 0


def cmd_mcp_manifest(args: argparse.Namespace) -> int:
    """导出供大模型 Agent 调用的工具清单（MCP tools/list 同构）。"""
    from .mcp_server import build_agent_manifest
    manifest = build_agent_manifest()
    text = json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True)
    if args.output:
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output).write_text(text + "\n", encoding="utf-8")
        print(f"[written] {args.output}")
    else:
        print(text)
    return 0


def _warn_ai_disclosure(cfg: Any, scenario: str) -> None:
    """统一的数据披露：只按实际端点是否本机判断，不看 provider 名字。

    单一函数避免多处判据漂移（曾出现 provider 名判据导致 fail-open）。
    """
    from .llm import is_local_endpoint
    if is_local_endpoint(cfg):
        return
    detail = {
        "report": "本次会把所选报告内容发送到你所配置的第三方大模型端点；"
                  "仅当端点为本机(localhost/127.0.0.1/::1)时不上传。",
        "agent": "Agent 会把工程图数据/检查结果通过工具参数与返回值"
                 "发送到你所配置的第三方模型端点；本地 Ollama 不上传。",
    }.get(scenario, "本次请求会发送到你所配置的第三方大模型端点。")
    print(f"[数据披露] {detail}", file=sys.stderr)


def cmd_ai(args: argparse.Namespace) -> int:
    """工具主动调用大模型：报告解读/修复建议/问答（可选，需配置 API Key）。"""
    from .ai import ask, explain, suggest
    from .llm import LLMConfig, LLMError, PROVIDERS, list_models, list_providers

    if args.ai_action == "models":
        cfg = LLMConfig(provider=args.provider or "auto", api_key=args.api_key or "",
                        base_url=args.base_url or "", model=args.model or "",
                        timeout_s=args.timeout,
                        reasoning_effort=getattr(args, "reasoning_effort", "") or "",
                        max_retries=getattr(args, "max_retries", 2))
        if getattr(args, "live", False):
            # 动态拉取：权威来源，覆盖该账号全部模型（国内+ChatGPT全系列）
            try:
                ids = list_models(cfg)
            except LLMError as e:
                print(f"[模型列表拉取失败/{e.kind}] {e}\n"
                      f"提示：先 lcv ai providers 确认 key；或用 lcv ai models 看预置清单。",
                      file=sys.stderr)
                return 4
            print(f"[{cfg.provider} 实时模型 {len(ids)} 个] (GET /models)")
            for mid in ids:
                print(f"  {mid}")
            print("用法: lcv ai explain --model <上面的ID> --report ...")
            return 0
        # 离线：列出注册表默认模型（模型名更新快，权威以 --live 为准）
        print("预置默认模型（模型名更新快；加 --live 拉取该账号全部实时模型）：")
        for name, spec in PROVIDERS.items():
            print(f"  {name:12s} {spec.default_model:28s} {spec.label}")
        print("\n任意模型名可直接用 --model 传入，无需在清单中预置。")
        print("例: lcv ai ask --provider openai --model gpt-5 --question '...'")
        return 0

    if args.ai_action == "providers":
        rows = list_providers()
        print("预置的 OpenAI 兼容模型（设置对应环境变量的 API Key 即可用）：")
        for r in rows:
            flag = "✓已配置" if r["key_configured"] else " 未配置"
            print(f"  [{flag}] {r['name']:12s} {r['label']}")
            print(f"          env={r['env_var']}  default_model={r['default_model']}")
            if r["note"]:
                print(f"          提示: {r['note']}")
        print("  也可用 --provider 自定义 + --base-url/--model 接入任意 OpenAI 兼容模型。")
        print("  本地 Ollama（--provider ollama）不上传数据、无需真实 key。")
        return 0

    if args.ai_action == "agent":
        # Function Calling Agent：模型决定调用哪个 lcv 工具，闭环执行
        from .agent import run_agent
        agent_cfg = LLMConfig(
            provider=args.provider or "auto", api_key=args.api_key or "",
            base_url=args.base_url or "", model=args.model or "",
            timeout_s=args.timeout,
            max_retries=getattr(args, "max_retries", 2))
        _warn_ai_disclosure(agent_cfg, "agent")
        try:
            # agent 默认用 MCP 的 DEFAULT_GRAPH（CTX.ensure）；仅显式 --graph 时指定
            graph_for_agent = getattr(args, "agent_graph", "") or None
            ar = run_agent(args.question, agent_cfg, graph_path=graph_for_agent,
                           max_rounds=getattr(args, "max_rounds", 6))
        except LLMError as e:
            print(f"[AI 未启用/失败/{e.kind}] {e}", file=sys.stderr)
            return 3 if e.kind == "config" else 4
        except ValueError as e:
            print(f"[ERROR E003] 输入无效: {e}", file=sys.stderr)
            return 4
        print(f"[agent] 轮次={ar.rounds} 工具调用={len(ar.calls)}")
        for t in ar.traces:
            fn = (t["call"].get("function") or {}).get("name", "?")
            print(f"  - 调用 {fn}: {str(t['result'])[:120]}")
        print("-" * 60)
        print(ar.content)
        return 0

    cfg = LLMConfig(provider=args.provider or "auto", api_key=args.api_key or "",
                    base_url=args.base_url or "", model=args.model or "",
                    timeout_s=args.timeout,
                    reasoning_effort=getattr(args, "reasoning_effort", "") or "",
                    max_retries=getattr(args, "max_retries", 2))

    # 数据披露统一走 helper（判据=实际端点，与 agent 分支共用）
    if args.ai_action in ("explain", "suggest", "ask"):
        _warn_ai_disclosure(cfg, "report")

    try:
        if args.ai_action == "explain":
            result = explain(args.report, cfg)
        elif args.ai_action == "suggest":
            result = suggest(args.report, cfg)
        else:  # ask
            result = ask(args.question, cfg)
    except LLMError as e:
        if e.kind == "config":
            print(f"[AI 未启用] {e}", file=sys.stderr)
            print("查看可用模型: lcv ai providers", file=sys.stderr)
            return 3
        print(f"[AI 调用失败/{e.kind}] {e}", file=sys.stderr)
        return 4
    except (ValueError, FileNotFoundError) as e:
        print(f"[ERROR E003] 输入无效: {e}", file=sys.stderr)
        return 4

    print(f"[model] provider={result.provider} model={result.model}")
    if result.usage:
        print(f"[usage] {result.usage}")
    print("-" * 60)
    print(result.content)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="lcv", description="嘉立创EDA 版图验证与修复工具链")
    sub = p.add_subparsers(dest="cmd", required=True)

    pg = sub.add_parser("graph", help="语义图操作")
    gs = pg.add_subparsers(dest="sub", required=True)
    pb = gs.add_parser("build", help="从 JSON 构图并落快照")
    pb.add_argument("source")
    pb.add_argument("--save-canonical")
    pb.set_defaults(func=cmd_graph)

    pc = sub.add_parser("check", help="核查")
    pc.add_argument("kind", choices=["ddr-skew", "impedance", "return-path", "emi", "erc", "diff-pair"])
    pc.add_argument("--pos-net", dest="pos_net", default="USB_DP")
    pc.add_argument("--neg-net", dest="neg_net", default="USB_DN")
    pc.add_argument("--graph", default=str(DEFAULT_OUT / "case_a.json"))
    pc.add_argument("--report")
    pc.add_argument("--threshold", type=float, default=50.0)
    pc.add_argument("--freq-hz", type=float, default=8.0e8, help="EMI 估算频率（默认 800MHz）")
    pc.add_argument("--current-a", type=float, default=0.05, help="EMI 估算电流（默认 50mA）")
    pc.add_argument("--fd2d", action="store_true",
                    help="impedance 时启用二维截面有限差分抽样校验（纯标准库，较慢）")
    pc.set_defaults(func=cmd_check)

    pf = sub.add_parser("fix", help="修复（dry-run / commit）")
    pf.add_argument("kind", choices=["ddr-skew", "return-path"])
    pf.add_argument("--graph", default=str(DEFAULT_OUT / "case_a.json"))
    pf.add_argument("--dry-run", action="store_true")
    pf.add_argument("--commit", action="store_true")
    pf.add_argument("--lock", help="逗号分隔的锁定图元 id")
    pf.add_argument("--round", type=int, default=1)
    pf.add_argument("--report")
    pf.add_argument("--output")
    pf.add_argument("--threshold", type=float, default=50.0)
    pf.add_argument("--drc", choices=["geometry", "eda"], default="geometry",
                    help="DRC 护栏后端：geometry=离线几何近似（默认，CI友好）；eda=真实EDA检查")
    pf.add_argument("--eda-session", help="EDA 会话 id（--drc eda 时用于写后复验）")
    pf.add_argument("--erc-netlist", help="原理图网表 .enet（启用 ERC 复验护栏）")
    pf.add_argument("--iterative", action="store_true",
                    help="多轮迭代修复：检测→修复→复验循环，--round 轮次上限，失败原子回滚")
    pf.set_defaults(func=cmd_fix)

    pw = sub.add_parser("write-back", help="把修复后的图写回 EDA 工程（闭环写回）")
    pw.add_argument("--session", required=True, help="lceda-pro 会话 id")
    pw.add_argument("--before", required=True, help="修复前的语义图 JSON（EDA 当前状态）")
    pw.add_argument("--after", required=True, help="修复后的语义图 JSON")
    pw.add_argument("--alt-graph", help="第二通道（离线/.eprj3）构图 JSON；不提供则门禁严格拒绝写回")
    pw.add_argument("--report", default=str(DEFAULT_OUT / "writeback_report.json"))
    pw.set_defaults(func=cmd_write_back)

    pdc = sub.add_parser("dual-check", help="真实EDA双通道交叉校验（两条独立API路径）")
    pdc.add_argument("--channel-a", required=True, help="export_graph.js 导出结果 JSON")
    pdc.add_argument("--channel-b", required=True, help="channel_b_export.js 导出结果 JSON")
    pdc.add_argument("--report", default=str(DEFAULT_OUT / "dual_channel_live.json"))
    pdc.set_defaults(func=cmd_dual_check)

    pe = sub.add_parser("eco", help="ECO一键闭环：局部重布→护栏→门禁→写回")
    pe.add_argument("--graph", required=True, help="修复前语义图 JSON")
    pe.add_argument("--net", required=True, help="ECO 目标网络")
    pe.add_argument("--lock", help="逗号分隔的锁定图元 id")
    pe.add_argument("--path", help="新走线路径，格式 x1,y1;x2,y2;...")
    pe.add_argument("--session", help="EDA会话；不提供则只到门禁(dry-run)")
    pe.add_argument("--alt-graph", help="第二通道构图 JSON（双通道门禁）")
    pe.add_argument("--output", help="ECO后语义图保存路径")
    pe.add_argument("--report", default=str(DEFAULT_OUT / "eco_flow_report.json"))
    pe.set_defaults(func=cmd_eco)

    pd = sub.add_parser("diff", help="前后对照")
    pd.add_argument("before")
    pd.add_argument("after")
    pd.add_argument("--output")
    pd.set_defaults(func=cmd_diff)

    pr = sub.add_parser("rollback", help="回滚到快照")
    pr.add_argument("--to", required=True)
    pr.set_defaults(func=cmd_rollback)

    pa = sub.add_parser("advanced", help="进阶项报告（案例B电热力SI/PD + 案例D BGA/ECO）")
    pa.add_argument("--output", default=str(DEFAULT_OUT / "advanced_report.json"))
    pa.set_defaults(func=cmd_advanced)

    pm = sub.add_parser("mcp", help="MCP Server（三形态之一）")
    pms = pm.add_subparsers(dest="sub", required=True)
    ps = pms.add_parser("serve", help="启动 MCP stdio 服务（七工具）")
    ps.set_defaults(func=lambda a: _serve_mcp())
    pmf = pms.add_parser("manifest", help="导出供大模型 Agent 调用的工具清单（JSON）")
    pmf.add_argument("--output", help="输出路径；省略则打印到 stdout")
    pmf.set_defaults(func=cmd_mcp_manifest)

    pai = sub.add_parser("ai", help="工具主动调用大模型（可选，需配置 API Key）")
    pai.add_argument("ai_action", choices=["providers", "models", "explain", "suggest", "ask", "agent"],
                     help="providers=接入商；models=模型；explain/suggest=解读报告；ask=问答；agent=工具调用闭环")
    pai.add_argument("--live", action="store_true",
                     help="models 时从 GET /models 实时拉取该账号全部模型（需 key）")
    pai.add_argument("--report", default=str(DEFAULT_OUT / "check_ddr-skew.json"),
                     help="explain/suggest 的报告路径")
    pai.add_argument("--question", default="", help="ask 的问题")
    pai.add_argument("--provider", default="", help="模型注册名或 auto；见 ai providers")
    pai.add_argument("--api-key", default="", help="API Key（推荐用环境变量，避免入历史）")
    pai.add_argument("--base-url", default="", help="自定义 OpenAI 兼容 base_url")
    pai.add_argument("--model", default="", help="自定义模型名")
    pai.add_argument("--timeout", type=float, default=60.0, help="请求超时秒")
    pai.add_argument("--reasoning-effort", default="", choices=["", "low", "medium", "high"],
                     help="推理模型(GPT-5/o系列)的思考强度；这些模型自动剔除 temperature")
    pai.add_argument("--max-retries", type=int, default=2,
                     help="瞬时错误(429/5xx/网络)重试次数，默认2；0=不重试")
    pai.add_argument("--max-rounds", type=int, default=6,
                     help="agent 最大工具调用轮次，默认6")
    # agent 复用 --report 作为 --graph：用工程图初始化 MCP 上下文
    pai.add_argument("--graph", dest="agent_graph", default="",
                     help="agent 用的工程图路径（agent 时覆盖 --report）")
    pai.set_defaults(func=cmd_ai)

    pv = sub.add_parser("verify", help="制造包反向核验（案例C）")
    pv.add_argument("--gerber-zip", default=str(FIXTURE_GERBER))
    pv.add_argument("--schematic", default=str(FIXTURE_ENET),
                    help="原理图网表 .enet 路径（默认仓库自带真实基准；替代自比对）")
    pv.add_argument("--output", default=str(DEFAULT_OUT / "verify_report.json"))
    pv.set_defaults(func=cmd_verify)

    pp = sub.add_parser("plan", help="阻抗规划求解：目标阻抗 → 反推线宽/线距")
    pp.add_argument("target", type=float, help="目标阻抗（欧姆）")
    pp.add_argument("--height", type=float, default=1.6, help="介质厚度 mm（默认1.6）")
    pp.add_argument("--er", type=float, default=4.5, help="介电常数（默认FR4 4.5）")
    pp.add_argument("--copper-oz", type=float, default=1.0)
    pp.add_argument("--min-width", type=float, default=4.0, help="制造最小线宽 mil")
    pp.add_argument("--report", default=str(DEFAULT_OUT / "impedance_plan.json"))
    pp.set_defaults(func=cmd_plan)

    pj = sub.add_parser("eprj3", help="离线.eprj3工程解析（行式记录流 → 语义图 + 版本探测）")
    pj.add_argument("--path", required=True, help=".eprj3文件夹或其内部.epcb2/.esch2文档")
    pj.add_argument("--report", default=str(DEFAULT_OUT / "eprj3_report.json"))
    pj.add_argument("--save-graph")
    pj.set_defaults(func=cmd_eprj3)

    po = sub.add_parser("offline", help="离线通道构图（制造包 → 语义图 + 5项指标）")
    po.add_argument("--gerber-zip", default=str(FIXTURE_GERBER))
    po.add_argument("--schematic", default=str(FIXTURE_ENET))
    po.add_argument("--report", default=str(DEFAULT_OUT / "offline_metrics.json"))
    po.add_argument("--save-graph")
    po.set_defaults(func=cmd_offline)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    # 统一错误翻译：CLI 主通道不向用户抛裸 traceback（阶段5第3轮）
    try:
        return int(args.func(args))
    except FileNotFoundError as e:
        print(f"[ERROR E001] 文件不存在: {e.filename or e}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as e:
        print(f"[ERROR E002] JSON 解析失败（第{e.lineno}行第{e.colno}列）: {e.msg}", file=sys.stderr)
        return 3
    except ValueError as e:
        print(f"[ERROR E003] 参数或数据无效: {e}", file=sys.stderr)
        return 4
    except KeyError as e:
        print(f"[ERROR E004] 缺少必需字段: {e}", file=sys.stderr)
        return 5
    except PermissionError as e:
        print(f"[ERROR E005] 权限不足: {e}", file=sys.stderr)
        return 6


if __name__ == "__main__":
    raise SystemExit(main())
