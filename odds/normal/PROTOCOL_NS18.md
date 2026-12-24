# Run NS, played with Stockfish 18: change to the protocol

Written 24 December 2026, after runs N and NM and before any game with a swapped piece was counted.

- **What happened.** Stockfish 19 refuses positions with more pieces than promotions allow, such as three Bishops next to eight Pawns, so it stopped in all 32,000 games of NS with a swapped piece at every level. No such game was played. Only the control games were.
- **The change.** NS is played again with Stockfish 18 (official release, January 2026), the last version without this check. The book, the levels (100, 1,000 and 10,000 positions per move), the games, the analysis, the main level (10,000) and the two main tests stay as in `PROTOCOL.md`. The openings were chosen with Stockfish 19, and the control games show whether they are close to even for Stockfish 18 too.
- **What I knew.** The results of N and NM: with a piece missing, the Rook costs more than the Bishop at the main level. About 440 test games with Stockfish 18 were played on my computer, and I looked only at how they ended, not at who won.
- **Limit.** N and NM use Stockfish 19 and NS uses Stockfish 18, so their sizes come from two versions of one engine.
