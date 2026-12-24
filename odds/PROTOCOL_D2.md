# Run D2, the rest of level D: protocol

Written 24 December 2026, before any game of this run. The results of level D (11,500 games) and of all other runs are known. The SHA-256 of this file is in the commit message of the run on the `odds` branch.

- **Why.** With 100,000 positions per move the Rook costs 0.63 of a Bishop (0.54 to 0.73) and at level B 0.56 (0.51 to 0.62), while in balanced games its gap to the Bishop grows with the search (runs S and S2). Level D rests on a quarter of the planned games, so I can't tell whether the ratio really rises.
- **Games.** Lines 5,751 to 23,000 of the same book, which level D didn't play, 34,500 games. The engine source, network and settings are those of level D (commit e79f6f3), 100,000 positions per move. A shard starts no new pair after 5 h 20 min.
- **Main test.** The Rook in Bishops at level D (D and D2 together) minus the same at level B, two-sided at 5%, with the standard error from the influence of every opening on both ratios (the levels share their openings).
- **Secondary.** The two tests of the first protocol (Rooks minus Bishops, Rooks minus Knights) in D2 alone, as a repeat of level D on new openings, with Holm's correction, and in D and D2 together.
- Games that end in a protocol error, an illegal action or a missing move are left out and counted. As for level D, I also count all of them against the result, as losses without a Rook and wins without a Bishop or a Knight, and say whether a conclusion changes.
- **What I will conclude.** Ratio higher at D: the missing-piece ratio does rise with strength, against the balanced games, and the two measure different things. No difference: the rise from 0.56 to 0.63 was within chance, and I give the interval. Lower: the ratio falls, as in the balanced games.
