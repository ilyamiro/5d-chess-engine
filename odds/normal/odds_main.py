#!/usr/bin/env python3
"""Main missing-piece experiment (data/odds_main/PROTOCOL.md). The games run on GitHub Actions.

  odds_main.py book <pool.g> <evals.jsonl> <odds_check> <out dir>   choose the openings, write book.g.gz
  odds_main.py report <dir or files ...>                            effects and tests from the game files
  odds_main.py table <data/odds_main>                               results_by_case.csv from its <level>.jsonl.gz

The book holds one line per opening and cell (a missing piece and the side without it, or no piece
missing), sorted by the opening's rank within its cell, so the first lines are a balanced subset.
"""
import collections
import gzip
import json
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path

BACK, PAWNS = "R*NBQK*BNR*", "P*P*P*P*P*P*P*P*"
BOARD = f"{BACK.lower()}/{PAWNS.lower()}/8/8/8/8/{PAWNS}/{BACK}"
PIECES = {"Ra": "a1", "Rh": "h1", "Nb": "b1", "Ng": "g1", "Bc": "c1", "Bf": "f1", "Q": "d1",
          "Pa": "a2", "Pd": "d2", "Pf": "f2", "Ph": "h2"}
PER_CELL, EVEN = 1000, 50
ELO = 400 / math.log(10)


def without(side, sq):
    row = re.findall(r"[A-Z]\*?", PAWNS if sq[1] == "2" else BACK)
    row["abcdefgh".index(sq[0])] = "1"
    old, new = (PAWNS if sq[1] == "2" else BACK), "".join(row)
    return BOARD.replace(old, new) if side == "w" else BOARD.replace(old.lower(), new.lower())


def position(board):
    return f"size 8x8 odd fen [{board}:0:0:b][{board}:0:1:w]"


CELLS = {position(BOARD): ("none", "-")}
CELLS.update({position(without(s, sq)): (p, s) for p, sq in PIECES.items() for s in "wb"})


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
    for c, (p, sq) in enumerate(PIECES.items(), 1):
        # The same openings for both sides: none touches the piece's square of either.
        other = sq[0] + {"1": "8", "2": "7"}[sq[1]]
        free = [o for o in even if not re.search(f"{sq}|{other}", o)]
        pw, pb = position(without("w", sq)), position(without("b", sq))
        ok = legal(pw, free) & legal(pb, free)
        use = [o for o in free if o in ok]
        print(f"{p}: {len(free)} leave the piece alone, {len(use)} of them legal for both sides")
        assert len(use) >= PER_CELL
        rows += [(i, c, q, o) for i, o in enumerate(use[:PER_CELL]) for q in (pw, pb)]
    rows.sort(key=lambda r: r[:2])
    out.mkdir(parents=True, exist_ok=True)
    with gzip.GzipFile(out / "book.g.gz", "wb", mtime=0) as f:
        f.write("".join(f"G 1 {q} moves {o}\n" for _, _, q, o in rows).encode())
    print(len(rows), "lines")


def load(paths):
    files = [f for p in map(Path, paths) for f in (sorted(p.rglob("*.jsonl*")) if p.is_dir() else [p])]
    for f in files:
        with (gzip.open if f.suffix == ".gz" else open)(f, "rt") as h:
            yield from (json.loads(line) for line in h)


def table(d):
    """Wins, draws and losses of the side without the piece, per level and case."""
    rows = []
    for f in sorted(d.glob("*.jsonl.gz")):
        cells = collections.defaultdict(lambda: [0, 0, 0, 0, 0])  # wins, draws, losses, left out, actions
        for r in load([f]):
            p, side = CELLS[r["position"]]
            x = cells[p, side]
            if r["reason"].startswith(("protocol", "illegal action", "nobestmove")):
                x[3] += 1
                continue
            y = r["score"] if r["new_first"] == (side != "b") else 1 - r["score"]
            x[{1: 0, .5: 1, 0: 2}[y]] += 1
            x[4] += r["actions"]
        for (p, side), (w, dr, lo, out, act) in sorted(cells.items()):
            n = w + dr + lo
            rows.append([f.name.split(".")[0], p, PIECES.get(p, ""), {"w": "White", "b": "Black", "-": "none"}[side],
                         n, w, dr, lo, round((w + dr / 2) / n, 4), out, round(act / n, 1)])
    with open(d / "results_by_case.csv", "w") as h:
        h.write("level,missing_piece,square_for_white,side_without_it,games,wins,draws,losses,score,games_left_out,mean_actions\n")
        h.writelines(",".join(map(str, r)) + "\n" for r in rows)
    print(len(rows), "rows")


def report(paths):
    cells, reasons, seen = collections.defaultdict(lambda: collections.defaultdict(list)), collections.Counter(), set()
    n = dup = 0
    for r in load(paths):
        n += 1
        why = r["reason"].split(":")[0].split(" (")[0]
        reasons[why] += 1
        if why in ("protocol", "illegal action", "nobestmove with legal actions"):
            continue
        dup += (r["position"], r["moves"]) in seen
        seen.add((r["position"], r["moves"]))
        # Every opening has 4 actions, so White is to move and `new_first` means NEW is White.
        white = r["score"] if r["new_first"] else 1 - r["score"]
        p, side = CELLS[r["position"]]
        cells[p, side][" ".join(r["moves"].split(" submit")[:4])].append(1 - white if side == "b" else white)
    print(f"{n} games, {dup} repeated, endings {dict(reasons)}")

    # Log-odds of each cell's score and, per opening, its influence on them.
    L, I, S = {}, {}, {}
    for c, by in cells.items():
        y = [v for g in by.values() for v in g]
        s = (sum(y) + .5) / (len(y) + 1)
        L[c], S[c] = math.log(s / (1 - s)), (s, len(y), len(by))
        adj = (len(by) / max(1, len(by) - 1)) ** .5
        I[c] = {o: adj * sum(v - s for v in g) / (len(y) * s * (1 - s)) for o, g in by.items()}

    def combo(w):
        """Estimate and standard error of a weighted sum of cells, clustered by opening."""
        t = collections.defaultdict(float)
        for c, k in w.items():
            for o, v in I[c].items():
                t[o] += k * v
        return sum(k * L[c] for c, k in w.items()), sum(v * v for v in t.values()) ** .5

    def cost(*ps, k=1.0):
        return {(p, s): -k / 2 / len(ps) for p in ps for s in "wb"}

    s, m, k = S["none", "-"]
    print(f"nothing missing: White scores {s:.3f} in {m} games")
    for p in PIECES:
        e, se = combo(cost(p))
        (sw, nw, kw), (sb, nb, kb) = S[p, "w"], S[p, "b"]
        print(f"{p:3s} games {nw + nb:5d} openings {kw}+{kb}  without it: White {sw:.3f} Black {sb:.3f}"
              f"  cost {e * ELO:6.1f} Elo [{(e - 1.96 * se) * ELO:.0f}, {(e + 1.96 * se) * ELO:.0f}]")
    b, vb = combo(cost("Bc", "Bf"))
    for name, ps in (("Rook", ("Ra", "Rh")), ("Bishop", ("Bc", "Bf")), ("Knight", ("Nb", "Ng")), ("Queen", ("Q",))):
        e, se = combo(cost(*ps))
        line = f"{name:6s} average {e * ELO:6.1f} Elo [{(e - 1.96 * se) * ELO:.0f}, {(e + 1.96 * se) * ELO:.0f}]"
        if name != "Bishop":
            print(line, f"= {e / b:.2f} Bishops {fieller(e, b, se, vb, combo({**cost(*ps), **cost('Bc', 'Bf')})[1])}")
        else:
            print(line)

    def test(x, y):
        d, se = combo({**cost(*x), **cost(*y, k=-1.0)})
        return d, se, math.erfc(abs(d / se) / 2 ** .5)

    print("Main tests (Holm over the two)")
    main = [("Rooks - Bishops", *test(("Ra", "Rh"), ("Bc", "Bf"))), ("Rooks - Knights", *test(("Ra", "Rh"), ("Nb", "Ng")))]
    lo, hi = sorted(t[3] for t in main)
    for name, d, se, p in main:
        holm = min(1, 2 * lo) if p == lo else max(min(1, 2 * lo), hi)
        print(f"  {name}: {d * ELO:+.1f} Elo [{(d - 1.96 * se) * ELO:.0f}, {(d + 1.96 * se) * ELO:.0f}], p {p:.2g}, Holm {holm:.2g}")
    print("Exploratory")
    for x, y in (("Ra", "Rh"), ("Nb", "Ng"), ("Bc", "Bf"), ("Ra", "Bc"), ("Ra", "Bf"), ("Rh", "Bc"), ("Rh", "Bf"),
                 ("Ra", "Nb"), ("Ra", "Ng"), ("Rh", "Nb"), ("Rh", "Ng"), ("Pf", "Pa"), ("Pf", "Pd"), ("Pf", "Ph")):
        d, se, p = test((x,), (y,))
        print(f"  {x} - {y}: {d * ELO:+.1f} Elo [{(d - 1.96 * se) * ELO:.0f}, {(d + 1.96 * se) * ELO:.0f}], p {p:.2g}")


def fieller(a, b, sa, sb, ssum):
    """95% Fieller interval of a/b; the covariance comes from the standard error of a + b."""
    z2, cov = 1.96 ** 2, (ssum ** 2 - sa ** 2 - sb ** 2) / 2
    A, B, C = b * b - z2 * sb ** 2, a * b - z2 * cov, a * a - z2 * sa ** 2
    if A <= 0 or B * B < A * C:
        return "(no finite interval)"
    r = (B * B - A * C) ** .5
    return f"[{(B - r) / A:.2f}, {(B + r) / A:.2f}]"


def depths(paths):
    """Mean search depth difference (side without piece minus full side) for moves 1-10 and all moves."""
    groups = (("R", ("Ra", "Rh")), ("N", ("Nb", "Ng")), ("B", ("Bc", "Bf")), ("Q", ("Q",)), ("Pd", ("Pd",)), ("Pf", ("Pf",)))
    stats = {k: [[], [], [], [], [], []] for k, _ in groups}
    for r in load(paths):
        why = r["reason"].split(":")[0].split(" (")[0]
        if why in ("protocol", "illegal action", "nobestmove with legal actions") or not r.get("depths"):
            continue
        p, side = CELLS[r["position"]]
        if p == "none":
            continue
        wd = [x for x in r["depths"][0::2] if x is not None]
        bd = [x for x in r["depths"][1::2] if x is not None]
        md, fd = (wd, bd) if side == "w" else (bd, wd)
        if not md or not fd:
            continue
        m10, f10 = md[:10], fd[:10]
        for gname, pcs in groups:
            if p in pcs:
                s = stats[gname]
                s[0] += m10
                s[1] += f10
                s[2].append(sum(m10) / len(m10) - sum(f10) / len(f10))
                s[3] += md
                s[4] += fd
                s[5].append(sum(md) / len(md) - sum(fd) / len(fd))
    print("Search depth difference (missing side minus full side, plies): first 10 moves (pooled / per-game) | all moves (pooled / per-game)")
    for gname, _ in groups:
        s = stats[gname]
        if not s[2]:
            continue
        p10 = sum(s[0]) / len(s[0]) - sum(s[1]) / len(s[1])
        g10 = sum(s[2]) / len(s[2])
        pall = sum(s[3]) / len(s[3]) - sum(s[4]) / len(s[4])
        gall = sum(s[5]) / len(s[5])
        print(f"  {gname:3s} (n={len(s[2]):4d}): first 10 {p10:+.3f} / {g10:+.3f} | all {pall:+.3f} / {gall:+.3f}")


if __name__ == "__main__":
    if sys.argv[1] == "book":
        book(*sys.argv[2:5], Path(sys.argv[5]))
    elif sys.argv[1] == "table":
        table(Path(sys.argv[2]))
    elif sys.argv[1] == "depths":
        depths(sys.argv[2:])
    else:
        report(sys.argv[2:])
