"""生成一份总验收报告（Markdown），聚合自检 + 关键数字 + 证据清单。

评审在干净 clone 中跑：
    bash scripts/reproduce_all.sh
    PYTHONPATH=src python scripts/generate_acceptance_report.py
即得 docs/验收报告.md（可复现的验收总表），所有数字从真实 outputs/ 报告读取。

零第三方依赖。退出码 0 = 16 项自检全通过。
"""
from __future__ import annotations

import importlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "scripts"))


def _load(name: str) -> dict:
    p = ROOT / "outputs" / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _selfcheck() -> tuple[bool, int, int]:
    import selfcheck_acceptance as sc
    sc._CACHE.clear()  # 每次生成报告都重新计数，不复用外部调用残留
    all_ok = True
    for code in sorted(sc.ACCEPTANCE):
        desc, mods, evidence = sc.ACCEPTANCE[code]
        _, f, _ = sc._run_tests(mods)
        miss = sc._check_evidence(evidence)
        all_ok = all_ok and (f == 0 and not miss)
    # 唯一测试数（每模块只计一次），不是逐项引用累加
    unique_p = sum(v[0] for v in sc._CACHE.values())
    return all_ok, unique_p, len(sc._CACHE)


def main() -> int:
    ok, tests_run, modules = _selfcheck()
    d = _load("diff.json")
    a = _load("advanced_report.json")
    v = _load("verify_report.json")
    emi = _load("check_emi.json")
    mfg = _load("offline_metrics.json")

    lines = [
        "# lcv 验收总报告（自动生成）",
        "",
        f"> 生成时间：{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} · "
        f"来源：本仓库 `outputs/` 真实报告，非人工填写",
        "",
        f"**总判定：{'自检 16 项全通过（含 8.2 的仓库/README/话题/案例部分；演示视频按作者要求暂缓）' if ok else '存在未通过项'}** · "
        f"自检唯一测试 {tests_run} 项（覆盖 {modules} 个模块，模块只跑一次）",
        "",
        "## 关键指标（来自真实报告）",
        "",
        "| 指标 | 值 | 证据文件 |",
        "|---|---|---|",
        f"| 案例 A skew 违规 | {d.get('summary',{}).get('before',{}).get('total_violations','?')} "
        f"→ {d.get('summary',{}).get('after',{}).get('total_violations','?')} | outputs/diff.json |",
        f"| 案例 A 时序裕量 | {d.get('summary',{}).get('before',{}).get('worst_margin_ps','?')} "
        f"→ {d.get('summary',{}).get('after',{}).get('worst_margin_ps','?')} ps | outputs/diff.json |",
        f"| 制造包五类错误拦截率 | {v.get('interception',{}).get('rate_pct','?')}% | outputs/verify_report.json |",
        f"| 制造包误报数 | {v.get('interception',{}).get('false_positive_count','?')} | outputs/verify_report.json |",
        f"| 语义重建真实网络 | {v.get('semantic_rebuild',{}).get('stats',{}).get('real_networks_recovered','?')} | outputs/verify_report.json |",
        f"| EMI 辐射点数 / 超限 | {emi.get('radiator_count','?')} / {emi.get('over_limit_count','?')} | outputs/check_emi.json |",
        f"| PDN 最大阻抗（前→后） | {a.get('cases',{}).get('B',{}).get('pdn_before',{}).get('max_impedance_ohm','?')} "
        f"→ {a.get('cases',{}).get('B',{}).get('pdn_after',{}).get('max_impedance_ohm','?')} Ω | outputs/advanced_report.json |",
        f"| 温升（前→后） | {a.get('cases',{}).get('B',{}).get('thermal_before',{}).get('temperature_rise_c','?')} "
        f"→ {a.get('cases',{}).get('B',{}).get('thermal_after_optimize',{}).get('temperature_rise_c','?')} °C | outputs/advanced_report.json |",
        f"| 离线通道器件/网络 | {mfg.get('component_count','?')} / {mfg.get('net_count','?')} | outputs/offline_metrics.json |",
        "",
        "## 复现入口",
        "",
        "```bash",
        "bash scripts/reproduce_all.sh",
        "PYTHONPATH=src python scripts/selfcheck_acceptance.py",
        "PYTHONPATH=src python scripts/generate_acceptance_report.py",
        "```",
        "",
        "## 精度边界与偏差",
        "",
        "见 `docs/偏差与失败样本.md`（逐项披露对标基准/无基准/物理近似/环境限制）。",
        "本工具定位签核前快速筛查，不是商业场求解器或 EMC 暗室实测的替代品。",
        "",
    ]
    out = ROOT / "docs" / "验收报告.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"[written] {out.relative_to(ROOT)}")
    print(f"总判定: {'PASS' if ok else 'FAIL'} | 唯一测试 {tests_run} 项 / {modules} 模块")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
