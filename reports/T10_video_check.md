# Video check of the suspected own mistakes

A check by the coordinating agent, not a human label. It is not used in any count. Each clip was
watched as stills with the overlay. All clips are development clips.

| Clip | Result | What the picture shows |
|---|---|---|
| `main_s_20_A_flatness_g0` | agrees on roll, reader looks wrong on pitch | The far ridge stays almost level at frame 30, where the path needs 19 degrees of roll. Later the picture rolls the other way, but too little and too late. |
| `main_s_20_A_flatness_g1` | the same | A near copy of the first draw. |
| `main_s_20_A_flatness_g2` | the same (not counted by the rule) | A near copy of the first draw. |

**Agrees: 3 on roll. Reader looks wrong: 3 on pitch. Path not followed: 0. Can't tell: 0.**
This is one path, not three cases.

- **The reader's pitch is wrong here.** In the first frames the camera is level, but the reader
  gives about 41 degrees of pitch. Most frames are also marked as uncertain. So the combined
  reader gain of 0.10 is too low to trust as a size.
- **The mistake does not depend on that pitch.** On roll alone the reader gives 0.39 to 0.40 and
  camera motion gives 0.43 to 0.50 (`results/t5/h04_scores_fov122.csv`). Both say too little roll.
- **How sure this is:** a real lead on roll, on one path. It is not proof that the model makes
  this mistake often.
