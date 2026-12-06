#!/usr/bin/env python3

import json
import os
import re
import subprocess


EXTERNAL_PREFIXES = ("alsa_output.usb-", "bluez_output.")
SPEAKERS = "alsa_output.pci-0000_04_00.6.HiFi__Speaker__sink"
SINK_EVENT = re.compile(r"^Event '(?:new|remove)' on sink #\d+$")
ENV = dict(os.environ, LC_ALL="C")


def pactl(*args):
    return subprocess.run(
        ["pactl", *args], env=ENV, text=True, stdout=subprocess.PIPE,
        check=True, timeout=5,
    ).stdout.strip()


def select_output(target):
    if pactl("get-default-sink") != target["name"]:
        pactl("set-default-sink", target["name"])
    for stream in json.loads(pactl("--format=json", "list", "sink-inputs")):
        if stream["sink"] == target["index"]:
            continue
        try:
            pactl("move-sink-input", str(stream["index"]), target["name"])
        except subprocess.CalledProcessError:
            # A playback stream can end between the list and move commands.
            continue
    print(f"Selected {target['description']}", flush=True)


def update_outputs(previous):
    sinks = {
        sink["name"]: sink
        for sink in json.loads(pactl("--format=json", "list", "sinks"))
    }
    external = {
        name: sink for name, sink in sinks.items() if name.startswith(EXTERNAL_PREFIXES)
    }
    previous_names = set(previous)
    if external.keys() == previous_names:
        return previous

    connected = [name for name in previous if name in external]
    connected.extend(sorted(external.keys() - previous_names, key=lambda name: external[name]["index"]))
    target = external[connected[-1]] if connected else sinks.get(SPEAKERS)
    if target is not None:
        select_output(target)
    return connected


def main():
    with subprocess.Popen(
        ["stdbuf", "-oL", "pactl", "subscribe"], env=ENV, text=True,
        stdout=subprocess.PIPE,
    ) as events:
        try:
            connected = update_outputs([])
            for event in events.stdout:
                if SINK_EVENT.fullmatch(event.rstrip()):
                    connected = update_outputs(connected)
        finally:
            events.terminate()
    raise SystemExit("Audio event connection closed")


if __name__ == "__main__":
    main()
