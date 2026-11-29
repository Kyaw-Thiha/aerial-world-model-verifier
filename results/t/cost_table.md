# T01 delivered clips, clusters and cost

Per-clip USD is the clip's own wall seconds x the list price (A100-80GB 2.50, A10G 1.10 USD/h); model load and image build sit outside a clip's seconds, so the sum is a lower bound and `modal billing report` is the authoritative number.

| generator | requested | delivered | decodable | correct length | clips with seconds | total wall h | USD est (lower bound) | USD/clip |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| solarwm | 110 | 105 | 105 | 105 | 0 | 0.00 | 0.00 | 0.0000 |
| sana | 55 | 55 | 55 | 55 | 55 | 1.76 | 4.40 | 0.0801 |
| anwm | 110 | 110 | 110 | 110 | 110 | 6.92 | 7.62 | 0.0692 |

## Independent path clusters per generator

A cluster is a path. `testable` paths are in X01's design envelope with a peak required lean >= 3 deg; the interval needs >= 10 clusters, and the point of this set is to reach >= 40.

| generator | testable paths with a clip | of testable paths in the set | with two seeds | requested peak >= 15 deg | achieved peak >= 15 deg | families covered |
| --- | --- | --- | --- | --- | --- | --- |
| solarwm | 43 | 43 | 43 | 25 | 26 | 9 |
| sana | 43 | 43 | 0 | 25 | 26 | 9 |
| anwm | 45 | 45 | 45 | 27 | 21 | 9 |

## Billing (authoritative), `modal billing report --start 2026-11-29 --end 2026-11-30`

| app | USD | note |
| --- | --- | --- |
| awmv-t-anwm | 8.21 | 110 clips |
| awmv-t-sana | 6.76 | 55 clips |
| awmv-t-solarwm | 4.60 | 105 campaign clips (the probe clip is in this app too) |
| awmv-t-readers | 2.23 | GeoCalib on every delivered clip |
| awmv-t-voyager | 1.77 | Part-2 attempt: weights download, image builds, containers stopped at the flash-attn ABI and package-mirror failures; no clip produced |
| awmv-t-rotations | 0.85 | DPVO on every delivered clip |
| awmv-t-collect | 0.02 | manifest reader |
| **Track T total** | **24.46** | ceiling 35 |
