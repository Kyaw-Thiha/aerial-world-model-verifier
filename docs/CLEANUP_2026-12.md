# Clean-up to one folder, December 2026

Done 25 December 2026. Everything now lives in `aerial-world-model-verifier` on branch `main`.

## What was found

Most of the older `awmv-*` folders had already been removed on 29 November; their ignored files were
packed into `awmv-archive/worktree-ignored/`. `git worktree list` showed only the main folder, there
were no stashes, and no process was using either remaining folder.

| Folder | Kind | Size | Files git did not hold | Decision |
|---|---|---|---|---|
| `awmv-t` | leftover directory, not a checkout | 8.6 MB | 37 (`results/t01/depicted`) | saved, now committed; remove |
| `awmv-archive` | backup, not a checkout | 4.6 GB | 76 (bundles, archives, Track C data) | saved to `data/rescued/awmv-archive`; remove |
| `track-d-verdict-stat.bundle` | git bundle | | | moved to `data/rescued/` |

The rescue script ended with `NOTHING LEFT TO SAVE`, with no `LINK`, `SECRET` or `REPO` line.
Eleven archives hold a `.env` link or copy. The copies have no key name that MAIN lacks.
`third_party/anwm` is a real folder at `657a802` with no changes.

## Branches

The five branches V, Q, R, T and S were merged without conflict, using the union setting for the
five index files. Only `track-g-segments` (`3fe20cc`, `cdfdbf3`) stays unmerged, as intended.
Every local branch has a tag `rescue-2026-12/<branch>`, and `data/rescued/all-refs-2026-12.bundle`
holds all refs and verifies. The four frozen config hashes are as expected.

The union merge left repeated section numbers in `docs/DATA.md` (8, 11 to 14, 18, 19). They are
different sections from different tracks; nothing was renumbered, so old citations still work.

## Data restored into this folder

Unpacked from the archives because scripts read them: `data/l01`, `data/m02_inputs`, `data/t01`,
`results/h04/paths/paths.npz`, `results/i01_spike`. Fourteen scripts that pointed into other folders now use paths in
this one. The experiments were not rerun.

## Tests

After the merge and the path changes: 371 passed, 4 skipped, 0 failed.
