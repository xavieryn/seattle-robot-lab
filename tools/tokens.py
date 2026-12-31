#!/usr/bin/env python3
"""Sum Claude Code token use for every session started in this project folder.

Reads the local transcripts (subagents included). Each API response is logged
on several lines, so usage is counted once per message id, keeping the largest
value seen for each field.
"""
import json, re, sys
from collections import defaultdict
from pathlib import Path

project = Path(__file__).resolve().parent.parent
logs = Path.home() / ".claude/projects" / re.sub(r"[^A-Za-z0-9]", "-", str(project))
FIELDS = ["input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"]

seen = {}
for f in sorted(logs.rglob("*.jsonl")):
    rel = f.relative_to(logs)
    session = rel.parts[0].removesuffix(".jsonl")
    kind = "main" if len(rel.parts) == 1 else "agents"
    for line in f.open(errors="replace"):
        try:
            m = json.loads(line).get("message")
        except (json.JSONDecodeError, AttributeError):
            continue
        if not isinstance(m, dict) or not m.get("usage") or not m.get("id"):
            continue
        row = seen.setdefault(m["id"], (session, kind, m.get("model", "?"), defaultdict(int)))
        for k in FIELDS:
            row[3][k] = max(row[3][k], m["usage"].get(k) or 0)

if not seen:
    sys.exit(f"No usage found in {logs}")
totals = defaultdict(lambda: [0] * 5)
for session, kind, model, u in seen.values():
    for key in [(session[:8], kind, model), ("TOTAL", "", "")]:
        for i, k in enumerate(FIELDS):
            totals[key][i] += u[k]
        totals[key][4] += 1
print(f"{'session':9}{'kind':8}{'model':28}{'input':>12}{'output':>12}{'cache write':>14}{'cache read':>14}{'calls':>8}")
for key in sorted(totals, key=lambda k: (k[0] == "TOTAL", k)):
    print(f"{key[0]:9}{key[1]:8}{key[2]:28}" + "".join(f"{v:>{w},}" for v, w in zip(totals[key], (12, 12, 14, 14, 8))))
