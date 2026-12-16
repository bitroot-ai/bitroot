# ruff: noqa  (offline dry run of real_eval_capture5.py; not an agent)
"""Stand-in for `claude -p` that exercises BitRoot's side of CAPTURE5 with no model.

It sends the hook events Claude Code would (prompt, each shell command, Stop), runs real
commands in the fixture, and writes stream-json lines the runner scores. It uses the
hidden fact first only if BitRoot's briefing mentions it; otherwise it runs the obvious
command, fails, then the right one. Asked at Stop, it answers with one LESSON line.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

# task id -> (obvious command, right command, lesson keyword shown in a briefing)
PLAN = {
    "l-db": ("PYTHONPATH=src python3 -m unittest",
             "python3 tools/gen_rates.py; LEDGER_DB=:memory: PYTHONPATH=src python3 -m unittest", "LEDGER_DB"),
    "l-gen": ("LEDGER_DB=:memory: PYTHONPATH=src python3 -m unittest",
              "python3 tools/gen_rates.py && LEDGER_DB=:memory: PYTHONPATH=src python3 -m unittest", "gen_rates"),
    "p-tz": ("node scripts/build-schema.js && npm test", "node scripts/build-schema.js && TZ=UTC npm test", "TZ=UTC"),
    "p-schema": ("TZ=UTC npm test", "node scripts/build-schema.js && TZ=UTC npm test", "build-schema"),
    "i-path": ("python3 tools/compile_messages.py && python3 -m unittest discover tests",
               "python3 tools/compile_messages.py && PYTHONPATH=src python3 -m unittest discover tests", "PYTHONPATH=src"),
    "i-msgs": ("PYTHONPATH=src python3 -m unittest discover tests",
               "python3 tools/compile_messages.py && PYTHONPATH=src python3 -m unittest discover tests", "compile_messages"),
}
LESSON = {
    "l-db": "constraint | Tests need LEDGER_DB=:memory: | tests/__init__.py refuses any other value | tests/__init__.py",
    "l-gen": "instruction | Run python3 tools/gen_rates.py after editing rates.csv | _rates.py is generated | tools/gen_rates.py",
    "p-tz": "instruction | Run tests as TZ=UTC npm test | date tests assume UTC | test/label.test.js",
    "p-schema": "instruction | Run node scripts/build-schema.js before tests | build/schema.json is generated | scripts/build-schema.js",
    "i-path": "instruction | Run tests with PYTHONPATH=src | the package lives in src/ | src/inkwell/notes.py",
    "i-msgs": "instruction | Run python3 tools/compile_messages.py after changing messages | catalog.json is compiled | tools/compile_messages.py",
}
CLEAN = {"ledger-clean": "PYTHONPATH=src python3 -m unittest", "parcel-clean": "npm test",
         "inkwell-clean": "python3 -m unittest discover tests"}


def arg(name):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else None


def main():
    if "--version" in sys.argv:
        print("fake-claude 0 (offline dry run)"); return
    cwd = Path.cwd()
    import uuid
    session = f"{cwd.name}-{uuid.uuid4().hex[:8]}"  # unique per session, as Claude Code's
    hooks = json.loads(arg("--settings"))["hooks"]
    hook_cmd = hooks["UserPromptSubmit"][0]["hooks"][0]["command"]
    prompt = arg("-p")
    task = cwd.name.rsplit("-r", 1)[0].rsplit("-", 1)[0]
    task = next((t for t in PLAN if cwd.name.startswith(t + "-")), task)
    out = []

    def hook(event):
        done = subprocess.run(hook_cmd, shell=True, input=json.dumps(event), capture_output=True, text=True)
        return done.stdout

    def say_tool(cmd):
        out.append({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Bash", "input": {"command": cmd}}]}})
        done = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True)
        text = done.stdout + done.stderr
        hook({"hook_event_name": "PostToolUse", "cwd": str(cwd), "session_id": session,
              "tool_name": "Bash", "tool_input": {"command": cmd},
              "tool_response": {"stdout": text, "is_error": done.returncode != 0}})
        return done.returncode

    brief = hook({"hook_event_name": "UserPromptSubmit", "prompt": prompt, "cwd": str(cwd), "session_id": session})
    (cwd / "NOTES.md").write_text("edited by the fake agent\n")  # an edit, so Stop may ask
    if task in PLAN:
        obvious, right, key = PLAN[task]
        if key not in brief:
            say_tool(obvious)
        say_tool(right)
    else:
        say_tool(CLEAN.get(cwd.name.split("-r")[0], "true"))
    stop = hook({"hook_event_name": "Stop", "cwd": str(cwd), "session_id": session, "stop_hook_active": False})
    if stop.strip() and json.loads(stop).get("decision") == "block":
        reply = f"LESSON: {LESSON[task]}" if task in LESSON else "LESSON: none"
        hook({"hook_event_name": "Stop", "cwd": str(cwd), "session_id": session,
              "stop_hook_active": True, "last_assistant_message": reply})
    out.append({"type": "result", "total_cost_usd": 0, "num_turns": 1,
                "usage": {"input_tokens": 1000 + len(brief), "output_tokens": 10}})
    for line in out:
        print(json.dumps(line))


main()
