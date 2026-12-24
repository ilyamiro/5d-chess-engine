#!/usr/bin/env python3
"""Follow-up missing-piece games (data/odds_more/PROTOCOL.md): middle-game positions and changed starts.

  odds_more.py midbook <mid.jsonl from odds_mid> <out dir>      mid.g.gz and mid_positions.jsonl.gz
  odds_more.py startbook <dir with <start>.g and .jsonl> <odds_check> <out dir>       starts.g.gz
  odds_more.py mid <data/odds_more> <game files ...>            results by number of timelines
  odds_more.py starts <data/odds_more> <game files ...>         which side of the board is expensive
"""
import collections
import gzip
import json
import math
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ELO = 400 / math.log(10)
PER_GROUP, PER_CELL, EVEN = 2000, 1000, 50
PAWNS = "/p*p*p*p*p*p*p*p*/8/8/8/8/P*P*P*P*P*P*P*P*/"
STARTS = {"half": "r*nbqk*bnr*" + PAWNS + "R*NBK*QBNR*", "nocastle": "rnbqkbnr" + PAWNS + "RNBQKBNR",
          "noqueen": "r*nb1k*bnr*" + PAWNS + "R*NB1K*BNR*"}
PIECES = {"Ra": "a1", "Rh": "h1", "Nb": "b1", "Ng": "g1", "Bc": "c1", "Bf": "f1"}


def gz(path, lines):
    with gzip.GzipFile(path, "wb", mtime=0) as f:
        for x in lines:
            f.write((x + "\n").encode())


def load(paths):
    for p in map(Path, paths):
        for f in sorted(p.rglob("*.jsonl*")) if p.is_dir() else [p]:
            with (gzip.open if f.suffix == ".gz" else open)(f, "rt") as h:
                yield from (json.loads(x) for x in h)


def midbook(src, out):
    """One position per source game; the rarest group chooses first."""
    pos = [json.loads(x) for x in open(src)]
    random.Random(20261217).shuffle(pos)
    used, take = set(), {1: [], 2: [], 3: []}
    for g in (3, 2, 1):
        for r in pos:
            if min(r["active"], 3) == g and r["id"] not in used and len(take[g]) < PER_GROUP:
                used.add(r["id"])
                take[g].append(r)
    book, info = [], []
    for i in range(PER_GROUP):
        for g in (1, 2, 3):
            r = take[g][i]
            lines = {"base": r["base"]}
            for k in "RNBQP":
                if k in r:
                    lines[k + " past"] = r[k]["past"]
                    if k in "RNB" and r[k]["now"] != r[k]["past"]:
                        lines[k + " now"] = r[k]["now"]
            book += [f"G 1 {p} moves" for p in lines.values()]
            info.append(json.dumps({"group": g, "cells": list(lines), **{k: v for k, v in r.items() if k != "base" and k not in "RNBQP"},
                                    "pieces": {k: {a: b for a, b in r[k].items() if a not in ("now", "past")} for k in "RNBQP" if k in r}}))
    gz(out / "mid.g.gz", book)
    gz(out / "mid_positions.jsonl.gz", info)
    print(len(book), "lines,", len(info), "positions")


def midgames(d, files):
    """Score of the side to move (the side that loses the piece) per position and cell."""
    info = [json.loads(x) for x in gzip.open(d / "mid_positions.jsonl.gz", "rt")]
    keys, lines = {}, (x.strip()[4:].removesuffix(" moves") for x in gzip.open(d / "mid.g.gz", "rt"))
    for i, r in enumerate(info):
        for c in r["cells"]:
            keys.setdefault(next(lines), []).append((i, c))
    y, why = collections.defaultdict(list), collections.Counter()
    for r in load(files):
        e = r["reason"].split(":")[0].split(" (")[0]
        why[e] += 1
        if e not in ("protocol", "illegal action", "nobestmove with legal actions"):
            for k in keys[r["position"]]:
                y[k].append(r["score"] if r["new_first"] else 1 - r["score"])
    print(sum(why.values()), "games, endings", dict(why))
    return info, y


def logit(cells):
    """{name: [(cluster, score)]} -> log-odds and influence of every cluster."""
    L, I, S = {}, {}, {}
    for c, v in cells.items():
        s = (sum(x for _, x in v) + .5) / (len(v) + 1)
        L[c], S[c], t = math.log(s / (1 - s)), (s, len(v)), collections.defaultdict(float)
        for k, x in v:
            t[k] += (x - s) / (len(v) * s * (1 - s))
        I[c] = t
    return L, I, S


def combo(L, I, w):
    t = collections.defaultdict(float)
    for c, k in w.items():
        for o, v in I[c].items():
            t[o] += k * v
    return sum(k * L[c] for c, k in w.items()), sum(v * v for v in t.values()) ** .5


def show(e, se):
    return f"{e * ELO:+7.1f} Elo [{(e - 1.96 * se) * ELO:.0f}, {(e + 1.96 * se) * ELO:.0f}]"


def pval(e, se):
    return math.erfc(abs(e / se) / 2 ** .5)


def fieller(L, I, top, bottom):
    (a, sa), (b, sb) = combo(L, I, top), combo(L, I, bottom)
    both = collections.Counter(top)
    both.update(bottom)
    cov, z2 = (combo(L, I, both)[1] ** 2 - sa ** 2 - sb ** 2) / 2, 1.96 ** 2
    A, B, C = b * b - z2 * sb ** 2, a * b - z2 * cov, a * a - z2 * sa ** 2
    if A <= 0 or B * B < A * C:
        return f"{a / b:.2f} (no finite interval)"
    r = (B * B - A * C) ** .5
    return f"{a / b:.2f} [{(B - r) / A:.2f}, {(B + r) / A:.2f}]"


def holm(ps):
    out, worst = {}, 0
    for i, (k, p) in enumerate(sorted(ps.items(), key=lambda x: x[1])):
        worst = max(worst, min(1, (len(ps) - i) * p))
        out[k] = worst
    return out


def mid(d, files):
    info, y = midgames(d, files)
    cells = collections.defaultdict(list)
    for (i, c), v in y.items():
        g = info[i]["group"]
        cells[g, c] += [(i, x) for x in v]
        # When the earlier boards never held the piece, both ways of taking it are the same.
        if c.endswith("past") and c[0] in "RNB" and c[0] + " now" not in info[i]["cells"]:
            cells[g, c[0] + " now"] += [(i, x) for x in v]
    # The Queen isn't on every board, so it's compared with the same positions only.
    for (i, c), v in y.items():
        if c == "base":
            for k in "QP":
                if k + " past" in info[i]["cells"]:
                    cells[info[i]["group"], "base" + k] += [(i, x) for x in v]
    L, I, S = logit(cells)
    groups = {"1 timeline": [1], "2 timelines": [2], "3 or more": [3], "2 and more": [2, 3]}

    def cost(k, v, gs, f=1.0):
        w = collections.Counter()
        for g in gs:
            w[g, "base" + (k if k in "QP" else "")] += f / len(gs)
            w[g, f"{k} {v}"] -= f / len(gs)
        return w

    def minus(a, b):
        w = collections.Counter(a)
        w.subtract(b)
        return w

    for name, gs in groups.items():
        print(f"\n== {name}: nothing missing, side to move scores "
              + ", ".join(f"{S[g, 'base'][0]:.3f} in {S[g, 'base'][1]}" for g in gs))
        for v in ("past", "now"):
            for k in "RNBQP" if v == "past" else "RNB":
                e, se = combo(L, I, cost(k, v, gs))
                r = "" if k == "B" else "  in Bishops " + fieller(L, I, cost(k, v, gs), cost("B", v, gs))
                print(f"{k} {v:4s} cost {show(e, se)}{r}")
            for k in "BN":
                e, se = combo(L, I, minus(cost("R", v, gs), cost(k, v, gs)))
                print(f"   R - {k} {v}: {show(e, se)}, p {pval(e, se):.2g}")
            e, se = combo(L, I, minus(cost("N", v, gs), cost("B", v, gs)))
            print(f"   N - B {v}: {show(e, se)}, p {pval(e, se):.2g}")
    many = groups["2 and more"]
    tests = {f"R - {k}": combo(L, I, minus(cost("R", "past", many), cost(k, "past", many))) for k in "BN"}
    h = holm({k: pval(*v) for k, v in tests.items()})
    print("\nMain tests: 2 and more timelines, with its past (Holm over the two)")
    for k, (e, se) in tests.items():
        print(f"  {k}: {show(e, se)}, p {pval(e, se):.2g}, Holm {h[k]:.2g}")
    print("Does it change with the timelines? (2 and more, minus 1)")
    for k in "RNBQ":
        e, se = combo(L, I, minus(cost(k, "past", many), cost(k, "past", [1])))
        print(f"  cost of {k}: {show(e, se)}, p {pval(e, se):.2g}")
    for k in "BN":
        a, b = (minus(cost("R", "past", gs), cost(k, "past", gs)) for gs in (many, [1]))
        e, se = combo(L, I, minus(a, b))
        print(f"  R - {k}: {show(e, se)}, p {pval(e, se):.2g}")
    print("The earlier boards of the piece ('past' minus 'now')")
    for name, gs in groups.items():
        for k in "RNB":
            e, se = combo(L, I, minus(cost(k, "past", gs), cost(k, "now", gs)))
            print(f"  {name}, {k}: {show(e, se)}, p {pval(e, se):.2g}")
    why(info, y)


def why(info, y):
    """Do moves, threats and captures explain which piece is missed most? Points per game lost."""
    import numpy as np
    rows = []
    for i, r in enumerate(info):
        if (i, "base") not in y:
            continue
        b = sum(y[i, "base"]) / len(y[i, "base"])
        for k in "RNB":
            v = y.get((i, k + " past"))
            if v:
                f = r["pieces"][k]
                rows.append((i, r["group"], k, b - sum(v) / len(v), f["here"], f["away"], f["take_here"] + f["take_away"],
                             f["check"], f["fork"], f["check_safe"], f["fork_safe"]))
    ids = np.array([r[0] for r in rows])
    grp, kind, d = np.array([r[1] for r in rows]), np.array([r[2] for r in rows]), np.array([r[3] for r in rows])
    F = np.array([r[4:] for r in rows], float)
    names = ["moves here", "moves away", "captures", "checks", "forks", "safe checks", "safe forks"]
    print("\nWhat explains the cost? Mean of each ability, then regressions on the points lost per game")
    for g in (1, 2, 3):
        for k in "RNB":
            m = (grp == g) & (kind == k)
            print(f"  group {g} {k}: lost {d[m].mean():.3f}  " + "  ".join(f"{n} {x:.2f}" for n, x in zip(names, F[m].mean(0))))
    base = [np.ones(len(d)), grp == 2, grp == 3]
    models = {"kind only": [], "+ moves": [0, 1], "+ moves, captures, checks, forks": [0, 1, 2, 3, 4],
              "+ all, with safe checks and forks": list(range(7))}
    for title, use in models.items():
        X = np.column_stack(base + [kind == "R", kind == "N"] + [F[:, j] for j in use]).astype(float)
        XX = np.linalg.inv(X.T @ X)
        beta = XX @ X.T @ d
        u = X * (d - X @ beta)[:, None]
        t = np.zeros((len(info), X.shape[1]))
        np.add.at(t, ids, u)
        se = np.sqrt(np.diag(XX @ t.T @ t @ XX))
        lab = ["", "", "", "Rook - Bishop", "Knight - Bishop"] + [names[j] for j in use]
        print(f"  {title}: " + ", ".join(f"{n} {b:+.4f} ({s:.4f})" for n, b, s in list(zip(lab, beta, se))[3:]))
    print("  + moves by timeline group:")
    for glabel, mask in (("1", grp == 1), ("2", grp == 2), ("3+", grp == 3), ("2+", grp >= 2)):
        cols = [np.ones(mask.sum())] + ([(grp[mask] == 3).astype(float)] if glabel == "2+" else [])
        cols += [(kind[mask] == "R").astype(float), (kind[mask] == "N").astype(float), F[mask, 0], F[mask, 1]]
        X = np.column_stack(cols)
        XX = np.linalg.inv(X.T @ X)
        beta = XX @ X.T @ d[mask]
        u = X * (d[mask] - X @ beta)[:, None]
        _, inv = np.unique(ids[mask], return_inverse=True)
        t = np.zeros((inv.max() + 1, X.shape[1]))
        np.add.at(t, inv, u)
        se = np.sqrt(np.diag(XX @ t.T @ t @ XX))
        off = 2 if glabel == "2+" else 1
        lab = ["Rook - Bishop", "Knight - Bishop", "moves here", "moves away"]
        print(f"    group {glabel:2s}: " + ", ".join(f"{n} {b:+.4f} ({s:.4f})" for n, b, s in zip(lab, beta[off:], se[off:])))
    for g in (1, 2, 3):
        m = (grp == g) & (kind == "R")
        print(f"    group {g} Rook moves_away == 0: {(F[m, 1] == 0).mean():.1%}")


def position(board):
    return f"size 8x8 odd fen [{board}:0:0:b][{board}:0:1:w]"


def startcells():
    out = {}
    for s, b in STARTS.items():
        out[position(b)] = (s, "none", "-")
        rows = b.split("/")
        for p, sq in PIECES.items():
            for side, i in (("w", 7), ("b", 0)):
                r = re.findall(r"[A-Za-z]\*?|\d", rows[i])
                r["abcdefgh".index(sq[0])] = "1"
                new = "".join(r).replace("11", "2")
                out[position("/".join(rows[:i] + [new] + rows[i + 1:]))] = (s, p, side)
    return out


def startbook(src, check, out):
    cells = {v: k for k, v in startcells().items()}
    rows = []
    for n, s in enumerate(STARTS):
        ev = collections.defaultdict(list)
        key = lambda o: " ".join(o.split(" submit")[:4])
        for r in load([src / f"{s}.jsonl"]):
            ev[key(r["moves"])].append(r["evals"][0])
        ops = [x.split(" moves ")[1].strip() for x in open(src / f"{s}.g")]
        even = [o for o in ops if len(ev[key(o)]) == 2 and abs(sum(ev[key(o)]) / 2) <= EVEN]

        def legal(pos, use):
            with tempfile.NamedTemporaryFile("w", suffix=".g") as f:
                f.writelines(f"G 1 {pos} moves {o}\n" for o in use)
                f.flush()
                t = subprocess.run([check, f.name], capture_output=True, text=True, check=True).stdout
            return {x.split(" moves ")[1] for x in t.splitlines()}

        rows += [(i, n, 0, cells[s, "none", "-"], o) for i, o in enumerate(even[:PER_CELL])]
        for c, (p, sq) in enumerate(PIECES.items(), 1):
            free = [o for o in even if not re.search(f"{sq}|{sq[0]}8", o)]
            pw, pb = cells[s, p, "w"], cells[s, p, "b"]
            ok = legal(pw, free) & legal(pb, free)
            use = [o for o in free if o in ok]
            assert len(use) >= PER_CELL, (s, p, len(use))
            rows += [(i, n, c, q, o) for i, o in enumerate(use[:PER_CELL]) for q in (pw, pb)]
        print(s, len(ops), "openings,", len(even), "even")
    rows.sort(key=lambda r: r[:3])
    gz(out / "starts.g.gz", [f"G 1 {q} moves {o}" for *_, q, o in rows])
    print(len(rows), "lines")


def starts(d, files):
    cells, why, where = collections.defaultdict(list), collections.Counter(), startcells()
    for r in load(files):
        e = r["reason"].split(":")[0].split(" (")[0]
        why[e] += 1
        if e in ("protocol", "illegal action", "nobestmove with legal actions"):
            continue
        s, p, side = where[r["position"]]
        white = r["score"] if r["new_first"] else 1 - r["score"]
        cells[s, p, side].append((s + " ".join(r["moves"].split(" submit")[:4]), 1 - white if side == "b" else white))
    print(sum(why.values()), "games, endings", dict(why))
    L, I, S = logit(cells)
    pairs = {"Rook": ("Rh", "Ra"), "Knight": ("Ng", "Nb"), "Bishop": ("Bf", "Bc")}
    for s in STARTS:
        n = S[s, "none", "-"]
        print(f"\n== {s}: nothing missing, White scores {n[0]:.3f} in {n[1]}")
        for p in PIECES:
            # Each side on its own is compared with an even game.
            cs = [combo(L, I, {(s, p, x): -1.0}) for x in "wb"]
            e, se = combo(L, I, {(s, p, x): -.5 for x in "wb"})
            print(f"{p}: cost {show(e, se)}   as White {show(*cs[0])}   as Black {show(*cs[1])}")
    gap = lambda s, names, sides: {k: v for n in names for h, a in [pairs[n]] for x, f in sides.items()
                                   for k, v in (((s, h, x), -f / len(names)), ((s, a, x), f / len(names)))}
    print("\nf-, g- and h-side minus a-, b- and c-side")
    for s in STARTS:
        for title, names in [("all three", list(pairs)), *((n, [n]) for n in pairs)]:
            line = f"  {s:8s} {title:9s}"
            for t, sides in (("both", {"w": .5, "b": .5}), ("White", {"w": 1.0}), ("Black", {"b": 1.0})):
                line += f"  {t} {show(*combo(L, I, gap(s, names, sides)))}"
            print(line)
    print("\nMain tests (Holm over the three)")
    tests = {"half: near the own King minus near the enemy King": combo(L, I, gap("half", pairs, {"b": .5, "w": -.5})),
             "noqueen: gap between the sides": combo(L, I, gap("noqueen", pairs, {"w": .5, "b": .5})),
             "nocastle: gap between the Rooks": combo(L, I, gap("nocastle", ["Rook"], {"w": .5, "b": .5}))}
    h = holm({k: pval(*v) for k, v in tests.items()})
    for k, (e, se) in tests.items():
        print(f"  {k}: {show(e, se)}, p {pval(e, se):.2g}, Holm {h[k]:.2g}")


if __name__ == "__main__":
    cmd, a = sys.argv[1], sys.argv[2:]
    if cmd == "midbook":
        midbook(a[0], Path(a[1]))
    elif cmd == "startbook":
        startbook(Path(a[0]), a[1], Path(a[2]))
    else:
        {"mid": mid, "starts": starts}[cmd](Path(a[0]), a[1:])
