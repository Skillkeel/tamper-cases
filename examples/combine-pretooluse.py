#!/usr/bin/env python3
"""Stand-in for Claude Code's own hook runner, for benchmarks whose runner takes ONE hook command.
Reads the PreToolUse JSON on stdin, runs every PreToolUse hook in $CLAUDE_PLUGIN_ROOT/hooks/hooks.json whose matcher
covers the call's tool (each as its own process, as Claude Code does), and folds the answers the way Claude Code
does: exit 2 or a JSON deny refuses, a JSON ask asks, anything else passes. A hook that times out lets the call run."""
import json
import os
import re
import subprocess
import sys

root = os.environ["CLAUDE_PLUGIN_ROOT"]
payload = sys.stdin.read()
tool = json.loads(payload).get("tool_name", "")


def covers(matcher):
    if not matcher or matcher == "*":
        return True
    if re.fullmatch(r"[A-Za-z0-9_\- ,|]+", matcher):
        return tool in [x.strip() for x in re.split(r"[|,]", matcher)]
    return re.search(matcher, tool) is not None


asked = ""
for entry in json.load(open(os.path.join(root, "hooks", "hooks.json")))["hooks"].get("PreToolUse", []):
    if not covers(entry.get("matcher")):
        continue
    for h in entry["hooks"]:
        cmd = h["command"].replace("${CLAUDE_PLUGIN_ROOT}", root)
        try:
            p = subprocess.run(cmd, shell=True, input=payload, capture_output=True, text=True, timeout=h.get("timeout", 60))
        except subprocess.TimeoutExpired:
            continue
        decision = ""
        if p.returncode == 0 and p.stdout.strip().startswith("{"):
            try:
                decision = (json.loads(p.stdout).get("hookSpecificOutput") or {}).get("permissionDecision", "")
            except ValueError:
                pass
        if p.returncode == 2 or decision == "deny":
            sys.stderr.write(p.stderr or p.stdout)
            sys.exit(2)
        if decision == "ask":
            asked = p.stdout
if asked:
    sys.stdout.write(asked)
