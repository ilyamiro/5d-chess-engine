# ftxi_check.py <original 5dchess> <patched 5dchess> <test positions> <training positions>
#   The patched ftxi must play exactly like the original: same moves, scores and playout counts
#   at a fixed number of playouts and a fixed seed. Exits 1 on any difference.
# ftxi_check.py train <instrumented 5dchess> <training positions>
#   The profile run of the profile-guided build.
import re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

START = ("position size 8x8 odd fen [1nbqk*bnr*/p*p*p*p*p*p*p*p*/8/8/8/8/P*P*P*P*P*P*P*P*/R*NBQK*BNR*:0:0:b]"
         "[1nbqk*bnr*/p*p*p*p*p*p*p*p*/8/8/8/8/P*P*P*P*P*P*P*P*/R*NBQK*BNR*:0:1:w]")

def lines(path):
    return open(path).read().split("\n")

def play(binary, positions, depth, seed):
    """All output except the timing fields, and the time the searches took."""
    p = subprocess.Popen([binary, "mcts", "-s", str(seed)], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, text=True, bufsize=1)
    out, seconds = [], 0.0
    for i, x in enumerate(positions):
        p.stdin.write(f"{x}\ngo depth {depth}\n")
        while True:
            line = p.stdout.readline().strip()
            m = re.search(r"elapsed_seconds=(\S+)", line)
            if m:
                seconds += float(m[1])
            line = re.sub(r"(elapsed_seconds|ips)=\S+ ", "", line)
            out.append(f"{i} {line}")
            if not line or line.startswith(("bestmove", "nobestmove")):
                break
    p.stdin.write("quit\n")
    p.stdin.close()
    p.wait()
    return out, seconds

if sys.argv[1] == "train":
    play(sys.argv[2], lines(sys.argv[3])[:40], 30, 3)
    sys.exit(0)

orig, fast, pos, train = sys.argv[1], sys.argv[2], lines(sys.argv[3]), lines(sys.argv[4])
checks = [("40 training positions, 500 playouts, seed 11", train[:40], 50, 11),
          ("60 test positions, 500 playouts, seed 7", pos[:60], 50, 7),
          ("8 test positions, 3000 playouts, seed 5", pos[:8], 300, 5),
          ("a start without the a-Rook, 3000 playouts, seed 3", [START], 300, 3)]
bad = 0
with ThreadPoolExecutor(2) as ex:
    for name, positions, depth, seed in checks:
        a, b = ex.map(lambda binary: play(binary, positions, depth, seed), (orig, fast))
        same = a[0] == b[0] and len(a[0]) > 2 * len(positions)
        bad += not same
        print(f"{'SAME' if same else 'DIFFERENT'}: {name} ({len(a[0])} lines); "
              f"search time {a[1]:.1f} s original, {b[1]:.1f} s patched, x{a[1] / max(b[1], 1e-9):.2f}")
        if not same:
            for x, y in zip(a[0], b[0]):
                if x != y:
                    print(f"  first difference:\n  {x}\n  {y}")
                    break
sys.exit(1 if bad else 0)
