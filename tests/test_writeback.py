"""闭环写回逻辑单元测试（不依赖 EDA 会话）。

write_back() 依赖 lceda-pro invoke 子进程和写前核对，此前只能靠真实会话实测，
而实测会话已失效、证据未入库。本测试 mock 掉外部依赖，守护写回的纯逻辑：
- 写前核对不通过必须拒绝（防误写护栏）
- 无 diff 时短路、不调用 EDA
- 回读核对（verified）的判定：一致→True，不一致→False
- EDA 返回 ok=false 时必须上抛而非误报成功
"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.graph.builder import graph_from_json  # noqa: E402
from lcv.graph.model import SemanticGraph, Stackup, Layer, Material, Track, Via  # noqa: E402
import lcv.writeback as wb  # noqa: E402


def _g():
    st = Stackup(layers=[Layer(1, "L1", "signal", 1.4, Material("FR4", 4.5))])
    g = SemanticGraph("t", st)
    g.tracks = [Track("t1", "A", 1, 0, 0, 100, 0, 10)]
    g.vias = [Via("v1", "A", 100, 0, 24, 12)]
    return g


def _envelope(ok, readback):
    """构造 lceda-pro invoke 的 stdout（含 electron 噪音行 + JSON）。"""
    noise = "[1211/000000.000:ERROR:electron] noise line\n"
    payload = json.dumps({"ok": True, "value": {"ok": ok, "readback": readback}})
    return SimpleNamespace(stdout=noise + payload + "\n", stderr="")


def test_precondition_failure_rejects_write_back(monkeypatch=None):
    """写前核对失败时，write_back 必须拒绝且不产生任何 ops。"""
    before, after = _g(), _g()
    after.tracks = [Track("t2", "A", 1, 0, 0, 100, 0, 10)]
    # monkeypatch check_precondition 返回拒绝
    orig = wb.check_precondition
    wb.check_precondition = lambda s, g: (False, "before 快照过期")
    try:
        rep = wb.write_back("sess", before, after)
        assert rep.ok is False
        assert rep.op_count == 0
        assert rep.verified is False
        assert "过期" in rep.errors[0]["error"]
    finally:
        wb.check_precondition = orig


def test_no_diff_short_circuits_without_eda_call():
    """before==after 时短路：op_count=0 且 verified=True，不触发 EDA。"""
    orig_run = __import__("subprocess").run

    def boom(*a, **k):
        raise AssertionError("无 diff 时不应调用 EDA")

    __import__("subprocess").run = boom
    wb.check_precondition = lambda s, g: (True, "ok")
    try:
        rep = wb.write_back("sess", _g(), _g())
        assert rep.ok is True
        assert rep.op_count == 0
        assert rep.verified is True
    finally:
        __import__("subprocess").run = orig_run


def test_write_back_verified_when_readback_matches():
    """回读数 = before 计数 + delta 时 verified=True。"""
    before = _g()  # 1 track, 1 via
    after = _g()
    after.tracks = [Track("t1", "A", 1, 0, 0, 100, 0, 10),
                    Track("t2", "A", 1, 0, 0, 100, 0, 10)]  # +1 line
    wb.check_precondition = lambda s, g: (True, "ok")
    orig_run = __import__("subprocess").run
    __import__("subprocess").run = lambda *a, **k: _envelope(
        True, {"line": 2, "via": 1, "pour": 0})  # 期望 line=1+1=2
    try:
        rep = wb.write_back("sess", before, after)
        assert rep.ok is True and rep.verified is True
        assert rep.expected_delta == {"line": 1, "via": 0, "pour": 0}
    finally:
        __import__("subprocess").run = orig_run


def test_write_back_unverified_when_readback_mismatch():
    """回读数与期望不符时 verified=False（对应留存的失败报告 ok=False）。"""
    before = _g()
    after = _g()
    after.tracks = before.tracks + [Track("t2", "A", 1, 0, 0, 100, 0, 10)]
    wb.check_precondition = lambda s, g: (True, "ok")
    orig_run = __import__("subprocess").run
    __import__("subprocess").run = lambda *a, **k: _envelope(
        True, {"line": 99, "via": 1, "pour": 0})  # 期望 2，实际 99 → 不一致
    try:
        rep = wb.write_back("sess", before, after)
        assert rep.verified is False
        assert rep.ok is False  # ok = v.ok and verified
    finally:
        __import__("subprocess").run = orig_run


def test_write_back_eda_failure_not_reported_success():
    """EDA 返回 value.ok=false 时 report.ok 必须为 False，不得误报成功。

    设计上 value.ok=false 不抛异常（用 report 表达失败），仅 envelope 层失败
    才抛 RuntimeError。此处锁定业务层失败不会伪装成成功。
    """
    before, after = _g(), _g()
    after.tracks = before.tracks + [Track("t2", "A", 1, 0, 0, 100, 0, 10)]
    wb.check_precondition = lambda s, g: (True, "ok")
    orig_run = __import__("subprocess").run
    __import__("subprocess").run = lambda *a, **k: _envelope(False, {})
    try:
        rep = wb.write_back("sess", before, after)
        assert rep.ok is False, "value.ok=false 不得报成功"
    finally:
        __import__("subprocess").run = orig_run
