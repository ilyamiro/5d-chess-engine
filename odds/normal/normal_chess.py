#!/usr/bin/env python3
"""The missing-piece experiments in normal chess with Stockfish (data/normal_chess/PROTOCOL.md).

  normal_chess.py book <stockfish> <out dir>                      start.g.gz, swap.g.gz and pool.g.gz
  normal_chess.py midbook <out dir> <pool games>                  mid.g.gz and mid_positions.jsonl.gz
  normal_chess.py play <stockfish> <book.g.gz> <nodes> <lines> <shard> <shards> <out.jsonl.gz>
  normal_chess.py report start|swap <game files ...>              the analysis of levels A to D, or of run S
  normal_chess.py report mid <data/normal_chess> <game files ...> the analysis of run M, one timeline
  normal_chess.py endings <game files ...>                        draws, length and search depth

A book line is "<position>|<opening moves>". The games are written in the format of the 5D Chess
games, so that odds_main.py, odds_swap.py and odds_more.py analyse both games with the same code.
"""
import collections
import gzip
import json
import os
import random
import sys
from multiprocessing import Pool
from pathlib import Path

import chess
import chess.engine

import odds_main
import odds_more
import odds_swap

OPENINGS, PER_CELL, EVEN = 6000, 1000, 50
PER_GROUP, MIN_PLY, MAX_PLIES = 2000, 8, 400
VALUES = {"R": chess.ROOK, "N": chess.KNIGHT, "B": chess.BISHOP, "Q": chess.QUEEN, "P": chess.PAWN}


def engine(path):
    e = chess.engine.SimpleEngine.popen_uci(path, timeout=60)
    e.configure({"Threads": 1, "Hash": 64})
    return e


def start(side="w", sq=None, piece=None):
    """The normal start, or with the piece on `sq` (named for White) removed or replaced for one side."""
    b = chess.Board()
    if sq:
        s, colour = chess.parse_square(sq), side == "w"
        s = s if colour else chess.square_mirror(s)
        b.remove_piece_at(s)
        if piece:
            b.set_piece_at(s, chess.Piece(VALUES[piece], colour))
        b.castling_rights = b.clean_castling_rights()
    return b.fen()


START = {start(): ("none", "-"), **{start(s, sq): (p, s) for p, sq in odds_main.PIECES.items() for s in "wb"}}
SWAP = {start(): ("none", "-"), **{start(s, sq, p): (c, s) for c, (sq, p) in odds_swap.SWAPS.items() for s in "wb"}}


def legal(fen, moves):
    b = chess.Board(fen)
    for m in moves:
        m = chess.Move.from_uci(m)
        if m not in b.legal_moves:
            return False
        b.push(m)
    return b.is_valid() and any(b.legal_moves)


def score(job):
    path, ops = job
    with engine(path) as e:
        out = []
        for o in ops:
            b = chess.Board()
            for m in o:
                b.push_uci(m)
            v = [e.analyse(b, chess.engine.Limit(nodes=n), game=object())["score"].white().score(mate_score=10000)
                 for n in (9000, 11000)]
            out.append(sum(v) / 2)
        return out


def openings(path):
    rng, ops = random.Random(20261224), {}
    while len(ops) < OPENINGS:
        b, o = chess.Board(), []
        for _ in range(4):
            m = rng.choice(list(b.legal_moves))
            o.append(m.uci())
            b.push(m)
        if any(b.legal_moves):
            ops[tuple(o)] = None
    ops = list(ops)
    with Pool(4) as p:
        ev = [v for part in p.map(score, [(path, ops[i:i + 250]) for i in range(0, len(ops), 250)], 1) for v in part]
    even = [o for o, v in zip(ops, ev) if abs(v) <= EVEN]
    print(len(ops), "openings,", len(even), "within", EVEN, "of even")
    return even


def book(path, out):
    even = openings(path)
    out.mkdir(parents=True, exist_ok=True)
    # Complete games from the other openings, only used to find positions for run M.
    odds_more.gz(out / "pool.g.gz", [f"{start()}|{' '.join(o)}" for o in even[PER_CELL:]])
    cases = {"start": {p: (sq, None) for p, sq in odds_main.PIECES.items()}, "swap": odds_swap.SWAPS}
    for name, cells in cases.items():
        rows = [(i, 0, start(), o) for i, o in enumerate(even[:PER_CELL])]
        for c, (label, (sq, p)) in enumerate(cells.items(), 1):
            taken = {sq, chess.square_name(chess.square_mirror(chess.parse_square(sq)))}
            fens = start("w", sq, p), start("b", sq, p)
            use = [o for o in even if not taken & {m[i:i + 2] for m in o for i in (0, 2)} and all(legal(f, o) for f in fens)]
            print(f"{name}, {label}: {len(use)} openings leave the square alone and are legal for both sides")
            assert len(use) >= PER_CELL
            rows += [(i, c, f, o) for i, o in enumerate(use[:PER_CELL]) for f in fens]
        rows.sort(key=lambda r: r[:2])
        odds_more.gz(out / f"{name}.g.gz", [f"{f}|{' '.join(o)}" for _, _, f, o in rows])
        print(name, len(rows), "lines")


def midbook(out, files):
    """One position per pool game, at random among those that fit run M's rules for one timeline."""
    rng, info, lines, seen = random.Random(20261225), [], [], set()
    for r in odds_more.load(files):
        if r["position"] != start() or len(info) == PER_GROUP:
            continue
        b, fit = chess.Board(), []
        moves = r["moves"].split(" submit ")
        for ply, m in enumerate(moves):
            ev = r["evals"][ply]
            mine = {k: list(b.pieces(t, b.turn)) for k, t in VALUES.items()}
            if ply >= MIN_PLY and ev is not None and abs(ev) <= EVEN and not b.is_check() and all(mine[k] for k in "RNB"):
                fit.append((ply, b.fen(), mine))
            b.push_uci(m)
        rng.shuffle(fit)
        for ply, fen, mine in fit:
            if fen in seen:
                continue
            cells, pieces = {"base": fen}, {}
            for k, sqs in mine.items():
                if not sqs:
                    continue
                s, c = rng.choice(sqs), chess.Board(fen)
                moves_here = len(c.attacks(s) & ~c.occupied_co[c.turn])
                c.remove_piece_at(s)
                c.castling_rights = c.clean_castling_rights()
                c.ep_square = None
                if c.is_valid() and any(c.legal_moves):
                    cells[k + " past"], pieces[k] = c.fen(), {"sq": chess.square_name(s), "here": moves_here}
            if all(k + " past" in cells for k in "RNB"):
                seen.add(fen)
                lines += [f"{f}|" for f in cells.values()]
                info.append({"group": 1, "cells": list(cells), "ply": ply, "left": len(moves) - ply, "pieces": pieces})
                break
    assert len(info) == PER_GROUP, len(info)
    odds_more.gz(out / "mid.g.gz", lines)
    odds_more.gz(out / "mid_positions.jsonl.gz", map(json.dumps, info))
    print(len(info), "positions,", len(lines), "lines")


def game(e, fen, opening, nodes, rng):
    b, moves, evals, depths, key = chess.Board(fen), opening.split(), [], [], object()
    for m in moves:
        b.push_uci(m)
        evals.append(None)
    while not (end := b.outcome(claim_draw=False)) and not b.is_repetition(3) and b.halfmove_clock < 100 and len(moves) < MAX_PLIES:
        r = e.play(b, chess.engine.Limit(nodes=round(nodes * rng.uniform(.85, 1.15))), game=key,
                   info=chess.engine.INFO_SCORE | chess.engine.INFO_BASIC)
        evals.append(r.info["score"].relative.score(mate_score=10000) if "score" in r.info else None)
        depths.append(r.info.get("depth"))
        moves.append(r.move.uci())
        b.push(r.move)
    reason = end.termination.name.lower() if end else "repetition" if b.is_repetition(3) else "fifty moves" if b.halfmove_clock >= 100 else "length"
    return (.5 if not end or end.winner is None else float(end.winner)), reason, moves, evals, depths


def shard(job):
    path, part, nodes, seed = job
    rng, out, e = random.Random(seed), [], engine(path)
    for n, line in part:
        fen, opening = line.split("|")
        for _ in range(2):
            try:
                s, reason, moves, evals, depths = game(e, fen, opening, nodes, rng)
            except chess.engine.EngineError as x:
                s, reason, moves, evals, depths = .5, f"protocol: {x}", [], [], []
                e.close()
                e = engine(path)
            # `new_first` true and `score` for the side to move at the end of the opening, as in the 5D Chess games.
            if fen.split()[1] == "b":
                s = 1 - s
            out.append(json.dumps({"book": n, "new_first": True, "score": s, "reason": reason, "actions": len(moves),
                                   "position": fen, "moves": " submit ".join(moves), "evals": evals, "depths": depths}))
    e.quit()
    return out


def play(path, src, nodes, lines, i, n, out):
    part = [(k, x.rstrip("\n")) for k, x in enumerate(gzip.open(src, "rt")) if k < lines and k % n == i]
    cpus = os.cpu_count()
    jobs = [(path, part[k::cpus * 4], nodes, f"{i}/{n}/{k}") for k in range(cpus * 4)]
    with Pool(cpus) as p, gzip.open(out, "wt") as f:
        done = bad = 0
        for rows in p.imap_unordered(shard, [j for j in jobs if j[1]]):
            f.writelines(r + "\n" for r in rows)
            done += len(rows)
            bad += sum('"reason": "protocol' in r for r in rows)
    print(f"asked for {2 * len(part)} games, played {done}, {bad} engine errors")
    if bad > done / 100:
        sys.exit("more than 1% engine errors")


def mid(d, files):
    """Run M's costs for one timeline: what every piece costs, in Elo and in Bishops, and the two tests."""
    info = [json.loads(x) for x in gzip.open(d / "mid_positions.jsonl.gz", "rt")]
    text = (x.rstrip("|\n") for x in gzip.open(d / "mid.g.gz", "rt"))
    keys = {next(text): (i, c) for i, r in enumerate(info) for c in r["cells"]}
    cells, why = collections.defaultdict(list), collections.Counter()
    for r in odds_more.load(files):
        e = r["reason"].split(":")[0]
        why[e] += 1
        if e == "protocol":
            continue
        i, c = keys[r["position"]]
        cells[c].append((i, r["score"]))
        if c == "base":
            for k in "QP":
                if k + " past" in info[i]["cells"]:
                    cells["base" + k].append((i, r["score"]))
    print(sum(why.values()), "games, endings", dict(why))
    L, I, S = odds_more.logit(cells)
    cost = lambda k: {"base" + (k if k in "QP" else ""): 1.0, k + " past": -1.0}
    print(f"nothing missing: side to move scores {S['base'][0]:.3f} in {S['base'][1]}")
    for k in "RNBQP":
        line = f"{k} cost {odds_more.show(*odds_more.combo(L, I, cost(k)))}   without it {S[k + ' past'][0]:.3f} in {S[k + ' past'][1]}"
        print(line + ("" if k == "B" else "  in Bishops " + odds_more.fieller(L, I, cost(k), cost("B"))))
    tests = {f"R - {k}": odds_more.combo(L, I, {k + " past": 1.0, "R past": -1.0}) for k in "BN"}
    h = odds_more.holm({k: odds_more.pval(*v) for k, v in tests.items()})
    print("Main tests (Holm over the two)")
    for k, v in tests.items():
        print(f"  {k}: {odds_more.show(*v)}, p {odds_more.pval(*v):.2g}, Holm {h[k]:.2g}")
    print("Moves on the board before it was taken:", ", ".join(
        f"{k} {sum(r['pieces'][k]['here'] for r in info) / len(info):.2f}" for k in "RNB"))


def endings(files):
    n, draws, length, depth = collections.Counter(), collections.Counter(), collections.Counter(), collections.defaultdict(list)
    for r in odds_more.load(files):
        c = {**START, **SWAP}.get(r["position"], ("middle",))[0]
        n[c] += 1
        draws[c] += r["score"] == .5
        length[c] += r["actions"]
        depth[c] += [x for x in r["depths"] if x]
    for c in n:
        print(f"{c:8} {n[c]:6} games, {draws[c] / n[c]:.1%} drawn, {length[c] / n[c]:.0f} plies, depth {sum(depth[c]) / max(1, len(depth[c])):.1f}")


if __name__ == "__main__":
    cmd, a = sys.argv[1], sys.argv[2:]
    if cmd == "book":
        book(a[0], Path(a[1]))
    elif cmd == "midbook":
        midbook(Path(a[0]), a[1:])
    elif cmd == "play":
        play(a[0], a[1], *map(int, a[2:6]), a[6])
    elif cmd == "endings":
        endings(a)
    elif a[0] == "mid":
        mid(Path(a[1]), a[2:])
    else:
        # The 5D Chess analysis, with the cells of normal chess.
        module = {"start": odds_main, "swap": odds_swap}[a[0]]
        module.CELLS = {"start": START, "swap": SWAP}[a[0]]
        module.report(a[1:])
