"""Track Q, Part B: render the machine tables from the stored Q2 results.

Reads results/q/q2/{sim,uzh,hover,generated_gain}.json only; no computation.

    PYTHONPATH=. pixi run python experiments/q2_tables.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

OUT = ROOT / "results/q/q2"
CONDS = ("feasible", "tilt_removed", "mirrored_roll", "tilt_scaled", "partial")
TIERS = ("F0", "C2", "R")


def load(name):
    return json.loads((OUT / f"{name}.json").read_text())


def sim_tables(d: dict) -> list[str]:
    L = ["## Sim: matched-threshold verdicts (per-cell calibration, primary)", "",
         "One row per (arm, tau). The counts are from draw 1 for tau>0 and the single draw at "
         "tau=0; the across-draw range is in `sim.json`.", "",
         "| arm | tau | tier | feasible | tilt_removed | mirrored_roll | tilt_scaled | partial | median score |",
         "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for arm in ("reader", "level_dpvo", "oracle_dpvo"):
        keys = [k for k in d["cells"] if k.startswith(arm + "|")]
        keys.sort(key=lambda x: (float(x.split("tau")[1].split("|")[0]),
                                int(x.split("|d")[1])))
        for k in keys:
            c = d["cells"][k]
            tau = k.split("tau")[1].split("|")[0]
            draw = k.split("|d")[1]
            if draw not in ("0", "1"):
                continue
            for tier in TIERS:
                t = c["tiers"][tier]["matched"]
                L.append(f"| {arm} | {tau} | {tier} | {t.get('feasible','-')} | "
                         f"{t.get('tilt_removed','-')} | {t.get('mirrored_roll','-')} | "
                         f"{t.get('tilt_scaled','-')} | {t.get('partial','-')} | "
                         f"{c['median'][tier]:.2f} |")
    L += ["", "## Sim: false-reject against the tau=0 calibration (fixed threshold, "
              "exploratory)", "",
          "LOSSO thresholds fitted on the tau = 0 arm of the same kind, then applied unchanged "
          "to every tau.", "",
          "| arm | tier | base | tau 2 | tau 5 | tau 10 | doubling |",
          "| --- | --- | --- | --- | --- | --- | --- |"]
    for k, v in d["tolerance_fixed"].items():
        s = v["series"]
        L.append(f"| {k.split('|')[0]} | {k.split('|')[1]} | {v['base_count']:.0f}/80 | "
                 f"{s['2.0']['median']}/80 | {s['5.0']['median']}/80 | "
                 f"{s['10.0']['median']}/80 | {v['theta_double_deg']} |")
    L += ["", "## Sim: strata at the oracle start (draw 1)", "",
          "| arm | tau | tier | forest feasible | forest removals | mount 30/45 feasible | "
          "mount 30/45 removals |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for tag in ("oracle_dpvo|tau0|d0", "oracle_dpvo|tau5|d1", "oracle_dpvo|tau10|d1"):
        c = d["cells"][tag]
        for tier in TIERS:
            L.append(f"| oracle | {tag.split('tau')[1].split('|')[0]} | {tier} | "
                     f"{c['strata'][tier + '|forest']['feasible']} | "
                     f"{c['strata'][tier + '|forest']['tilt_removed']} | "
                     f"{c['strata'][tier + '|mount_30_45']['feasible']} | "
                     f"{c['strata'][tier + '|mount_30_45']['tilt_removed']} |")
    return L


def uzh_tables(d: dict) -> list[str]:
    L = ["", "## UZH 60-frame blocks: residual and flag rate vs start error", "",
         "| start | tau | tier | median deg | p90 deg | LOSSO flags (per-level threshold) | "
         "flags (tau=0 threshold) |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for kind in ("truth_start", "level_start"):
        for tau in ("0", "2", "5", "10"):
            key = f"{kind}|tau{tau}" if tau != "0" else f"{kind}|tau0"
            c = d[key]
            fx = d.get(f"fixed|{kind}|tau{tau}", {})
            for tier in TIERS:
                L.append(f"| {kind} | {tau} | {tier} | {c[tier]['median']:.2f} | "
                         f"{c[tier]['p90']:.2f} | {c[tier]['losso_flags']} | "
                         f"{fx.get(tier, {}).get('losso_flags', '-')} |")
    return L


def hover_table(d: dict) -> list[str]:
    L = ["", "## Hover reality: true tilt at the start of a detected hover episode", "",
         "| population | episodes | median deg | p90 deg | max deg |", "| --- | --- | --- | --- | --- |"]
    for k in ("uzh", "tii", "sim"):
        s = d.get(f"{k}_summary")
        if not s:
            L.append(f"| {k} | 0 | - | - | - |")
            continue
        L.append(f"| {k} | {s['n']} | {s['median']:.2f} | {s['p90']:.2f} | {s['max']:.2f} |")
    L += ["", "| flight | episodes | lean at episode start (deg) |", "| --- | --- | --- |"]
    for k in ("uzh", "tii"):
        for f, v in d[k].items():
            L.append(f"| {f} | {v['n_episodes']} | "
                     f"{', '.join(f'{x:.2f}' for x in v['lean_at_start_deg']) or '-'} |")
    return L


def gen_table(d: dict) -> list[str]:
    L = ["", "## Generated video (H04 arm A): tilt gain vs start attitude", "",
         "| arm | tau | clips | paths | median gain | 95% CI | median SE | median R2 | "
         "required spread deg |", "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for k, v in d["cells"].items():
        ci = "descriptive" if v["lo"] is None else f"{v['lo']:.2f} to {v['hi']:.2f}"
        name, tau = k.split("|tau")
        L.append(f"| {name} | {tau} | {v['n_clips']} | {v['n_paths']} | {v['median']:+.2f} | "
                 f"{ci} | {v['median_se']:.2f} | {v['median_r2']:.2f} | "
                 f"{v['median_req_spread_deg']:.1f} |")
    return L


def main() -> int:
    sim = load("sim")
    uzh = load("uzh")
    hover = load("hover")
    gen = load("generated_gain")
    L = ["# Q2 machine tables", "",
         "Regenerate with `PYTHONPATH=. pixi run python experiments/q2_tables.py`. "
         "Populations, thresholds and the injection rule are fixed in "
         "`configs/q_start_power_prereg.yaml`."]
    L += sim_tables(sim)
    L += uzh_tables(uzh)
    L += hover_table(hover)
    L += gen_table(gen)
    (OUT / "tables.md").write_text("\n".join(L) + "\n")
    print("\n".join(L[:6]))
    print("wrote", OUT / "tables.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
