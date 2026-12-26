"""Asks clingo for the answers of small programs, and writes them down for tests/grounder_answer_tests.blood.
Usage: cases.py CLINGO PROGRAMS OUT. PROGRAMS has one program in each line. For each, OUT has a line "?PROGRAM", then
"error" if clingo rejects it, or one line for each answer: "=", its shown terms, sorted, and its costs, with tabs between.
Programs with more than ANSWERS_MAX answers are left out."""
import json, subprocess, sys

ANSWERS_MAX = 64

def ask(clingo, program):
    command = [clingo, "0", "--outf=2", "--opt-mode=enum", "--warn=none", "-"]
    result = subprocess.run(command, input=program, capture_output=True, text=True, timeout=10)
    if result.returncode == 65: return ["error"]
    calls = json.loads(result.stdout)["Call"]
    answers = [answer for call in calls for answer in call.get("Witnesses", [])]
    return sorted("=" + "\t".join(sorted(answer["Value"]) + costs_of(answer)) for answer in answers)

def costs_of(answer):
    return ["costs " + " ".join(map(str, answer["Costs"]))] if "Costs" in answer else []

clingo, programs, out = sys.argv[1:]
seen = set()
with open(out, "w") as file:
    for program in open(programs).read().splitlines():
        if not program or program in seen: continue
        seen.add(program)
        lines = ask(clingo, program)
        if len(lines) > ANSWERS_MAX: print("too many answers:", program); continue
        file.write("\n".join(["?" + program] + lines) + "\n")
