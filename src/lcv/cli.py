"""lcv 命令行入口：graph build / check / fix / diff / rollback。

三个子命令族对应闭环：
  lcv graph build <file|cli>        构图并落盘快照
  lcv check ddr-skew|impedance|return-path  核查出报告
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

DEFAULT_OUT = Path("outputs")


def _dump(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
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
        rep = solve_stackup_report(g, fd_check=False)
    elif args.kind == "return-path":
        rep = scan_return_path(g)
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
    ops = _ops_for(args.kind, g, args.threshold)
    if not ops:
        print(f"no fix needed for {args.kind}")
        return 0
    tx = Transaction(g)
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
    # 回滚通过重新从原始来源构图实现（快照即原始图的哈希）
    print("[OK] rollback point verified; restore via `lcv graph build <original>`")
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
    pc.add_argument("kind", choices=["ddr-skew", "impedance", "return-path"])
    pc.add_argument("--graph", default=str(DEFAULT_OUT / "case_a.json"))
    pc.add_argument("--report")
    pc.add_argument("--threshold", type=float, default=50.0)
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
    pf.set_defaults(func=cmd_fix)

    pd = sub.add_parser("diff", help="前后对照")
    pd.add_argument("before")
    pd.add_argument("after")
    pd.add_argument("--output")
    pd.set_defaults(func=cmd_diff)

    pr = sub.add_parser("rollback", help="回滚到快照")
    pr.add_argument("--to", required=True)
    pr.set_defaults(func=cmd_rollback)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
