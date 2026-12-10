"""CI 用：验证案例 A 修复闭环（违规归零 + 裕量改善）。"""
import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "outputs"
b = json.loads((OUT / "ci_before.json").read_text(encoding="utf-8"))
a = json.loads((OUT / "ci_after.json").read_text(encoding="utf-8"))
assert a["summary"]["total_violations"] == 0, "skew fix must close violations"
assert a["summary"]["worst_margin_ps"] > b["summary"]["worst_margin_ps"], "margin must improve"
print("CI CLOSURE OK: violations",
      b["summary"]["total_violations"], "->", a["summary"]["total_violations"])
