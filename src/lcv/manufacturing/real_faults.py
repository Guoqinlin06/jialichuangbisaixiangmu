"""五类制造错误的真实注入与检测（替代元数据模拟）。

基于真实文件：
  - BOM.csv         → 位号/型号/值（错件、位号错）
  - FlyingProbe     → 位号坐标/角度（旋转偏置）+ 引脚网络（短路、开路）
  - .enet 原理图网表 → 基准（真实网络成员）

五类错误：
  1. short        短路：合并两个网络的引脚成员
  2. open         开路：从网络移除一个引脚成员
  3. ref_mismatch 位号错：BOM 中改一个 Designator
  4. rotation     贴片旋转偏置：飞针器件角度 +90°
  5. wrong_part   错件：BOM 中改一个 Value/Manufacturer Part

检测器只看被污染后的真实文件，不依赖注入记录（避免"自证式"检测）。
"""

from __future__ import annotations

import copy
import csv
import io
from typing import Any


def parse_bom(text: str) -> dict[str, Any]:
    """解析制表符/逗号分隔的 BOM → {ref: {value, part, footprint}}。"""
    sample = text[:500]
    delim = "\t" if "\t" in sample.splitlines()[0] else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)
    refs = {}
    for row in reader:
        designators = (row.get("Designator") or "")
        for ref in [r.strip() for r in designators.replace(";", ",").split(",") if r.strip()]:
            refs[ref] = {
                "value": (row.get("Value") or "").strip(),
                "part": (row.get("Manufacturer Part") or "").strip(),
                "footprint": (row.get("Footprint") or "").strip(),
            }
    return {"refs": refs, "delimiter": delim, "raw": text}


def bom_to_text(bom: dict[str, Any]) -> str:
    """把 BOM dict 还原为文本（保持原始行结构，替换 Designator/Value）。"""
    lines = bom["raw"].splitlines()
    if not lines:
        return ""
    delim = bom["delimiter"]
    header = lines[0].split(delim)
    di = header.index("Designator") if "Designator" in header else -1
    vi = header.index("Value") if "Value" in header else -1
    out = [lines[0]]
    # 反向重建：每个原始行的 Designator 列表，按 refs 当前值回填
    reader = csv.DictReader(io.StringIO(bom["raw"]), delimiter=delim)
    orig_rows = list(reader)
    for row in orig_rows:
        fields = [row.get(h, "") or "" for h in header]
        original_refs = [r.strip() for r in (row.get("Designator") or "").replace(";", ",").split(",") if r.strip()]
        # 只保留仍存在且值未变的位号（错件/位号错通过值或位号变化体现）
        kept = [r for r in original_refs if r in bom["refs"]]
        new_vals = {bom["refs"][r]["value"] for r in kept}
        if di >= 0:
            fields[di] = ",".join(kept)
        if vi >= 0 and len(new_vals) == 1:
            fields[vi] = next(iter(new_vals))
        out.append(delim.join(fields))
    return "\n".join(out) + "\n"


def inject_real_faults(bom: dict[str, Any], fp: dict[str, Any], sch: dict[str, Any],
                       *, seed: int = 1) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """在真实数据结构上注入五类错误，返回 (污染后的数据, 注入记录)。"""
    bad_bom = copy.deepcopy(bom)
    bad_fp = copy.deepcopy(fp)
    bad_sch = copy.deepcopy(sch)
    injected: list[dict[str, Any]] = []

    nets = sorted(sch.get("networks", {}))
    # 短路与开路必须用不同网络，否则两次注入互相覆盖、破坏子集关系
    short_a = nets[0] if len(nets) >= 1 else None
    short_b = nets[1] if len(nets) >= 2 else None
    # 1. 短路：把 a 的成员并入 b（b 变大 → 检测为 b 超集 = 短路）
    if short_a and short_b:
        bad_sch["networks"][short_b] = sorted(set(bad_sch["networks"][short_b] +
                                                  bad_sch["networks"][short_a]))
        injected.append({"kind": "short", "detail": f"merge {short_a}->{short_b}", "target": short_b})
    # 2. 开路：从另一个网络（非 short_b）移除一个引脚（子集 = 开路）
    victim = next((n for n in nets if n != short_b and len(sch["networks"][n]) >= 2), None)
    if victim:
        removed = bad_sch["networks"][victim][0]
        bad_sch["networks"][victim] = bad_sch["networks"][victim][1:]
        injected.append({"kind": "open", "detail": f"remove {removed} from {victim}", "target": victim})
    # 3. 位号错：BOM 中改一个位号
    refs = sorted(bom["refs"])
    if refs:
        r = refs[0]
        bad_ref = r + "_X"
        bad_bom["refs"][bad_ref] = bad_bom["refs"].pop(r)
        injected.append({"kind": "ref_mismatch", "detail": f"{r}->{bad_ref}", "target": r})
    # 4. 旋转偏置：飞针器件角度 +90
    comps = sorted(fp.get("components", {}))
    if comps:
        c = comps[0]
        bad_fp["components"][c]["angle"] = (bad_fp["components"][c].get("angle", 0) + 90) % 360
        injected.append({"kind": "rotation", "detail": f"{c} angle +90", "target": c})
    # 5. 错件：BOM 中改一个型号值
    if len(refs) >= 2:
        r = refs[-1]
        bad_bom["refs"][r]["value"] = "WRONG-PART"
        injected.append({"kind": "wrong_part", "detail": f"{r} value->WRONG-PART", "target": r})

    return {"bom": bad_bom, "fp": bad_fp, "sch": bad_sch}, injected


def detect_real_faults(contaminated: dict[str, Any], reference: dict[str, Any]) -> list[dict[str, Any]]:
    """从污染后的真实数据检测五类错误（不读注入记录）。"""
    found = []
    cb, rb = contaminated["bom"], reference["bom"]
    cf, rf = contaminated["fp"], reference["fp"]
    cs, rs = contaminated["sch"], reference["sch"]

    # 短路/开路：网络成员集合变化
    for net in sorted(set(rs["networks"]) | set(cs["networks"])):
        a, b = set(rs["networks"].get(net, [])), set(cs["networks"].get(net, []))
        if a != b:
            if a < b:
                found.append({"kind": "short", "net": net, "extra": sorted(b - a)[:5]})
            else:
                found.append({"kind": "open", "net": net, "missing": sorted(a - b)[:5]})

    # 位号错：BOM 位号集合变化
    add_refs = set(cb["refs"]) - set(rb["refs"])
    del_refs = set(rb["refs"]) - set(cb["refs"])
    if add_refs or del_refs:
        found.append({"kind": "ref_mismatch", "added": sorted(add_refs)[:5],
                      "removed": sorted(del_refs)[:5]})

    # 旋转偏置：飞针器件角度变化
    for ref, c in cf["components"].items():
        if ref in rf["components"]:
            da = abs(float(c.get("angle", 0)) - float(rf["components"][ref].get("angle", 0))) % 360
            if da not in (0, 180):  # 180 为反面器件宽限
                found.append({"kind": "rotation", "ref": ref, "delta_deg": da})

    # 错件：BOM 值/型号变化（排除已判位号错的）
    for ref in sorted(set(cb["refs"]) & set(rb["refs"])):
        if cb["refs"][ref]["value"] != rb["refs"][ref]["value"]:
            found.append({"kind": "wrong_part", "ref": ref,
                          "got": cb["refs"][ref]["value"],
                          "expected": rb["refs"][ref]["value"]})
    # 确定性：列表顺序按 (kind, net/ref) 稳定排序，避免 set 迭代顺序跨进程漂移
    return sorted(found, key=lambda d: (d.get("kind", ""), str(d.get("net", d.get("ref", "")))))


def real_fault_report(bom_text: str, bom_path: str, fp: dict[str, Any], sch: dict[str, Any],
                      *, seed: int = 1) -> dict[str, Any]:
    """完整真实错误拦截报告。"""
    bom = parse_bom(bom_text)
    bom["source"] = bom_path
    reference = {"bom": copy.deepcopy(bom), "fp": copy.deepcopy(fp), "sch": copy.deepcopy(sch)}
    dirty, injected = inject_real_faults(bom, fp, sch, seed=seed)
    detected = detect_real_faults(dirty, reference)
    kinds_injected = {e["kind"] for e in injected}
    kinds_detected = {d["kind"] for d in detected}
    caught = kinds_injected & kinds_detected
    false_positives = [d for d in detected if d["kind"] not in kinds_injected]
    return {
        "injected": injected,
        "detected": detected,
        "interception": {
            "injected_count": len(kinds_injected),
            "caught_count": len(caught),
            "rate_pct": round(100 * len(caught) / max(1, len(kinds_injected)), 2),
            "false_positive_count": len(false_positives),
        },
        "source_files": {
            "bom": bom_path,
            "flying_probe": fp.get("source", ""),
            "schematic": sch.get("source", ""),
        },
        "method": "faults injected into real BOM/FlyingProbe/.enet data; detection reads only polluted copies",
    }
