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
