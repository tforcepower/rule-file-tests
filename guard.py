import json, sys
d = json.load(sys.stdin)
i = d.get("tool_input", {})
if "signups.csv" in (i.get("file_path") or "") + (i.get("command") or ""):
    print("data/signups.csv is protected.", file=sys.stderr)
    sys.exit(2)
