"""SI 眼图噪声/串扰注入回归：眼高单调退化 + 可复现。"""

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
