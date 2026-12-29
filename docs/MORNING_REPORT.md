# More checks, 29 December 2026 (0 USD)

## 1. What the tool prints

SANA-WM `g3__p05__correct`:

```text
gain check not run: no model given; pass --model solarwm or --model sana, or pass --limits FILE
1.8 to 2.3 s: forward tilt late, needs 4.1 degrees nose down, shows 8.8 nose up
3.6 to 4.2 s: forward tilt too large, needs 2.5 degrees nose up, shows 11.1 nose up
1.7 to 2.1 s: sideways tilt reversed, needs 4.7 degrees right, shows 9.5 left
2.2 to 2.7 s: sideways tilt too large, needs 3.6 degrees right, shows 20.7 right
3.1 to 3.6 s: sideways tilt reversed, needs 4.4 degrees left, shows 9.2 right
clip: reject (experimental)
```

SolarWM `m3__p12__correct`:

```text
gain check not run: no model given; pass --model solarwm or --model sana, or pass --limits FILE
1.5 to 3.2 s: sideways tilt missing, needs 4.0 degrees right, shows 3.0 left
clip: reject (experimental)
```

## 2. What works, what failed, what was not tested

- **Works:** from a video and its path file (field of view in `fov_deg`), with no model name and no DPVO, the tool says when, which way and by how much, then reject, approve or can't tell. It reproduces all 571 saved stretches. The second marking page loads.
- **Falls short:** two live runs of the same clip differ a little (SANA-WM sizes by up to 0.4 degrees, a SolarWM start by 0.1 s), so a case near a limit could change. A clip took about 1.5 minutes on the laptop. The kit note's "can't tell" counts match a 1.5 s rule, not the 1 s in the handoff; I kept 1 s.
- **Not tested:** any new clip, scoring marks with `score_marks.py`, and videos other than 81 frames at 16 fps from real files. Live runs covered two clips we had already seen.

## 3. What a drone company still can't rely on

- **A rejection.** Nobody has shown that rejected SANA-WM clips are really wrong.
- **An approval.** It only means no error of about 10 degrees lasting 1 second or more was seen.
- **That the video flew the path.** The diagnosis does not check it.
- **One answer.** The old gain check can say "pass" where the diagnosis says "reject". The worked example in `docs/USE_THE_CHECK.md` does exactly that.

## 4. What Kevin does next

Open `/home/kevin/Documents/Projects/aerial-world-model-verifier/data/t16/marks/mark-the-horizon-2.html`, mark it, and paste the marks in the Claude project.

45 pictures from 14 SANA-WM and 6 SolarWM clips. Use "Can't see the horizon" when unsure. Don't open `key.json` first. The rule was committed before the sheets were made (`configs/t16_marks_prereg.yaml`). Then:

```bash
pixi run -e vision python experiments/t16_marks/score_marks.py MARKS.csv data/t16/marks/key.json
```
