#!/usr/bin/env bash
set -euo pipefail

python3 - <<'PY'
import html
import json
import subprocess
import time


def pactl(*args):
    return subprocess.check_output(["pactl", *args], text=True).strip()


def notify(message):
    subprocess.run([
        "notify-send", "-a", "Audio switch", "-i", "audio-input-microphone",
        "-h", "string:x-dunst-stack-tag:audio-source", "-t", "3000",
        "Microphone", html.escape(message),
    ], check=False)


# Monitor sources record speaker output rather than a microphone.
sources = [
    source for source in json.loads(pactl("--format=json", "list", "sources"))
    if source.get("monitor_of_sink") in (None, "", 4294967295)
    and not source["name"].endswith(".monitor")
    and (not source.get("ports") or any(
        port.get("availability") != "not available" for port in source["ports"]
    ))
]
if not sources:
    notify("No microphone available")
    raise SystemExit(0)

current = pactl("get-default-source")
position = next((i for i, source in enumerate(sources)
                 if source["name"] == current), -1)
target = sources[(position + 1) % len(sources)]
subprocess.run(["pactl", "set-default-source", target["name"]], check=True)

for _ in range(20):
    if pactl("get-default-source") == target["name"]:
        break
    time.sleep(0.05)
else:
    notify("Could not select " + target["description"])
    raise SystemExit(1)

# An application may close its recording stream while this command runs.
failed = False
for stream in json.loads(pactl("--format=json", "list", "source-outputs")):
    result = subprocess.run([
        "pactl", "move-source-output", str(stream["index"]), target["name"],
    ], check=False)
    failed = failed or result.returncode != 0

message = target["description"]
if target.get("mute"):
    message += " (muted)"
if failed:
    message += " — some recording streams could not be moved"
notify(message)
PY
