"""SI 眼图噪声/串扰注入回归：眼高单调退化 + 可复现。"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.solvers.si import eye_diagram, prbs7, idft, si_report  # noqa: E402
from lcv.graph import build_from_file  # noqa: E402


def _h():
    h = [0.0] * 16
    h[0], h[1], h[2] = 0.15, 0.6, 0.25  # 主瓣 + ISI
    return h


def test_eye_height_degrades_with_noise():
    bits = prbs7(256)
    clean = eye_diagram(_h(), bits)["eye_height"]
    noisy = eye_diagram(_h(), bits, noise_v=0.05)["eye_height"]
    assert noisy < clean


def test_eye_height_degrades_with_crosstalk():
    bits = prbs7(256)
    clean = eye_diagram(_h(), bits)["eye_height"]
    xt = eye_diagram(_h(), bits,
                     crosstalk=(_h(), bits), coupling=0.3)["eye_height"]
    assert xt < clean


def test_noise_deterministic():
    bits = prbs7(256)
    a = eye_diagram(_h(), bits, noise_v=0.08, seed=7)
    b = eye_diagram(_h(), bits, noise_v=0.08, seed=7)
    assert a == b


def test_impairments_reported():
    r = eye_diagram(_h(), prbs7(256), noise_v=0.05, coupling=0.1)
    assert r["noise_v"] == 0.05 and r["coupling"] == 0.1 and r["seeded"]


def test_si_report_exposes_crosstalk_source():
    g = build_from_file("outputs/case_b_before.json")
    imp = si_report(g, "FB", noise_v=0.03, coupling=0.08, include_crosstalk=True)
    assert imp["crosstalk_source_net"] is not None
    assert imp["noise_coupling_assumptions"]["noise_v"] == 0.03


def test_eye_height_absolute_physical_bound():
    """眼高绝对边界：无损信道（无 ISI）眼高应等于满摆幅 2.0（±1 电平）。

    现有测试只测"损伤使眼高下降"的相对关系，若算法系统性算错绝对量
    （如把满摆幅算成 1.3）不会被发现。此测试锁定物理上限。
    """
    h_ideal = [1.0]  # 无 ISI 的理想信道，直流增益 1
    bits = prbs7(256)
    eye = eye_diagram(h_ideal, bits)
    assert abs(eye["eye_height"] - 2.0) < 1e-6, eye["eye_height"]
    # 任何损伤都不得让眼高超过物理上限
    for kwargs in ({"noise_v": 0.05}, {"noise_v": 0.2}, {"coupling": 0.3}):
        e = eye_diagram(h_ideal, bits, crosstalk=(h_ideal, bits), **kwargs)
        assert 0.0 <= e["eye_height"] <= 2.0 + 1e-6, (kwargs, e["eye_height"])


def test_idft_impulse_and_delay():
    """IDFT（眼图时域变换基础）基本性质：常数为冲激、线性相位为时移。

    S21 全 1（全通无失真）→ 时域 δ[0]；
    S21=e^{-j2πkτ/n}（纯时延）→ 冲激移到 k=τ。
    """
    import cmath
    n = 8
    h = idft([complex(1, 0)] * n)
    assert abs(h[0] - 1.0) < 1e-9
    assert all(abs(x) < 1e-9 for x in h[1:])

    tau = 2
    s = [cmath.exp(-1j * 2 * math.pi * i * tau / n) for i in range(n)]
    h2 = idft(s)
    peak = max(range(n), key=lambda k: h2[k])
    assert peak == tau, (peak, h2)
    assert h2[tau] > 0.99


def test_prbs7_mathematical_properties():
    """PRBS7（眼图输入源）硬性质：周期127、64/63均衡、1游程≤7、0游程≤6。

    若 LFSR 抽头或反馈逻辑错了，眼高/眼宽的统计分布会失真，
    而现有测试只测"损伤使眼高下降"的相对关系，发现不了序列本身错误。
    """
    s = prbs7(300)
    # 最大周期 127
    assert all(s[i] == s[i + 127] for i in range(127))
    period = s[:127]
    assert sum(period) == 64 and period.count(0) == 63
    # 游程长度上界（m序列性质）
    def max_run(seq, val):
        mx = cur = 0
        for b in seq:
            cur = cur + 1 if b == val else 0
            mx = max(mx, cur)
        return mx
    assert max_run(period, 1) <= 7
    assert max_run(period, 0) <= 6
    assert any(period)  # 非退化


def test_eye_width_isi_limitation_disclosed():
    """已知边界：眼宽对纯ISI不敏感（分位数抹平跳变），披露而非伪造收窄数据。

    归一化直流增益的ISI信道下眼高仍=2.0、眼宽仍=1.0，这是趋势级模型简化；
    此测试记录事实，防止把眼宽当ISI抖动权威指标。
    """
    h_isi = [0.3, 0.5, 0.2]  # 直流增益=1
    e = eye_diagram(h_isi, prbs7(256))
    assert e["eye_width_ui"] == 1.0  # 已知：不随ISI收窄
    assert abs(e["eye_height"] - 2.0) < 1e-6
