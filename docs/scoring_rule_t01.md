# Scoring rule for the 160 clips

Written 25 December 2026, before any tilt score was computed on these clips. Before writing it I looked only at file counts: 55 SANA-WM and 105 SolarWM-5B clips, 81 frames each, no missing or black readings.

## Question
Does the tilt shown in a generated flight fit the motion it was asked to fly?

## Main score: tilt gain, pitch and roll together
gain = sum over axes of cov(required, shown) / sum over axes of var(required)

1 is the right amount of tilt, 0 is none, below 0 is tilt the wrong way.

Why this one, from the purpose of the research:
- Physics fixes the whole tilt direction, so both axes count. Each counts by how much tilt the motion demands on it. An axis the motion barely uses says nothing about physics, and the old equal-weight average let it dominate.
- It removes a constant offset per axis, because the reader has scene bias.
- Plain angle error in degrees is rejected as the main score. It mixes in that bias, and separated right from wrong tilt poorly on earlier clips (AUROC 0.60 to 0.63).

This choice was made after seeing the earlier 25-path clips, so those are development data. The 160 clips are the test.

## Fixed in advance
- Eligible clip: at least 24 frames, 2 degrees of spread in required tilt, and 12 frames and 20% of frames needing 10 degrees or more. Path inside the design envelope.
- Unit: the path. Median over clips, 95% interval from 5,000 resamples of paths, seed 1.
- Each clip: "fits" if gain is 0.5 to 1.5, "too little" below 0.5 (including wrong way, below 0), "too much" above 1.5.
- Each model: "responds to the path" if the roll-only interval is above 0 and above the roll score against mismatched paths. "Under-tilts" if the upper end of the main interval is below 0.7. "About right" if the whole interval is within 0.7 to 1.3. Otherwise "unclear".
- Roll only is always reported beside the main score. Every turning path here shares one forward-tilt profile, so only roll shows that tilt follows the particular path.
- Models are compared on the same paths, seed 42 only, by the median paired difference.

## Secondary, reported whatever they show
Old equal-weight score; correlation between required and shown tilt; gain by manoeuvre and by required peak tilt; agreement between the two SolarWM seeds; results without the scene swaps.

## Limits known now
Required tilt comes from the requested path, not from the motion recovered from the video. A low gain can therefore mean wrong tilt or a path not followed. The reader itself reads about 0.86 on correct simulated flights, so 0.86 rather than 1 is what a correct model would score.
