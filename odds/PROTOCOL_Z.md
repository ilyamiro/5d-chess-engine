# Run Z, is the move between runs M/W and Y1 chance? Protocol

Written 19 December 2026, about 12:00, before any game of this run was played. Its SHA-256 is in NEXT_STEPS.md and in the commit message of every run of Z on the fork's `odds` branch.

## The question

On the same two-timeline positions (Y1's 1,970 positions of run M and 5,760 of run W), the mean cost of a Rook, a Knight and a Bishop taken from the last board was 55.2 and 100.6 Elo in the original runs M and W (gap W minus M 45.3, 95% interval 30 to 60), and 67.6 and 88.4 in Y1 (gap 20.8, 8 to 33). The two runs moved apart by about 3.4 standard errors. The checks in `data/why/nights/README.md` found no cause: W and Y used byte-identical binaries and the same settings, the machines differ only by chance, the engine chooses the same first move within and across runs, the two games of a pair are independent, and Y1's two copies agree with each other.

Three explanations are left.

- **(H0) Chance.** The original runs were unlucky, and I noticed the gap because it was the largest.
- **(H1) The setup of the original runs.** Something that differs between the original runs and Y1 and that the checks didn't catch: the other lines in the same book (the engine keeps some caches between games), the shard layout, M's older build (kairos `25309cc0…` instead of `0db3b319…`) or the older workflow file.
- **(H2) The intervals understate how much whole runs differ** (something that changes from run to run or hour to hour but not between the two copies inside one run).

## Runs

Eight runs on GitHub, at 10,000 positions per move, EvalBlend 75, the sprt runner and workflow, as before. Pushed in this order, so that the two setups play side by side in the first two waves.

| Run | What | Source, workflow and binaries | Book | Games |
|---|---|---|---|---|
| ZM1, ZM2, ZM3 | run M exactly again | engine source, `Cargo.*`, `build.rs`, network files and workflow of commit 3d65779 (run M) | `mid`, 50,803 lines, 40 shards (run M's `run.json`) | 101,606 each |
| ZW1, ZW2, ZW3 | run W exactly again | the same of commit a9990dd (run W) | `where`, 52,674 lines, 60 shards | 105,348 each |
| ZY1, ZY2 | Y1 exactly again | the same of commit 3251552 (Y1) | `why1`, 38,812 lines, 52 shards | 77,624 each |

Order of pushing: ZM1, ZW1, ZY1, ZM2, ZW2, ZY2, ZM3, ZW3. About 776,000 games. The binary hash of each run is read from its build log and reported.

## Analysis (`scripts/why_runs.py replay`)

Every quantity is computed on Y1's positions only, the same way as tests 1 and 2 of run Y (`data/why/PROTOCOL.md`): for each kind, the log-odds of the side to move's score with nothing taken minus that with the piece taken, the mean of the Rook, the Knight and the Bishop with equal weight, Elo, standard errors clustered by position (the same index for a position in every run). "Exact" pools ZM1 to ZM3 for M's positions and ZW1 to ZW3 for W's; "Y1 setup" pools ZY1 and ZY2. G is the mean cost on W's positions minus that on M's positions.

**Main test, two-sided at 5%:** G(exact) minus G(Y1 setup). Under H0 it is zero, under H1 it is near +24.5 (the move between the original runs and Y1).

**Secondary, Holm's correction over the three:**

1. W's positions, exact minus Y1 setup.
2. M's positions, exact minus Y1 setup.
3. Repeats of the same setup agree as their intervals say: the chi-squared of the estimates of each side around their own setup's mean, ZM1 to ZM3 (2 degrees of freedom), ZW1 to ZW3 (2), ZY1 and ZY2 for M's positions (1) and for W's (1), 6 degrees of freedom in all (H2).

**Reported without a test:** exact minus the original run for each side, Y1 setup minus Y1, the wave-matched version of the main test (waves 1 and 2 only), and the same costs on the other positions of the exact runs (one and three or more timelines) against the original runs.

## What I will conclude

- **Main test not significant and its estimate below 12 Elo, and test 3 not significant:** chance. Replayed exactly, the original setup no longer gives the original gap, and the paper says that the move was chance, now tested.
- **Main test significant and positive:** chance is ruled out. Something in the setup of the original runs moves the cost, and tests 1 and 2 say on which side (W's side has the same binary, so a W effect would point at the book or the shard layout, an M effect also at the older build).
- **Test 3 significant:** whole runs differ more than the intervals say. Then I recompute the 3.4 standard errors with the run-to-run spread that test 3 measures.
- **Anything else:** I report the numbers and how far they are from each explanation.

Protocol errors are left out and counted. If they are more than 1% of a run, I also count each as a loss for the side that caused it.

## Before this file

The checks of `data/why/nights/README.md`, on the games of runs M, W and Y. No game of Z has been played. The analysis script will be tested on the original runs standing in for the new ones (where the answer is known) before any game of Z is downloaded.
