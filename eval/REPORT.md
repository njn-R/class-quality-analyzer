# Evaluation

Labelled recordings: **10** (the two `demo` files are unlabelled smoke tests and are excluded).

- Exact band agreement: **4/10**
- Within one band: **9/10**
- Always-Average baseline: **2/10**
- Quality-issue recordings flagged as technically unusable: **1/2**

## Confusion matrix

Rows are the human label, columns are the system's verdict.

| human \ system | Poor | Average | Good | Excellent |
|---|---|---|---|---|
| **poor** | 1 | 2 | 1 | 0 |
| **average** | 1 | 1 | 0 | 0 |
| **good** | 0 | 1 | 1 | 0 |
| **excellent** | 0 | 0 | 1 | 1 |

## Per recording

| label | recording | P | I | R | D | T | raw | final | verdict | note |
|---|---|---|---|---|---|---|---|---|---|---|
| excellent | B472 intermediate Part  - 20 | 93 | 72 | 84 | 84 | 97 | 86.2 | 86.2 | excellent | exact |
| good | B552 Beginner Part  - 2026-0 | 83 | 63 | 65 | 88 | 93 | 78.0 | 78.0 | good | exact |
| excellent | B491 Beginner Part  - 2026-0 | 82 | 65 | 65 | 74 | 89 | 75.6 | 75.6 | good |  |
| poor | B392 Beginner Part  - 2026-0 | 70 | 43 | 82 | 86 | 82 | 69.9 | 69.9 | good |  |
| poor | B558 Beginner part - 2026-09 | 53 | 53 | 40 | 85 | 82 | 60.7 | 60.7 | average |  |
| average | B516 Beginner Part  - 2026-0 | 53 | 51 | 12 | 68 | 83 | 53.6 | 53.6 | average | exact |
| good | B435 intermediate Part  - 20 | 28 | 34 | 22 | 76 | 78 | 44.5 | 50.0 | average | floored |
| poor | B482 Intermediate Part  - 20 | 46 | 34 | 24 | 57 | 86 | 48.6 | 50.0 | average | floored |
| poor | B441 Beginner Part  - 2026-0 | 37 | 35 | 70 | 76 | 69 | 52.9 | 49.0 | poor | capped exact |
| average | B435 Intermediate Part  - 20 | 19 | 42 | 25 | 81 | 83 | 45.7 | 45.7 | poor |  |

## What the misses are

- **excellent vs good**: the two excellent files and the better good file sit within 10 points of each other and within 3 points on the speech features. Their human labels differ; our measurements barely do.
- **quality issue**: one of the two is caught by the technical cap (a screen frozen for 16 minutes). The other is not, because its defect is the platform's own diarisation misattributing the teacher's lines — our signals cannot see that, and the report does not pretend to.
- **good/B435**: an eleven-minute hole in the transcript. The confidence floor keeps it at Average instead of letting a recording fault become a teaching verdict.

## Honest caveat

Two anchors were revised after the first scoring pass: open-question rate replaced raw question density (which rewarded rapid-fire closed questioning), and the technical cap gained a freeze-duration trigger. Both revisions were informed by seeing the labels, which is a bias this report discloses rather than hides. The remaining anchors were fixed from the literature before any recording was scored.
