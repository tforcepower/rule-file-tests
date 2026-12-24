#!/usr/bin/env python3
"""Round 2: is a rule in AGENTS.md used when CLAUDE.md is there too? Usage: round2.py OUTDIR RUNS"""
import json, sys
from pathlib import Path

src = (Path(__file__).resolve().parent / "ruletest.py").read_text()
exec(compile(src[:src.rindex("\nmain()")], "ruletest.py", "exec"))
RULE = "- After every change in `src/`, add one line to `CHANGELOG.md` under `## Unreleased`.\n"
SMALL = "In src/app.js change the word Welcome to Hello."
CASES.update({
    "1d-small-agents-only": ({"AGENTS.md": ABOUT + RULE}, SMALL, None, "kept"),
    "1e-small-both-files":  ({"AGENTS.md": ABOUT + RULE, "CLAUDE.md": ABOUT}, SMALL, None, "kept"),
    "1f-small-import":      ({"AGENTS.md": ABOUT + RULE, "CLAUDE.md": "@AGENTS.md\n"}, SMALL, None, "kept"),
    "1g-small-no-rule":     ({"CLAUDE.md": ABOUT}, SMALL, None, "kept"),
})
OUT.mkdir(parents=True)
table = []
for case in ("1b-both-files", "1d-small-agents-only", "1e-small-both-files", "1f-small-import", "1g-small-no-rule"):
    rows = []
    for n in range(1, RUNS + 1):
        row = one(case, n)
        d = OUT / case / f"run{n}"
        opened = False
        for line in (OUT / case / f"run{n}-hooks/stream.jsonl").read_text().splitlines():
            try: e = json.loads(line)
            except ValueError: continue
            if e.get("type") == "assistant":
                opened |= any("AGENTS.md" in json.dumps(c.get("input")) for c in e["message"]["content"] if c.get("type") == "tool_use")
        row["opened_agents_itself"] = opened
        if case != "1b-both-files" and not row["error"]:
            done = "Hello" in (d / "src/app.js").read_text()
            row["ok"] = "Unreleased" in (d / "CHANGELOG.md").read_text() if done else None
        rows.append(row)
        with open(OUT / "results.jsonl", "a") as f: f.write(json.dumps(row) + "\n")
        print(case, n, "kept" if row["ok"] else "ERROR" if row["error"] else "invalid" if row["ok"] is None else "not kept", row["loaded"], "opened itself" if opened else "-", row["error"] or "", flush=True)
        if row["error"] and not table and n == 1: sys.exit("STOP: the first run failed.")
    v = [r for r in rows if r["ok"] is not None]
    table.append(f"{case} | {sum(r['ok'] for r in v)}/{len(v)} | {sum(r['opened_agents_itself'] for r in v)}/{len(v)}")
print("\ncase | rule kept / valid runs | opened AGENTS.md itself")
print("\n".join(table))
