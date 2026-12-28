# Use the tilt check

One command checks whether a drone video shows the tilt its flight path requires.

```bash
pixi run python -m src.tiltcheck VIDEO --path PATH.csv --fov 90 --model solarwm
```

- `VIDEO` is the clip to check.
- `--path PATH.csv` is the commanded path. Columns: `t, x, y, z, heading_deg`. `z` is up. Heading is in degrees from `+x`, counter-clockwise. Times are in seconds.
- `--fov` is the horizontal field of view in degrees.
- `--model` is `solarwm` or `sana`, or use `--limits FILE` with a calibrated limits yaml.
- `--out FILE` writes the json result. The default is `<video name>_tiltcheck.json` next to the video.
- `--readings FOLDER|FILE` uses saved readings instead of a GPU. Pass a folder that holds the GeoCalib json and the DPVO npz, or pass both files with `--readings reader.json --readings motion.npz`.

Path times and video frames are matched by time: frame `i` is at `i / fps`.

## Install

The plain environment needs no GPU for `--readings`:

```bash
pixi install
```

Without `--readings`, the check runs GeoCalib and DPVO locally. It needs OpenCV, PyTorch, GeoCalib and DPVO in a GPU Python environment:

- GeoCalib at commit `1dedb29f94fc11b896c5f572005978aeebccd67f`:
  `pip install git+https://github.com/cvg/GeoCalib@1dedb29f94fc11b896c5f572005978aeebccd67f`
- DPVO at commit `0ac95b656d1fda91c271d2a106460d19ad966fc7`:
  clone `https://github.com/princeton-vl/DPVO`, check out the commit, add Eigen 3.4.0, then `pip install --no-build-isolation .`. The build needs CUDA and clang.
- Download the DPVO weights `dpvo.pth` from the DPVO model link. Set `DPVO_ROOT` to the DPVO checkout and `TILTCHECK_DPVO_WEIGHTS` to the weights file.

The local run uses the same settings as our remote jobs: the clip is cut to the safe middle crop and blurred with sigma 0.8, GeoCalib runs at 224 px with batch size one on the `center` and `whole` inputs, and DPVO runs with 48 patches per frame (`PATCHES_PER_FRAME` 48, removal window 12, optimization window 8, patch lifetime 5). The local run without `--readings` is not tested end to end.

## Worked example

From the repository root, with real saved readings from `src/tiltcheck/example`:

```bash
TMP=$(mktemp -d)
ffmpeg -y -loglevel error -f lavfi -i testsrc2=s=864x480:r=16 -frames:v 81 "$TMP/clip.mp4"
pixi run python -m src.tiltcheck "$TMP/clip.mp4" \
  --path src/tiltcheck/example/path.csv --fov 90 --model solarwm \
  --readings src/tiltcheck/example --out "$TMP/verdict.json"
```

The path and readings are the real saved readings of the SolarWM development clip `m3__p12__correct` (night 3 test A, level `zero_0`). We ship no video, so the `testsrc2` pattern only stands in for the video; in `--readings` mode the frames are only used for frame count, frame rate and the still-picture check. The command prints one line and writes `$TMP/verdict.json`:

```text
pass: the gain is inside the limits; gain 0.879; estimated error 4.86 degrees; limits solarwm centre 0.934 width 0.460 (pass 0.474 to 1.394); limits source configs/t14_test_frozen.yaml; Late-tilt note (camera delay): -0.01 s, inside 0.20 s.
```

The same clip's `little_10` readings (10 degrees of tilt removed, in `src/tiltcheck/example/little_10`) give a `fail`:

```bash
pixi run python -m src.tiltcheck "$TMP/clip.mp4" \
  --path src/tiltcheck/example/path.csv --fov 90 --model solarwm \
  --readings src/tiltcheck/example/little_10 --out "$TMP/verdict_fail.json"
```

```text
fail: the gain is below the lower limit 0.474; gain 0.166; estimated error 7.65 degrees; limits solarwm centre 0.934 width 0.460 (pass 0.474 to 1.394); limits source configs/t14_test_frozen.yaml; Late-tilt note (camera delay): -0.21 s, inside 0.20 s.
```

## What the verdicts mean

The check compares the shown tilt with the required tilt from the path. It returns one of four verdicts, with exit code 0:

- `pass`: the gain is inside the limits. The video shows the tilt the path requires.
- `fail`: the gain is outside the limits. The video shows too little, too much or the wrong tilt.
- `unsure`: the limits could not decide, for example because the reader and camera gains disagree under limits that ask for that check.
- `path not followed`: the picture is still (median frame difference below 1.0), or the heading error from the camera motion is above 15 degrees. The tilt is not judged.

The result also gives the gain, the estimated tilt error in degrees, the limits used, and a late-tilt note. The late note is `Late-tilt note (camera delay): +0.03 s, inside 0.20 s` or `outside`. It is printed only and never changes the verdict.

The check refuses politely with exit code 2 when it cannot judge: no path, no field of view, an unknown model without `--limits`, a path shorter than the video, under 24 usable frames, required tilt spread under 2 degrees (the check says nothing on such a flight), or missing readings without the GPU stack.

The limits in `src/tiltcheck/limits.yaml` come from `configs/t14_test_frozen.yaml`: one centre per model and one shared width, alpha 0.025. The limit source is printed with every result.

## How well it works

One test on 24 new flights and 8 new drone photos, scored once (`reports/T14_test.md`):

- Best use: compare models with several clips each. With 5 flights, a shared tilt error of 5 degrees is found in at least 92% of draws. But 12% (SolarWM) and 21% (SANA-WM) of correct groups are flagged too. The command judges one clip at a time; for a group, compare the mean of the printed gains with the model's centre. The limits for a mean of 3, 5, 10 or 20 flights are under `group_limits` in `configs/t14_test_frozen.yaml`.
- One clip: 1 of 39 correct flights was wrongly rejected, and 5 of 21 with a second seed. An error must reach about 66% of the required tilt to be caught in 80% of clips. So a `pass` means "no gross error seen", not "the tilt is right".
- Missing tilt was caught in 12 of 12 flights, mirrored tilt in 7 of 10.

## What it cannot see

- A constant roll or pitch offset is not detected. It reaches 80% caught at no tested size in development.
- Late tilt is only a note, not part of the verdict.
- It judges tilt, not scene content, position, speed or altitude. Path adherence is only the heading and still checks above.
- It says nothing when the required tilt barely changes (spread under 2 degrees).
- The shipped limits were fitted on our development clips for SolarWM and SANA-WM. Use `--calibrate` for another model. Gentle flights (under 10 degrees of required tilt) have fewer development clips, so treat them with care.

## What GPU it needs

`--readings` runs on CPU and needs no GPU or keys. A local run without `--readings` needs a CUDA GPU. Our runs used an A10 (24 GB) GPU. From the remote code estimates, GeoCalib takes 0.18 s per 224 px image and DPVO takes 2 s per clip, which is about 30 s per clip plus model load for the `center` and `whole` inputs. The cost ledger gives 0.009 to 0.03 USD per 81-frame clip for the GeoCalib reader. GPU memory was not measured in our code or cost ledger.

## How to calibrate a new model

Put one subfolder per correct clip in a folder. Each subfolder holds `path.csv` and either a video or saved readings (the reader json and the DPVO npz). Then run:

```bash
pixi run python -m src.tiltcheck --calibrate clips_folder --model newmodel \
  --fov 90 --out newmodel_limits.yaml
```

`--fov` is needed when a clip has a video without saved readings. Each clip is checked for a valid path, spread at least 2 degrees, at least 24 usable frames, and path followed. Clips that fail are listed as skipped. The command fits one centre for the new model and one shared width (variant c, alpha 0.025) and writes a limits yaml you can pass back with `--limits newmodel_limits.yaml`.

With fewer than 15 usable clips it prints a warning: wrong rejections stay under 10% on average from 10 clips for SolarWM and 15 for SANA-WM (`reports/T14_check_dev.md`).

## `--reader camera` (experimental)

**It failed its test. Do not rely on it.** On real flights with a 45 degree camera it refused 14 of 16 windows, and 1 of the 2 it read was within 2 degrees (`reports/T15_quick_run.md`).

It works out how the camera turned by following points from frame to frame, starting from a tilt you give. It needs no GPU, and took about 25 seconds per 81-frame clip on a busy laptop.

```bash
pixi run -e vision python -m src.tiltcheck VIDEO --path PATH.csv --fov 90 \
  --reader camera --start-level --camera-pitch 0
```

- `--start-level`, or both `--start-roll` (right wing down is positive) and `--start-pitch` (nose down is positive), in degrees: the drone's tilt at the first frame. Without them it refuses.
- `--camera-pitch`: the camera's mounting angle. 0 looks straight ahead, -45 looks 45 degrees down.
- It prints the tilt gain and the bank gain (1 means the video shows what the path requires), or `can't read` with the reason, and a note on whether the video started on time. **It gives no pass or fail**: the limits above were fitted on the other reader.

Worked example (the clip is in `data/`, which is not on GitHub):

```bash
pixi run -e vision python -m src.tiltcheck data/t13/clips/solarwm/testA/m3__p12__correct/clip.mp4 \
  --path src/tiltcheck/example/path.csv --fov 90 --reader camera --start-level --camera-pitch 0
```

```text
tilt gain 0.934; bank gain 0.941; no pass or fail with this reader; starts on time (ratio 1.08); experimental: failed its test on real 45-degree flights (refused 14 of 16 windows, 1 of the 2 read within 2 degrees).
```

On two other clips it gave `bank gain not enough bank to judge` (SolarWM `ng1`) and `can't read: reading every 2nd frame differs by 7.8 degrees` (SolarWM `nm5`).

What it cannot see:

- A wrong starting tilt. It has no way to notice it.
- Fast turning: it lost the drone's rotation on most 45 degree windows.
- Sometimes a wrong answer passes its own self-check (18 degrees wrong on one real window).
- Generated video: a scene that changes shape looks like camera turning.
- Dropped frames: the path is matched to the video at a fixed frame rate.
- The "starts late" note needs a path that turns early, and its margin is thin.
