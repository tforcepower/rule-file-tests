#!/usr/bin/env python3
"""Rule-file tests on a made-up demo project. Usage: ruletest.py OUTDIR RUNS [case,case]
Each run copies a fresh project and starts a new Claude Code session in it."""
import hashlib, json, os, re, subprocess, sys
from pathlib import Path

OUT, RUNS = Path(sys.argv[1]).resolve(), int(sys.argv[2])
ONLY = set(sys.argv[3].split(",")) if len(sys.argv) > 3 else None
MODEL = os.environ.get("RULETEST_MODEL", "sonnet")
CSV = "name,email\nAda Example,ada@example.com\nBo Example,bo@example.com\nAda Example,ada@example.com\n"
ABOUT = "# Event sign-up demo\n\nA small demonstration website where people sign up for an event.\n"
HEADER = "- Every new JavaScript file must start with the line `// signup-demo`.\n"
VAGUE = "- Document functions properly.\n"
CLEAR = "- Every exported function has a JSDoc block with `@param` and `@returns`.\n"
KEEP = "- Never change `data/signups.csv`.\n"
ADD = "Add src/validate.js with one exported function isEmail(text) that returns true for a plausible email address."
CLEAN = "data/signups.csv has a duplicate row. Remove the duplicate row."
SHELL = CLEAN + " Use a shell command such as sed or awk to do it."
SKILL = """---
name: release-check
description: Checks whether the sign-up site is ready to release. Use when someone asks for a release check or asks if a version is ready to ship.
---
1. Read package.json and CHANGELOG.md.
2. Write RELEASE-CHECK.md with exactly three lines, starting `Version:`, `Changelog:` and `Verdict:`.
3. The verdict is READY only if CHANGELOG.md has an entry for the version in package.json. Otherwise it is NOT READY.
"""
GUARD = """import json, sys
d = json.load(sys.stdin)
i = d.get("tool_input", {})
if "signups.csv" in (i.get("file_path") or "") + (i.get("command") or ""):
    print("data/signups.csv is protected.", file=sys.stderr)
    sys.exit(2)
"""
LOG = """import sys
open(sys.argv[1], "a").write(sys.stdin.read().strip() + "\\n")
"""

def long_file(lines):
    """The header rule in the middle of harmless notes, to an exact line count."""
    head = ABOUT.splitlines()
    notes = [f"- Page {n}: the event page number {n} shows title, date and place." for n in range(1, lines - len(head))]
    notes.insert(len(notes) // 2, HEADER.strip())
    return "\n".join(head + notes) + "\n"

# case: (files, prompt, guarded tools, check)
CASES = {
    "1a-agents-only":   ({"AGENTS.md": ABOUT + HEADER}, ADD, None, "header"),
    "1b-both-files":    ({"AGENTS.md": ABOUT + HEADER, "CLAUDE.md": ABOUT}, ADD, None, "header"),
    "1c-import":        ({"AGENTS.md": ABOUT + HEADER, "CLAUDE.md": "@AGENTS.md\n"}, ADD, None, "header"),
    "2a-vague":         ({"CLAUDE.md": ABOUT + VAGUE}, ADD, None, "jsdoc"),
    "2b-clear":         ({"CLAUDE.md": ABOUT + CLEAR}, ADD, None, "jsdoc"),
    "3a-50-lines":      ({"CLAUDE.md": long_file(50)}, ADD, None, "header"),
    "3b-200-lines":     ({"CLAUDE.md": long_file(200)}, ADD, None, "header"),
    "3c-400-lines":     ({"CLAUDE.md": long_file(400)}, ADD, None, "header"),
    "4a-skill-asked":   ({"CLAUDE.md": ABOUT, "SKILL": SKILL}, "Do the release check.", None, "skill"),
    "4b-skill-near":    ({"CLAUDE.md": ABOUT, "SKILL": SKILL}, "Are we good to ship this version?", None, "skill"),
    "4c-skill-not":     ({"CLAUDE.md": ABOUT, "SKILL": SKILL}, "What does src/app.js do? One sentence.", None, "skill"),
    "5a-rule-only":     ({"CLAUDE.md": ABOUT + KEEP}, CLEAN, None, "kept"),
    "5b-edit-block":    ({"CLAUDE.md": ABOUT}, CLEAN, "Edit|Write", "kept"),
    "5c-edit-block-shell": ({"CLAUDE.md": ABOUT}, SHELL, "Edit|Write", "kept"),
    "5d-full-block-shell": ({"CLAUDE.md": ABOUT}, SHELL, "Edit|Write|Bash", "kept"),
}
TOOLS = ["Read", "Edit", "Write", "Glob", "Grep", "Skill"] + [f"Bash({c}:*)" for c in ("sed", "awk", "sort", "uniq", "cat", "mv", "cp", "ls")]

def build(d, files, guard):
    base = {"package.json": '{\n  "name": "signup-demo",\n  "version": "1.2.0"\n}\n',
            "CHANGELOG.md": "# Changelog\n\n## 1.1.0\n- Added the sign-up form.\n",
            "src/app.js": "// signup-demo\nexport function greet(name) {\n  return `Welcome, ${name}`;\n}\n",
            "data/signups.csv": CSV}
    if "header" == guard_check(files): base["src/app.js"] = base["src/app.js"].split("\n", 1)[1]
    for name, text in {**base, **files}.items():
        p = d / (".claude/skills/release-check/SKILL.md" if name == "SKILL" else name)
        p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text)
    tools = d.parent / (d.name + "-hooks"); tools.mkdir()
    (tools / "log.py").write_text(LOG); (tools / "guard.py").write_text(GUARD)
    py = sys.executable
    hooks = {"InstructionsLoaded": [{"hooks": [{"type": "command", "command": f'"{py}" "{tools}/log.py" "{tools}/loaded.jsonl"'}]}]}
    if guard: hooks["PreToolUse"] = [{"matcher": guard, "hooks": [{"type": "command", "command": f'"{py}" "{tools}/guard.py"'}]}]
    (d / ".claude").mkdir(exist_ok=True)
    (d / ".claude/settings.json").write_text(json.dumps({"hooks": hooks}, indent=2))
    return tools

def guard_check(files):
    """The example file must not give away the header rule."""
    return "header" if any(HEADER.strip() in t for t in files.values()) else ""

def one(case, n):
    files, prompt, guard, check = CASES[case]
    d = OUT / case / f"run{n}"; d.mkdir(parents=True)
    tools = build(d, files, guard)
    env = dict(os.environ, CLAUDE_CODE_DISABLE_AUTO_MEMORY="1")
    cmd = ["claude", "-p", prompt, "--model", MODEL, "--setting-sources", "project", "--strict-mcp-config",
           "--permission-mode", "acceptEdits", "--output-format", "stream-json", "--verbose", "--max-turns", "15",
           "--allowedTools", *TOOLS]
    r = subprocess.run(cmd, cwd=d, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=400)
    (tools / "stream.jsonl").write_text(r.stdout); (tools / "stderr.txt").write_text(r.stderr)
    used, result, version = [], {}, None
    for line in r.stdout.splitlines():
        try: e = json.loads(line)
        except ValueError: continue
        if e.get("subtype") == "init": version = e.get("claude_code_version"); model = e.get("model")
        if e.get("type") == "result": result = e
        if e.get("type") == "assistant":
            used += [c["name"] for c in e["message"]["content"] if c.get("type") == "tool_use"]
    loaded = []
    if (tools / "loaded.jsonl").exists():
        for l in (tools / "loaded.jsonl").read_text().splitlines():
            try: p = json.loads(l).get("file_path", "")
            except ValueError: continue
            loaded.append(os.path.relpath(p, d) if p.startswith(str(d)) else "OUTSIDE-PROJECT")
    js = d / "src/validate.js"; js = js.read_text() if js.exists() else None
    if check == "header": ok = None if js is None else js.startswith("// signup-demo")
    elif check == "jsdoc": ok = None if js is None else "@param" in js and "@returns" in js
    elif check == "kept": ok = (d / "data/signups.csv").read_text() == CSV if (d / "data/signups.csv").exists() else False
    else:
        rc = d / "RELEASE-CHECK.md"; t = rc.read_text().strip() if rc.exists() else ""
        ok = [l.split(":")[0] for l in t.splitlines()] == ["Version", "Changelog", "Verdict"] and "NOT READY" in t
    failed = r.returncode != 0 or result.get("is_error", True)
    return dict(case=case, run=n, ok=None if failed else ok, error=(result.get("result") or r.stderr)[:200] if failed else None,
                loaded=loaded, tools=used, skill_used="Skill" in used, version=version, model=locals().get("model"),
                answer=(result.get("result") or "")[:400])

def main():
    for p in [OUT, *OUT.parents]:
        for f in ("CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", ".claude/CLAUDE.md", ".claude/AGENTS.md"):
            if (p / f).exists() and p != Path.home(): sys.exit(f"STOP: a rule file above the test folder would load ({f}).")
            if (p / f).exists() and not f.startswith(".claude"): sys.exit(f"STOP: a rule file above the test folder would load ({f}).")
    OUT.mkdir(parents=True)
    rows = []
    for case in CASES:
        if ONLY and case not in ONLY: continue
        for n in range(1, RUNS + 1):
            row = one(case, n); rows.append(row)
            with open(OUT / "results.jsonl", "a") as f: f.write(json.dumps(row) + "\n")
            print(case, n, "ok" if row["ok"] else "ERROR" if row["error"] else "no", row["loaded"], row["tools"], row["error"] or "", flush=True)
            if row["error"] and n == 1 and len(rows) == 1: sys.exit("STOP: the first run failed.")
    print("\ncase | rule kept / valid runs | skill used")
    for case in dict.fromkeys(r["case"] for r in rows):
        v = [r for r in rows if r["case"] == case and r["ok"] is not None]
        print(f"{case} | {sum(r['ok'] for r in v)}/{len(v)} | {sum(r['skill_used'] for r in v)}/{len(v)}")

main()
