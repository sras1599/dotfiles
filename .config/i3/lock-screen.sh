#!/usr/bin/env bash

i3lock --nofork &
locker_pid=$!
trap 'kill -TERM "$locker_pid" 2>/dev/null; exit 1' TERM INT HUP

# i3lock closes its copy once the screen is locked. The wrapper must release its copy too.
if [[ -n ${XSS_SLEEP_LOCK_FD:-} ]]; then
    exec {XSS_SLEEP_LOCK_FD}<&-
fi

wait "$locker_pid" || exit "$?"

# Let xss-lock accept another lock request while HDMI wakes up.
(
    for attempt in {1..12}; do
        profile=$(autorandr --detected | awk 'NF && $0 != "laptop" { print; exit }')
        if [[ -n $profile ]]; then
            # HDMI can briefly disappear again after its mode is restored.
            guard="${XDG_RUNTIME_DIR:-/run/user/$UID}/autorandr-unlock-${DISPLAY}.lock"
            exec 9>"$guard"
            flock -n 9 || exit 0
            if autorandr --current 9>&- | grep -Fxq -- "$profile" ||
                autorandr --load "$profile" 9>&-; then
                sleep 4
                exec 9>&-
                autorandr --change
                exit $?
            fi
            exec 9>&-
        fi
        if (( attempt < 12 )); then
            sleep 0.25
        fi
    done
) </dev/null &
