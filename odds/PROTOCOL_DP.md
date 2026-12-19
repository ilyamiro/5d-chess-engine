# Runs DC, DN, DNX, DK, DX, DC100, DN100 and DD, why a side without its d-Pawn plays better: protocol

Written 19 December 2026, before any game of these runs was played on GitHub. The SHA-256 of this file is in the commit message of each run on the `odds` branch, so a later change would show.

## What I knew before

- Kairos's side without the d-Pawn scores better than with it at every level (−54 Elo at A, −120 at B, −191 at D, −92 with the hand-written evaluation only at C, −55 with other piece values at E and X), and ftxi's scores worse (+77 at F2, +66 at F3). Run P showed that ten times more search on the side with all its Pawns doesn't punish it.
- Kairos already believes it at the start. In level B's games the side without the d-Pawn evaluates its first position at a median of +35 (White) and +2 (Black) in Kairos's units, against +10 and −5 with nothing missing, and its opponent agrees. For the a-Pawn it is +32 and +14, for the f-Pawn −29 and −44 (`scripts/odds_dpawn_belief.py`, exploratory).
- The static evaluation of the start without White's d-Pawn (`ktools evalpos`) is 1,881 units for White against 425 with nothing missing, so Kairos counts the missing Pawn as a gain of about three Pawns (a Pawn is 484). The largest terms are the mobility of the Bishop (+648) and the Queen (+548) and the chess-model mobility (+699). With the mobility terms set to zero (`KAIROS_EVAL=nomob`), the same start scores −183, so the missing Pawn costs 608 units, about one and a quarter Pawns, as a normal Pawn would.
- Local tests before this protocol: 48 games of Kairos against ftxi at 1 s on control lines at 30, 100, 300, 1,000 and 10,000 positions per move (Kairos scored 0.67, 0.83, 0.94, 1.00 and 1.00), and 20 games each with only material (`KAIROS_EVAL=material`), without mobility terms, and without them against with them. Material only searches to depth 3.6, spreads into many timelines and mates or is mated in 8 to 16 actions, so it says little about normal play and isn't used. I saw the scores of these test games.

## Questions

1. Does the effect need Kairos's mobility terms? If both sides play without them, does the d-Pawn cost like a normal Pawn?
2. Does it come through the side without the Pawn (it uses the open lines it believes in) or through the side with it (it misjudges the other side's open lines)?
3. Does it survive an opponent that doesn't share Kairos's beliefs, in both directions?
4. Does it keep growing with search, as A, B and D suggest?

## Games

All runs use the engine on the `odds` branch, one thread, 64 MB hash, positions per move ±15% at random, and run P's book (`odds/dpawn.g.gz`, level B's openings: control, no d-Pawn and no f-Pawn for White and for Black, interleaved, so the first lines of any length hold the five cells equally). Every line is played twice, NEW as White and NEW as Black. A game without a result after 160 actions is a draw.

| Run | NEW | BASE | Positions per move | Evaluation | Lines | Games |
|:--|:--|:--|:--:|:--|:--:|:--:|
| DC | Kairos | Kairos | 10,000 | hand-written only (EvalBlend 0) | 5,000 | 10,000 |
| DN | Kairos, no mobility terms | the same | 10,000 | EvalBlend 0, `KAIROS_EVAL=nomob` | 5,000 | 10,000 |
| DNX | Kairos, no mobility terms | Kairos | 10,000 | EvalBlend 0, NEW only `KAIROS_EVAL=nomob` | 5,000 | 10,000 |
| DK | Kairos | Kairos | 50 | default (75% network) | 5,000 | 10,000 |
| DX | Kairos | ftxi, the faster copy, MCTS | Kairos 50, ftxi 1 s | Kairos default | 5,000 | 10,000 |
| DC100 | Kairos | Kairos | 100,000 | EvalBlend 0 | 1,250 | 2,500 |
| DN100 | Kairos, no mobility terms | the same | 100,000 | EvalBlend 0, `KAIROS_EVAL=nomob` | 1,250 | 2,500 |
| DD | Kairos | Kairos | 1,000,000 | default | 1,250 | 2,500 |

"No mobility terms" sets the weights of `mob_knight`, `mob_bishop`, `mob_rook`, `mob_queen`, `mob_king` and `ch_mob` to zero (`hce::eval_switch`); nothing else changes. DX needs `sprt --base-go`, which gives BASE its own `go` line; nothing else in the runner changed. 50 positions were chosen so that Kairos scores about three quarters against ftxi; ftxi at 1 s is the level of F3, whose d-Pawn result is known. DC repeats level C's conditions on the same engine as the other runs.

## Analysis (`scripts/odds_dpawn2.py report data/odds_dpawn`)

- Cost of a Pawn: minus the mean over both colours of the change in log-odds of the side without it, against the side of the same colour played by the same engine in the control games, in Elo. In DNX and DX it is computed separately for NEW and BASE lacking the Pawn. Standard errors are clustered by opening, also between cells and runs, since all runs use the same openings.
- Run P showed that a gap in strength moves the cost of every Pawn (the f-Pawn's by −262 Elo). So in the mixed runs the main tests use the d-Pawn's cost minus the f-Pawn's cost in the same role, where that part cancels.
- **Main tests**, two-sided, 5%, Holm's correction over the five:
  1a. the d-Pawn's cost in DN;
  1b. the d-Pawn's cost in DN minus in DC;
  2. in DNX, (d minus f) when the side without the Pawn has the mobility terms, minus (d minus f) when it hasn't;
  3a. in DX, d minus f when ftxi lacks the Pawn against Kairos;
  3b. in DX, d minus f when Kairos lacks the Pawn against ftxi.
- Exploratory, and called that: the f-Pawn in every run, DK, DC100, DN100, DD, the depth trends (DN100 minus DN, DC100 minus DC, and DD against A, B and D), DX against DK, and the raw costs in the mixed runs.
- Games that end in a protocol error, an illegal action or a missing move are left out and counted. Nothing else is left out. A run that doesn't finish is reported with the games it has.

## What I will conclude

- 1a positive or not different from zero, and 1b positive: Kairos's mobility terms are what make a missing d-Pawn good for it. Then the paper's explanation becomes "Kairos values the open lines so much that it plays as if the missing Pawn were worth three Pawns", and test 2 says on which side this works.
- 1a clearly negative: the mobility terms aren't needed, and the reason is elsewhere in the evaluation or in the search.
- 2 negative: it works mostly through the side without the Pawn, which uses lines it values; positive: mostly through the side with the Pawn, which misjudges them.
- 3a negative: ftxi gains from the open d-file against Kairos although it loses with it against itself (F3, d minus f +36), so Kairos's defence is part of the reason. 3b negative: Kairos's way of using the d-file also works against a defender that doesn't share its beliefs.
- If the cost keeps falling from D to DD, Kairos's own play moves further from the normal sign as it gets stronger. That still says nothing about the game itself, since no engine stronger than Kairos exists to check it, and I will say so.
