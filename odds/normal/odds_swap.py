#!/usr/bin/env python3
"""Run S: a Rook against a Bishop or a Knight in one game (data/odds_swap/PROTOCOL.md).

  odds_swap.py book <pool.g> <evals.jsonl> <odds_check> <out dir>   choose the openings, write swap.g.gz
  odds_swap.py report <dir or files ...>                            effects and tests from the game files
  odds_swap.py compare <files of run A> -- <files of run B>         the two main tests in B minus A

One side starts with one piece replaced by another on the same square: a Bishop or a Knight where a
Rook stands, or a Rook where a Bishop or a Knight stands. The other side is normal, so material is
even in number of pieces. Openings: the pool, evaluations and rules of the first experiment
(odds_main.py book).
"""
import collections
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from odds_main import BACK, BOARD, EVEN, PER_CELL, position
from odds_more import combo, gz, holm, load, logit, pval, show

# cell: (square, piece put there). The new piece gets no castling right.
SWAPS = {"B on a1": ("a1", "B"), "B on h1": ("h1", "B"), "R on c1": ("c1", "R"), "R on f1": ("f1", "R"),
         "N on a1": ("a1", "N"), "N on h1": ("h1", "N"), "R on b1": ("b1", "R"), "R on g1": ("g1", "R")}
# Rook minus Bishop and Rook minus Knight: the gain of the side with the swap, signed so that both
# directions measure the same difference (negative = the Rook is worth less).
TESTS = {"Rook minus Bishop": {"B on a1": -1, "B on h1": -1, "R on c1": 1, "R on f1": 1},
         "Rook minus Knight": {"N on a1": -1, "N on h1": -1, "R on b1": 1, "R on g1": 1}}


def swapped(side, sq, piece):
    row = re.findall(r"[A-Z]\*?", BACK)
    row["abcdefgh".index(sq[0])] = piece
    new = "".join(row)
    return BOARD.replace(BACK, new) if side == "w" else BOARD.replace(BACK.lower(), new.lower())


CELLS = {position(BOARD): ("none", "-")}
CELLS.update({position(swapped(s, sq, p)): (c, s) for c, (sq, p) in SWAPS.items() for s in "wb"})


def book(pool, evals, check, out):
    ev = collections.defaultdict(list)
    for line in open(evals):
        r = json.loads(line)
        ev[" ".join(r["moves"].split(" submit")[:4])].append(r["evals"][0])
    ops = [line.split(" moves ")[1].strip() for line in open(pool)]
    key = lambda o: " ".join(o.split(" submit")[:4])
    even = [o for o in ops if len(ev[key(o)]) == 2 and abs(sum(ev[key(o)]) / 2) <= EVEN]
    print(len(ops), "openings,", len(even), "within", EVEN, "of even")

    def legal(pos, use):
        with tempfile.NamedTemporaryFile("w", suffix=".g") as f:
            f.writelines(f"G 1 {pos} moves {o}\n" for o in use)
            f.flush()
            text = subprocess.run([check, f.name], capture_output=True, text=True, check=True).stdout
        return {line.split(" moves ")[1] for line in text.splitlines()}

    rows = [(i, 0, position(BOARD), o) for i, o in enumerate(even[:PER_CELL])]
    for c, (name, (sq, p)) in enumerate(SWAPS.items(), 1):
        other = sq[0] + "8"
        free = [o for o in even if not re.search(f"{sq}|{other}", o)]
        pw, pb = position(swapped("w", sq, p)), position(swapped("b", sq, p))
        ok = legal(pw, free) & legal(pb, free)
        use = [o for o in free if o in ok]
        print(f"{name}: {len(free)} leave the square alone, {len(use)} of them legal for both sides")
        assert len(use) >= PER_CELL
        rows += [(i, c, q, o) for i, o in enumerate(use[:PER_CELL]) for q in (pw, pb)]
    rows.sort(key=lambda r: r[:2])
    out.mkdir(parents=True, exist_ok=True)
    gz(out / "swap.g.gz", [f"G 1 {q} moves {o}" for _, _, q, o in rows])
    print(len(rows), "lines")


def collect(files, cells, why, tag=()):
    for r in load(files):
        e = r["reason"].split(":")[0].split(" (")[0]
        why[e] += 1
        if e in ("protocol", "illegal action", "nobestmove with legal actions"):
            continue
        c, side = CELLS[r["position"]]
        white = r["score"] if r["new_first"] else 1 - r["score"]
        # clusters: the opening (its first four actions), shared by all cells that use it
        cells[tag + (c, side)].append((" ".join(r["moves"].split(" submit")[:4]), 1 - white if side == "b" else white))


def weights(t, sides="wb", only=None, tag=()):
    cs = {c: f for c, f in TESTS[t].items() if only is None or SWAPS[c][1] == only}
    return {tag + (c, s): f / (len(cs) * len(sides)) for c, f in cs.items() for s in sides}


def report(files):
    cells, why = collections.defaultdict(list), collections.Counter()
    collect(files, cells, why)
    print(sum(why.values()), "games, endings", dict(why))
    L, I, S = logit(cells)
    n = S["none", "-"]
    print(f"\nnothing swapped: White scores {n[0]:.3f} in {n[1]}")
    print("\nGain of the side with the swapped piece (positive = the new piece is worth more there)")
    for c in SWAPS:
        e, se = combo(L, I, {(c, "w"): .5, (c, "b"): .5})
        line = f"  {c}: {show(e, se)}"
        for s, t in (("w", "White"), ("b", "Black")):
            line += f"   as {t} {S[c, s][0]:.3f} in {S[c, s][1]}"
        print(line)

    res = {t: combo(L, I, weights(t)) for t in TESTS}
    h = holm({t: pval(*v) for t, v in res.items()})
    print("\nMain tests (Holm over the two)")
    for t, (e, se) in res.items():
        print(f"  {t}: {show(e, se)}, p {pval(e, se):.2g}, Holm {h[t]:.2g}")
    print("\nExploratory: each direction and each colour on its own")
    for t in TESTS:
        for lab, only in (("the minor piece on the Rook's square", "B" if "Bishop" in t else "N"),
                          ("the Rook on the minor piece's square (castling as normal)", "R")):
            print(f"  {t}, {lab}: {show(*combo(L, I, weights(t, only=only)))}")
        for s, lab in (("w", "White"), ("b", "Black")):
            print(f"  {t}, as {lab}: {show(*combo(L, I, weights(t, sides=s)))}")


def compare(a, b):
    """Both runs in one fit, so games from the same opening stay one cluster across the runs."""
    cells, why = collections.defaultdict(list), collections.Counter()
    collect(a, cells, why, ("A",))
    collect(b, cells, why, ("B",))
    L, I, _ = logit(cells)
    print("Run B minus run A (negative = the Rook's gap is larger in B)")
    for t in TESTS:
        wa, wb = weights(t, tag=("A",)), weights(t, tag=("B",))
        d = {**{k: -v for k, v in wa.items()}, **wb}
        e, se = combo(L, I, d)
        print(f"  {t}: A {show(*combo(L, I, wa))}, B {show(*combo(L, I, wb))}, "
              f"B - A {show(e, se)}, p {pval(e, se):.2g}")


if __name__ == "__main__":
    cmd, a = sys.argv[1], sys.argv[2:]
    if cmd == "book":
        book(a[0], a[1], a[2], Path(a[3]))
    elif cmd == "compare":
        i = a.index("--")
        compare(a[:i], a[i + 1:])
    else:
        report(a)
