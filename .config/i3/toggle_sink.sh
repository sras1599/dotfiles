#! /usr/bin/env bash

set -eu

# Get the ID for the current DEFAULT_SINK
defaultSink=$(pactl info | grep "Default Sink: " | awk '{ print $3 }')

# Query sinks, skipping outputs whose ports are all disconnected.
availableSinks=$(pactl --format=json list sinks | python3 -c '
import json, sys
for sink in json.load(sys.stdin):
    ports = sink.get("ports", [])
    if not ports or any(p.get("availability") != "not available" for p in ports):
        print(sink["index"], sink["name"])
')
[ -n "$availableSinks" ] || exit 0
sinks=()
defaultPos=-1
i=0
while read line; do
    index=$(echo $line | awk '{ print $1 }')
    sinks[${#sinks[@]}]=$index

    # Find the current DEFAULT_SINK
    if [ "$(awk '{print $2}' <<< "$line")" = "$defaultSink" ]; then
        defaultIndex=$index
        defaultPos=$i
    fi

    i=$(( $i + 1 ))
done <<< "$availableSinks"

# Compute the ID of the new DEFAULT_SINK
newDefaultPos=$(( ($defaultPos + 1) % ${#sinks[@]} ))
newDefaultSink=${sinks[$newDefaultPos]}

# Update the DEFAULT_SINK
pactl set-default-sink "$newDefaultSink"

# Move all current playing streams to the new DEFAULT_SINK
while read stream; do
    # Check whether there is a stream playing in the first place
    if [ -z "$stream" ]; then
        break
    fi

    streamId=$(echo $stream | awk '{ print $1 }')
    pactl move-sink-input "$streamId" "$newDefaultSink"
done <<< "$(pactl list short sink-inputs)"

# Read back the selected output so the notification reflects the actual device.
python3 - <<'PY'
import html
import json
import subprocess
import time

time.sleep(0.1)
name = subprocess.check_output(["pactl", "get-default-sink"], text=True).strip()
sinks = json.loads(subprocess.check_output(
    ["pactl", "--format=json", "list", "sinks"], text=True))
sink = next((sink for sink in sinks if sink["name"] == name), None)
message = sink["description"] if sink else name
if sink and sink.get("mute"):
    message += " (muted)"
subprocess.run([
    "notify-send", "-a", "Audio switch", "-i", "audio-speakers",
    "-h", "string:x-dunst-stack-tag:audio-sink", "-t", "3000",
    "Audio output", html.escape(message),
], check=False)
PY
