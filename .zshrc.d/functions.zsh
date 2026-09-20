wd() {
    local root

    if (( $# )); then
        root="$HOME/code/projects/word-dash/worktrees/$1"
    else
        root="$(git rev-parse --show-toplevel 2>/dev/null)" || {
            print -u2 "wd: not inside a Git worktree"
            return 1
        }
    fi

    if [[ ! -d "$root" ]]; then
        print -u2 "wd: worktree does not exist: $root"
        return 1
    fi

    tmuxinator start word-dash "root=${root:A}"
}

nosleep() {
  emulate -L zsh
  setopt localtraps

  local timeout cycle exit_code
  read -r timeout cycle < <(
    xset q | awk '/timeout:/ { print $2, $4; exit }'
  )

  if [[ -z $timeout || -z $cycle ]]; then
    print -u2 'nosleep: could not read the X11 screen-saver settings'
    return 1
  fi

  trap "xset s $timeout $cycle" EXIT HUP INT TERM
  xset s off || return

  systemd-inhibit \
    --what=idle:sleep \
    --who=nosleep \
    --why="Keep the system and X11 session awake" \
    sleep infinity
  exit_code=$?

  trap - EXIT HUP INT TERM
  xset s "$timeout" "$cycle"
  return $exit_code
}
