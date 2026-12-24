# The same experiments in normal chess: protocol

Written 24 December 2026, before any game that counts was played. A pilot of 2,164 games (`start.g.gz`, 1 to 10,000 positions per move) was played on my computer and looked at. It is used only to choose the levels below, and its games aren't used again. The SHA-256 of this file is in the commit message of the runs on the `odds` branch, so a later change would show.

## Why

In 5D Chess a missing Rook costs Kairos 0.56 of a missing Bishop, and in a balanced game a Rook is worth 60 Elo less than a Bishop. No game of normal chess was played the same way, so part of the cheap Rook could come from the method: random openings, engines playing themselves, and Rooks that develop late. These runs repeat the method in normal chess.

## Engine and games

- Stockfish 19, official release, against itself, one thread, 64 MB hash. Every search gets the stated number of positions, 15% more or less at random. The hash is emptied before each game.
- A game ends by checkmate, stalemate, threefold repetition, the 50-move rule, dead material, or as a draw after 400 half-moves. Draws count half. No game is stopped early because of a score.
- Openings: 4 random legal moves, 2 per side, kept if Stockfish scores the normal position within ±50 centipawns of even (mean of two searches of about 10,000 positions). For each case the first 1,000 that move no piece from or to its square, for either side, and that are legal with the change. White and Black use the same 1,000. 3,126 of 6,000 were even.
- Each line is played twice.

**Runs.**

- **N, a piece missing from the start:** the 22 cases and the control of the first experiment, 46,000 games per level.
- **NS, a Rook against a Bishop or a Knight in one game:** the 16 cases and the control of run S, 34,000 games per level.
- **NM, a piece taken in the middle of the game:** run M's rules for one timeline. The positions come from complete games at 10,000 positions per move that start from the even openings that N and NS don't use for their control (`pool.g.gz`). One position per game, at random among those after half-move 8 where the side to move isn't in check, the engine's score is within ±50 of even and the side has a Rook, a Knight and a Bishop. 2,000 positions. One Rook, Knight and Bishop of the side to move are taken away, one at a time, and the Queen and a Pawn if there is one. The piece is drawn at random.

**Levels:** 100, 1,000 and 10,000 positions per move for all three.

The pilot showed that at 1,000 positions and more a side without any piece scores 2 to 5%, where the log-odds are set by a few games and pieces can hardly be told apart. At 100 positions the scores were between 1% and 14%. So:

- the main level of N and NM is 100 positions, and 1,000 and 10,000 are secondary;
- the main level of NS is 10,000 positions, the same as run S, because both sides have the same number of pieces there.

## Analysis (`scripts/normal_chess.py report`)

The code of the 5D Chess runs, with the cells of normal chess: costs and gains in Elo from the log-odds of the mean score, averaged over White and Black, with standard errors clustered by opening (N, NS) or position (NM).

- **Main tests, in each run at its main level:** (1) Rook minus Bishop, (2) Rook minus Knight. Two-sided, 5%, Holm's correction over the two.
- **The comparison with 5D Chess:** the Rook in Bishops with its 95% interval, at N against level B (0.56, 0.51 to 0.62) and at NM against run M with one timeline (0.62, 0.55 to 0.68), and the sign and size of NS against run S (−60 and −49 Elo).
- Everything else is exploratory. That includes single squares, Pawns, the change with the level, draws and depth.
- Games that end in an engine error are left out and counted. Nothing else is left out.
- A kind of piece whose sides score below 1% or above 99% on average at some level will be called too close to the limit to compare there, whatever the interval says.

## What I will conclude

- The Rook costs clearly more than the Bishop and the Knight in N, NS and NM: the method finds the usual order in normal chess, so the cheap Rook belongs to 5D Chess and not to the method.
- The Rook costs less than the Bishop in normal chess too: the method makes Rooks cheap, and the paper has to say so in the abstract.
- In between, or the runs disagree: part of the result comes from the method, and I report how much, for example if the Rook is above a Bishop but well below 5/3 of one.
- In every case the engines differ. Stockfish isn't Kairos, so a difference between the games is also a difference between two engines, and the paper has to say this.
