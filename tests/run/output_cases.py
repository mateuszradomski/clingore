"""Asks clingo what its output looks like, and writes it down for tests/run_output_tests.blood: for each command line, what
the solver found, call by call, and the text that clingo printed. The test plays the first to the runner and expects the second.
Usage: output_cases.py CLINGO OUT [--few]. `--few` makes tests/run/output_cases.txt, the rest is for changes of the output. All times become 0; the test has a clock that stands still."""
import json, os, re, subprocess, sys, tempfile

CHOICE = "{a;b;c}. :- a,b. #show a/0. #show b/0. #show x(1):c."
COSTS = "{a;b;c}. :- not a, not b. #minimize{1@2,a:a;2@2,b:b;3@1:not c}."
EQUAL_COSTS = "{a;b;c}. :- not a, not b. #minimize{1@2,a:a;1@2,b:b;0@1:c}."
NEGATIVE_COSTS = "{a}. #minimize{1@-1:a}. #maximize{2@5:a; 5000000@5,1:a}."
PROGRAMS = {
    "choice": CHOICE, "costs": COSTS, "equal": EQUAL_COSTS, "negative": NEGATIVE_COSTS,
    "none": "a. :- a.", "none_costs": "{a}. :- a. :- not a. #minimize{1:a}.", "hidden": "{a}. #show.",
    "sure": "{a;c}. b:-a. b:-not a. d:-c. d:-not c.", "texts": 'x("q\\"\\\\\\nz"). y("ä").', "empty": "",
    "turns": "#include <incmode>. {x;y}. #program check(t). :- query(t), t\\2=1. #show x/0. #show y/0.",
    "plan": "#include <incmode>. #program step(t). {a(t)}. b(t) :- a(t), t>2. #program check(t). :- query(t), not b(t). #show b/1.",
    "plan_costs": "#include <incmode>. #program step(t). {a(t);b(t)}. #minimize{1@2,t:a(t);2,t:b(t)}. #program check(t). :- query(t), t<2. #show a/1.",
}
QUIET = ["", "-q", "-q0", "-q1", "-q0,1", "-q0,2", "-q1,0", "-q1,2", "-q2,0", "-q2,1", "-q0,0,0", "-q1,1,1", "-q2,2,0", "-q2,2,1"]
FORMATS = ["", "--outf=1", "--outf=2", "--outf=3"]
WISHES = {
    "choice": ["", "0", "2", "-e brave", "-e brave 2", "-e cautious", "0 --project", "0 --project=project"],
    "costs": ["", "1", "--opt-mode=optN 0", "--opt-mode=enum,1 0", "--opt-mode=enum 0", "--opt-mode=enum,2 1", "--opt-mode=ignore 0",
              "--opt-mode=opt,1", "--opt-mode=opt,0", "-e brave", "--opt-mode=optN -e brave"],
    "equal": ["--opt-mode=optN 0", "--opt-mode=optN 2", "--opt-mode=optN 1", "--opt-mode=optN -e cautious", "--opt-mode=ignore -e cautious 1"],
    "negative": [""], "none": ["", "-e brave", "0"], "none_costs": ["", "--opt-mode=optN"], "hidden": ["0", "-e brave"],
    "sure": ["-e cautious", "-e cautious 1"], "texts": ["0"], "empty": [""],
    "turns": ["-c imax=3 -c imin=9", "-c imax=4 -c imin=9 0", "-c imax=2 -c imin=2 -e brave", "-c imax=3 -c imin=3 -e brave"],
    "plan": ["", "0", "-c imax=2"], "plan_costs": ["-c imax=4 -c imin=9", "--opt-mode=optN -c imax=3 -c imin=9"],
}


FEW = "--few" in sys.argv
if FEW:
    QUIET, FORMATS = ["", "-q1", "-q1,1,1"], ["", "--outf=1", "--outf=2"]
    WISHES = {name: wishes[:1] for name, wishes in WISHES.items()}
    WISHES["costs"] += ["--opt-mode=optN 0", "-e brave"]
    WISHES["choice"] += ["-e brave 2"]


def run(clingo, arguments, directory):
    done = subprocess.run([clingo] + arguments, capture_output=True, cwd=directory, stdin=subprocess.DEVNULL, timeout=20)
    return done.returncode, done.stdout.decode()


def without_times(text):
    text = re.sub(r"\d+\.\d{3}(?=s|,|\n)", "0.000", text)
    text = re.sub(r"\d+\.\d\d(?=s)", "0.00", text)
    # We have no such stage that would be worth a line.
    text = re.sub(r"(% )?Preprocessing: .*\n", "", text)
    # The table of `-V2` is about the inside of clasp.
    text = re.sub(r"((% )?-{90}\|\n)(% )?ID:T.*\n\1(.*\d+:L\|.*\n)+", "", text)
    return text.replace("clingo version 5.8.0", "SOLVER")


def script(clingo, name, wish, directory):
    """What the solver says: a line for each answer (optimal, open consequences, values, costs), and one for each end."""
    _, out = run(clingo, ["--outf=2", "-q0,0,0"] + wish + [name], directory)
    lines = []
    for call in json.loads(out)["Call"]:
        models, witnesses = call["Models"], call.get("Witnesses", [])
        optimal_count = models.get("Optimal", 0) if "--opt-mode=optN" in wish else 0
        lines.append("call")
        for index, witness in enumerate(witnesses):
            is_optimal = index >= len(witnesses) - optimal_count
            open_count = witness.get("Consequences", {}).get("Open", 0)
            fields = ["answer", str(int(is_optimal)), str(open_count), " ".join(map(str, witness.get("Costs", [])))]
            lines.append("\t".join(fields + witness["Value"]))
        lines.append("end\t%s\t%s" % (models["More"], models.get("Optimum", "unknown")))
    return lines


def main():
    clingo, target = os.path.abspath(sys.argv[1]), sys.argv[2]
    cases, count = [], 0
    with tempfile.TemporaryDirectory(dir=os.path.dirname(os.path.abspath(target))) as directory:
        for name, program in PROGRAMS.items():
            open(os.path.join(directory, name), "w").write(program)
            for wish in WISHES[name]:
                lines = script(clingo, name, wish.split(), directory)
                for form in FORMATS:
                    for look in QUIET + ([] if FEW else ["-V0", "-V0 -q1", "-V2"]):
                        words = [word for word in (wish + " " + form + " " + look).split()] + [name]
                        code, out = run(clingo, words, directory)
                        assert code != 65, out
                        cases += ["case\t" + " ".join(words)] + lines + ["exit\t%d" % code]
                        cases += ["|" + line for line in without_times(out).split("\n")]
                        count += 1
    open(target, "w").write("\n".join(cases) + "\n")
    print(count, "cases")


main()
