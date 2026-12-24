# Runs V, which piece values make Kairos play best: protocol

Written 24 December 2026, before any game of these runs. The SHA-256 of this file is in the commit messages of the runs on the `odds` branch.

- **Question (paper, Section 21.6).** If the piece values measured in this project are useful, Kairos should play better with them than with 1, 3, 3, 5, 9.
- **Engine.** Kairos as in run X, without its two networks, the tables for normal chess and all terms about one kind of piece, on both sides. BASE has the values of normal chess. NEW has another list, given by `KAIROS_VALUES=pawn,knight,bishop,rook,queen` (`data/engine_tests/kairos_values.patch`). The list `1,3,3,5,9` gives exactly the searches of BASE (checked on 12 positions).
- **Lists.** The Pawn is 1 and Knight, Bishop and Rook add up to 11 in every list, as in normal chess, so the lists differ in how they share the value and not in its size. My results have no single value for a Pawn, so it can't be tested here.

| Run | Source | Knight | Bishop | Rook | Queen |
|:--|:--|:--:|:--:|:--:|:--:|
| VR | results, pieces missing at level B (0.94, 1, 0.56, 3.51) | 4.14 | 4.40 | 2.46 | 15.44 |
| VM | moves on real boards, Kairos games (1.20, 1, 0.51, 2.68) | 4.87 | 4.06 | 2.07 | 10.88 |
| VF | forum post (1, 1, 0.60, 3) | 4.23 | 4.23 | 2.54 | 12.69 |
| VK | Kairos's own fitted values (0.54, 1, 0.61, 1.59) | 2.76 | 5.12 | 3.12 | 8.13 |
| VQ | as VR, with the Queen at 9 | 4.14 | 4.40 | 2.46 | 9 |

- **Games.** 10,000 positions per move ±15%, the 2,000 even openings of the earlier engine tests, each with both colours, 4,000 games per run.
- **Main tests.** The Elo of VR and of VM against BASE, clustered by opening, two-sided at 5%, Holm's correction over the two (`scripts/engine_tests.py report`). VF, VK and VQ, and any comparison between lists, are exploratory.
- Games that end in a protocol error, an illegal action or a missing move are left out and counted. If they are more than 1% of a run, I also count each as a loss for the side that caused it.
- **What I will conclude.** VR and VM better: the values are useful to an engine. Not better: they describe what a missing piece costs and don't make this engine stronger, and the paper says so.
- **Limits.** The other weights of Kairos were fitted together with its own values, both sides leave out the networks, and it is one engine at one strength.
