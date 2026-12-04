#!/usr/bin/env python3
"""Control SimpleScreenRecorder through its documented stdin commands."""
import configparser
import fcntl
import html
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def prepare_audio():
    """Pin a new video to the current playback device, without changing defaults."""
    def pactl(*args):
        return subprocess.check_output(["pactl", *args], text=True, timeout=5).strip()

    sink = pactl("get-default-sink")
    sources = json.loads(pactl("--format=json", "list", "sources"))
    source = next((item for item in sources if item["name"] == sink + ".monitor"), None)
    if source is None:
        raise RuntimeError("Current playback device has no audio monitor; recording was not started.")
    if source.get("mute"):
        raise RuntimeError("Playback monitor is muted; recording was not started.")

    settings = Path.home() / ".ssr" / "settings.conf"
    config = configparser.ConfigParser(interpolation=None)
    config.read(settings)
    if not config.has_section("input"):
        config.add_section("input")
    config["input"].update(audio_enabled="true", audio_backend="pulseaudio",
                           audio_pulseaudio_source=source["name"], profile="")
    settings.parent.mkdir(parents=True, exist_ok=True)
    temporary = settings.with_suffix(".conf.tmp")
    with temporary.open("w") as output:
        config.write(output, space_around_delimiters=False)
    temporary.replace(settings)
    return source.get("description", source["name"])


def ssr_running():
    return subprocess.run(
        ["pgrep", "-f", r"^(/usr/bin/)?simplescreenrecorder( |$)"],
        stdout=subprocess.DEVNULL,
    ).returncode == 0


def notify(message):
    subprocess.run(["notify-send", "SimpleScreenRecorder", message], check=False)


def status_notification(message):
    # Wait for dismissal, including when the notification daemon queues it.
    # The lock in main prevents a resume while a pause/save popup is visible.
    result = subprocess.run(
        ["notify-send", "--wait", "--transient", "--urgency=normal",
         "--expire-time=1000", "--app-name=SSR recording status",
         "--hint=boolean:suppress-sound:true",
         "--hint=string:x-dunst-stack-tag:ssr-recording",
         "SimpleScreenRecorder", message], check=False,
    )
    if result.returncode != 0:
        raise RuntimeError("Could not confirm notification dismissal; recording was not started.")
    # Allow X11/compositor repaint after the popup closes.
    time.sleep(0.25)


def read_stats(path):
    try:
        return dict(line.split("\t", 1) for line in path.read_text().splitlines() if "\t" in line)
    except FileNotFoundError:
        return {}


def wait_for_state(stats, expected, timeout=5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        current = read_stats(stats)
        if (not current if expected is None else current.get("recording") == expected):
            return True
        time.sleep(0.1)
    return False


def copy_recording(runtime, filename):
    # Stats contain only the basename; SSR logs the exact timestamped path.
    # Match both so a failed recording can never copy an older video instead.
    try:
        lines = (runtime / "log").read_text().splitlines()
        line = next(line for line in reversed(lines)
                    if line.startswith("[PageRecord::StartOutput] Output file: "))
        video = Path(line.split("Output file: ", 1)[1])
        if not video.is_absolute() or video.name != filename or not video.is_file():
            return False
        result = subprocess.run(
            ["xclip", "-selection", "clipboard", "-target", "text/uri-list"],
            input=(video.as_uri() + "\r\n").encode(),
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5,
        )
        return result.returncode == 0
    except (OSError, StopIteration, subprocess.TimeoutExpired):
        return False


def main():
    action = sys.argv[1]
    runtime = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / f"ssr-control-{os.getuid()}"
    runtime.mkdir(mode=0o700, exist_ok=True)
    fifo = runtime / "commands"
    stats = runtime / "stats"
    with (runtime / "lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        audio_description = None
        try:
            fd = os.open(fifo, os.O_WRONLY | os.O_NONBLOCK)
        except OSError:
            fd = None
        # SSR has no stdin command to reload audio settings. Restart only when
        # no video is open; never discard a paused or unsaved recording.
        if fd is not None and action == "toggle" and not read_stats(stats):
            try:
                os.write(fd, b"quit\n")
            finally:
                os.close(fd)
            fd = None
            deadline = time.monotonic() + 5
            while ssr_running():
                if time.monotonic() >= deadline:
                    raise RuntimeError("SSR did not close; recording was not started.")
                time.sleep(0.1)
        if fd is None:
            if action == "save":
                notify("No shortcut-controlled recording is open.")
                return
            if ssr_running():
                if action != "launch":
                    notify("Quit SimpleScreenRecorder from its tray menu, then press Super+F10 to reopen it with shortcut support.")
                return
            audio_description = prepare_audio()
            fifo.unlink(missing_ok=True)
            stats.unlink(missing_ok=True)
            os.mkfifo(fifo, 0o600)
            # Keep stdin open between shortcut presses.
            fd = os.open(fifo, os.O_RDWR)
            with (runtime / "log").open("w") as log:
                options = [] if action == "open" else ["--start-hidden"]
                subprocess.Popen(
                    ["simplescreenrecorder", *options, f"--statsfile={stats}"],
                    stdin=fd, stdout=log, stderr=log, start_new_session=True,
                )
        try:
            if action == "launch":
                return
            if action == "open":
                command = "window-show"
            elif action == "save":
                saved_stats = read_stats(stats)
                if not saved_stats:
                    return
                command = "record-save"
            elif action == "toggle":
                recording = read_stats(stats).get("recording") == "1"
                command = "record-pause" if recording else "record-start"
            else:
                raise ValueError(f"Unknown action: {action}")
            if command == "record-start":
                message = "Recording starts when this message disappears."
                if audio_description:
                    message = "Audio: " + html.escape(audio_description) + "\n" + message
                status_notification(message)
            os.write(fd, (command + "\n").encode())
            if command == "record-pause":
                if wait_for_state(stats, "0"):
                    status_notification("Recording paused.")
            elif command == "record-save":
                if wait_for_state(stats, None, timeout=30):
                    copied = copy_recording(runtime, saved_stats.get("file_name"))
                    status_notification("Recording saved and copied to clipboard." if copied
                                        else "Recording saved, but could not copy it to clipboard.")
            elif command == "record-start":
                wait_for_state(stats, "1")
        finally:
            os.close(fd)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.SubprocessError, ValueError,
            configparser.Error) as error:
        notify("Could not start/control recording: " + html.escape(str(error)))
        sys.exit(1)
