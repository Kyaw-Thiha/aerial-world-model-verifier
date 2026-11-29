"""Track S: machine checks of every headline number in reports/S1_drift_robust_b.md.

    PYTHONPATH=. pixi run python experiments/s_checks.py
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
S = ROOT / "results/s/s1"
FAILS = []
N = 0


def check(name: str, value, expected, tol: float = 0.0) -> None:
    global N
    N += 1
    ok = (value == expected) if tol == 0 else (abs(float(value) - float(expected)) <= tol)
    if not ok:
        FAILS.append(f"{name}: got {value!r}, expected {expected!r} (±{tol})")
    print(("ok   " if ok else "FAIL ") + name + f" = {value!r}")


def main() -> None:
    s = json.load(open(S / "summary.json"))
    sec = json.load(open(S / "secondary.json"))
    diag = json.load(open(S / "uzh_45_diagnosis.json"))

    check("pre-reg", s["prereg"], "configs/s1_drift_robust_b_prereg.yaml")
    check("threshold B_0", s["thresholds"]["B_0"], 40.175, 1e-3)
    check("threshold B_a", s["thresholds"]["B_a"], 37.664, 1e-3)
    check("threshold B_b", s["thresholds"]["B_b"], 11.524, 1e-3)
    check("threshold B_c", s["thresholds"]["B_c"], 28.074, 1e-3)
    check("threshold B_d", s["thresholds"]["B_d"], 12.065, 1e-3)

    d = s["sim_detection"]
    check("B_0 feasible", d["feasible"]["B_0"], "4/57")
    check("B_0 feasible/80", d["feasible_over80"]["B_0"], "4/80")
    check("B_0 removal", d["removal"]["B_0"], "2/16")
    check("B_0 mirror", d["mirror"]["B_0"], "1/16")
    check("B_0 scale", d["scale"]["B_0"], "0/21")
    check("B_a removal", d["removal"]["B_a"], "2/16")
    check("B_b feasible", d["feasible"]["B_b"], "4/57")
    check("B_b feasible/80", d["feasible_over80"]["B_b"], "4/80")
    check("B_b removal", d["removal"]["B_b"], "14/16")
    check("B_b mirror", d["mirror"]["B_b"], "5/16")
    check("B_b scale", d["scale"]["B_b"], "10/21")
    check("B_b scale x0.5", d["scale_0.5"]["B_b"], "3/8")
    check("B_b scale x1.5", d["scale_1.5"]["B_b"], "7/13")
    check("B_b partial", d["partial"]["B_b"], "5/12")
    check("B_d removal", d["removal"]["B_d"], "14/16")
    check("B_d scale", d["scale"]["B_d"], "10/21")
    check("B_c removal", d["removal"]["B_c"], "5/13")
    check("B_c scale", d["scale"]["B_c"], "0/19")
    check("B_c coverage", d["coverage"]["B_c"], "44/50")
    check("B_b coverage", d["coverage"]["B_b"], "50/53")

    c = s["controls"]
    check("B_b yaw", c["B_b"]["yaw_flagged"], "4/57")
    check("B_b null", c["B_b"]["null_flagged"], "3/57")
    check("B_d yaw", c["B_d"]["yaw_flagged"], "3/57")
    check("B_0 yaw", c["B_0"]["yaw_flagged"], "4/57")

    f = sec["forward_loo"]
    check("B_0 forward_5 FR", f["B_0"]["outdoor_forward_5"]["rate"], 0.1481, 1e-4)
    check("B_b forward_1 FR", f["B_b"]["outdoor_forward_1"]["rate"], 0.0297, 1e-3)
    check("B_b forward_3 FR", f["B_b"]["outdoor_forward_3"]["rate"], 0.0467, 1e-3)
    check("B_b forward_5 FR", f["B_b"]["outdoor_forward_5"]["rate"], 0.1296, 1e-3)
    a4 = sec["all4_loo"]
    check("B_0 all4 forward_5 FR", a4["B_0"]["outdoor_forward_5"]["rate"], 0.0185, 1e-3)
    check("B_b all4 45_1 FR", a4["B_b"]["outdoor_45_1"]["rate"], 0.5536, 1e-3)
    check("B_0 all4 45_1 FR", a4["B_0"]["outdoor_45_1"]["rate"], 0.9310, 1e-3)

    check("45 decision", diag["decision"], "drift")
    check("45 clip fit", diag["outdoor_45_1"]["clip_gauge_fit_deg_median"], 24.436, 1e-2)
    check("45 seg2 fit", diag["outdoor_45_1"]["seg2_gauge_fit_deg_median"], 2.857, 1e-2)
    check("45 seg2/clip", diag["outdoor_45_1"]["seg2_over_clip"], 0.1169, 1e-3)
    check("sim45 control seg2/clip", diag["sim_45_control_summary"]["seg2_over_clip_median"],
          0.1116, 1e-3)
    mc = sec["mount_error_control"]["summary"]
    check("mount error wrong ratio", mc["seg2_over_clip_wrong_median"], 0.1609, 1e-3)
    check("mount refit noiseless E", sec["mount_refit_noiseless"]["E_recovered_deg"],
          4.9988, 1e-3)
    check("mount error refit reduction", mc["refit_reduction_median"], -0.0159, 1e-3)

    st = sec["step_error_by_mount"]
    check("step error 0 mount", st["0"]["median_step_deg"], 0.0496, 1e-3)
    check("step error 45 mount", st["45"]["median_step_deg"], 0.3655, 1e-3)
    check("implied noise 45", st["45"]["implied_rate_noise_deg_s"], 10.966, 1e-2)
    check("45_1 step error", sec["step_error_uzh"]["outdoor_45_1"]["median_step_deg"],
          0.3239, 1e-3)

    g = s["generated"]["B_b"]
    check("gen A median", g["A_flatness"]["median_clip_score"], 14.067, 1e-2)
    check("gen A flagged", g["A_flatness"]["flagged_at_sim_4of80"], "49/78")
    check("gen B median", g["B_level"]["median_clip_score"], 23.166, 1e-2)
    check("gen mirrored median", g["mirrored"]["median_clip_score"], 20.119, 1e-2)

    p = s["partial"]["B_b"]
    check("partial 10%", p["0.1"]["hit"], "5/5")
    check("partial 25%", p["0.25"]["hit"], "2/3")
    check("partial 50%", p["0.5"]["hit"], "3/4")
    check("partial 50% IoU", p["0.5"]["median_iou"], 0.782, 1e-3)

    check("jit cut", s["jit_abstain_cut"], 1.7312, 1e-3)
    check("jit abstain n", len(s["jit_abstain_clips"]), 20)
    sens = s["segment_sensitivity"]
    check("B_b@4s scale", sens["B_b@4s"]["scale"], "6/21")
    check("B_b@1s removal", sens["B_b@1s"]["removal"], "14/16")
    check("jit+B_b scale", sec["jit_plus"]["B_b"]["scale"], "15/19")
    check("jit+B_b mirror", sec["jit_plus"]["B_b"]["mirror"], "4/15")

    print(f"\n{N - len(FAILS)}/{N} checks passed")
    if FAILS:
        print("\n".join(FAILS))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
