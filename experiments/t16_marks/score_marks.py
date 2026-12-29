"""Score Kevin's marks. python score_marks.py MARKS.csv KEY.json   (needs numpy and pandas)

Signs follow the reader: forward and sideways as in moments.csv.
"""
import json
import sys

import numpy as np
import pandas as pd

F_PX, SCALE = 432.0, 1120 / 700  # focal length in an 864-wide picture; page pixels per such pixel


def score(marks, key):
    m = marks.merge(pd.DataFrame(key), on="picture")
    m = m[m.x1.notna()].copy()
    swap = m.x1 > m.x2
    m.loc[swap, ["x1", "y1", "x2", "y2"]] = m.loc[swap, ["x2", "y2", "x1", "y1"]].values
    th = np.arctan2(m.y1 - m.y2, m.x2 - m.x1)
    below = ((m.x1 - 560) * np.sin(th) + (m.y1 - 300) * np.cos(th)) / SCALE
    m["mark_forward"] = -np.degrees(np.arctan(below / F_PX))
    m["mark_sideways"] = -(np.degrees(th) - m.hidden_deg)
    for ax in ("forward", "sideways"):
        m[f"off_{ax}"] = (m[f"mark_{ax}"] - m[f"required_{ax}"]).abs()
    return m


def report(m):
    rep = m.groupby("number").filter(lambda g: len(g) > 1).groupby("number").mark_sideways.agg(np.ptp)
    print(f"repeats: {(rep <= 2).sum()} of {len(rep)} agree within 2 degrees")
    m = m.drop_duplicates("number")
    for model, g in m.groupby("model"):
        s, f = g[g.flag_sideways], g[g.flag_forward]
        yes = (s.off_sideways >= 3.5).sum() + (f.off_forward >= 4.5).sum()
        print(f"{model}: flags confirmed {yes} of {len(s) + len(f)} "
              f"(sideways {(s.off_sideways >= 3.5).sum()}/{len(s)}, forward {(f.off_forward >= 4.5).sum()}/{len(f)})")
        a = g[g.verdict == "approve"]
        bad = a[["off_forward", "off_sideways"]].max(axis=1) >= 7.5
        print(f"{model}: approved clips, moments off by 7.5 degrees or more: {bad.sum()} of {len(a)}")
        for ax in ("forward", "sideways"):
            e = (g[f"mark_{ax}"] - g[f"reader_{ax}"]).abs()
            print(f"  reader minus mark, {ax}: half within {e.median():.1f}, 90% within {e.quantile(.9):.1f} degrees")


if __name__ == "__main__":
    r = score(pd.read_csv(sys.argv[1]), json.load(open(sys.argv[2])))
    report(r)
    r.to_csv(sys.argv[1].replace(".csv", "-scored.csv"), index=False)
