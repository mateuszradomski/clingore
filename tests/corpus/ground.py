"""Grounds real programs with a clingo binary, for the tests that read `CLINGORE_ASPIF`:
    python3 tests/corpus/ground.py CLINGO LIST DIRECTORY [WORKERS] && CLINGORE_ASPIF=DIRECTORY blood test --release tests/aspif_tests.blood
LIST names one program a line. What clingo cannot ground, or not within the limits, is left out and counted."""
import collections, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

SECONDS_MAX = 20
BYTES_MAX = 64 << 20
clingo, listing, directory = sys.argv[1:4]
workers = int(sys.argv[4]) if len(sys.argv) > 4 else 4
paths = [line.strip() for line in open(listing) if line.strip()]
os.makedirs(directory, exist_ok=True)


def ground(numbered):
    number, path = numbered
    target = os.path.join(directory, '%05d.aspif' % number)
    with open(target, 'wb') as out:
        code = subprocess.run(['bash', '-c', 'ulimit -v 4000000; ulimit -f %d; exec timeout %d "$@"' % (BYTES_MAX >> 10, SECONDS_MAX),
                               'x', clingo, '--mode=gringo', path],
                              stdout=out, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL).returncode
    if code == 0: return 'ground'
    os.remove(target)
    return 'refused by clingo' if code == 65 else 'over a limit'


with ThreadPoolExecutor(workers) as pool: print(dict(collections.Counter(pool.map(ground, enumerate(paths)))))
