# Morning report, 26 December 2026

**1. The claim the results support.** The check separates right from wrong tilt on flights with known
answers, where command-following scores do not; on clean paths both video models tilted the right
way, so how often models make this mistake is still open.

**The main gap is not closed.** The check found no mistake that a model made by itself.

**2. What happened in each step**

| Step | Result | Number that decided it |
|---|---|---|
| 1. Own mistakes, old clips | a weak lead, one path | `s_20`, 2 of 3 draws; 0 under the strict reading |
| 2. Held-out run | see below | 12 of 12, 5 of 5, 3 of 3 |
| 3. Clean paths | 25 pass, as you expected | largest heading step 7.0 degrees |
| 4. Pilot | all groups pass; matching picture chosen | heading error 1.5 degrees (SolarWM), 4.5 (SANA-WM) |
| 5. Full run | "these models tilt correctly here" | 0 own mistakes in 75 clips; 48 of 61 follow the turn |
| 6. Two methods | agree for SolarWM, narrow miss for SANA-WM | rank correlation 0.64 and 0.48, limit 0.5 |
| 8. Videos | done | 29 videos |

- **`s_20` was not confirmed.** With SolarWM's matching picture it tilts correctly on the new `s_20` path.
- **The camera assumption matters.** With the old picture, SolarWM's gain reads 0.56 or 0.76
  (reader), depending on the focal length assumed. With the matching picture it reads 0.95. So part
  of its earlier "too little tilt" was our set-up. H04 used the old picture, but its result barely
  changes with the focal length.

**3. Held-out result.** Run once. Correct flights accepted: 12 of 12. Tilt removed, caught: 5 of 5.
Mirrored, caught: 3 of 3, which is too few to judge under the rule. Only 28 of the 100 clips need
enough tilt to be tested.

**4. Spend.** 12.87 USD tonight, 19.16 USD since 25 December. No Modal apps are running.

**5. Videos**

- `/home/kevin/Documents/Projects/aerial-world-model-verifier/data/viz/highlights.mp4` (80 seconds)
- `/home/kevin/Documents/Projects/aerial-world-model-verifier/data/viz/index.html`

One suspected mistake (`s_20`, three near copies) looks real on video for roll. The reader's pitch is
clearly wrong there.

**6. Choices I made for you.** The main ones: SolarWM's heading could pass at either focal length; I
fixed a scoring error that had left out braking clips (no verdict changed); I ran one extra
focal-length check. The rest are in `docs/STATUS.md`.

**7. Needs you**

1. **Push to GitHub.** It was refused all night because your SSH key is locked. Nothing is lost.
   Run `ssh-add ~/.ssh/id_ed25519`, then `git push origin main`.
2. **The claim.** I suggest the one in point 1.
3. **Author names.**
4. **OpenCode key.** It expired at about 03:19. Only the last code tidy-up and file cleanup were
   left, so I ran them with Claude Sonnet workers instead. You need a new key for the next run.

The draft is 7 pages: `data/paper_draft_2026-12-26.pdf`.
