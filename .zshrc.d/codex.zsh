# Add bulk local chat deletion while forwarding other commands to the Codex CLI.
codex() {
    emulate -L zsh

    if [[ "$1" != delete-all ]]; then
        command codex "$@"
        return $?
    fi

    shift
    local -i proceed_on_fail=0 archive=0 failed=0 succeeded=0
    local usage='Usage: codex delete-all [--proceed-on-fail] [--archive]'
    while (( $# )); do
        case "$1" in
            --proceed-on-fail) proceed_on_fail=1 ;;
            --archive) archive=1 ;;
            -h|--help)
                print -r -- "$usage"
                print '  --proceed-on-fail  Continue after failures; return nonzero if any fail.'
                print '  --archive          Archive active sessions instead of deleting chats.'
                return 0
                ;;
            *) print -ru2 -- "$usage"; return 1 ;;
        esac
        shift
    done

    local session_root="${CODEX_HOME:-$HOME/.codex}"
    local session_file session_name session_id confirmation
    local uuid_pattern='^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$'
    local -a session_files
    local -Ua session_ids
    session_files=(
        "$session_root"/sessions/**/rollout-*.jsonl(N.)
    )
    if (( ! archive )); then
        session_files+=("$session_root"/archived_sessions/**/rollout-*.jsonl(N.))
    fi

    # Rollout filenames end in the session UUID.
    for session_file in "${session_files[@]}"; do
        session_name="${session_file:t:r}"
        session_id="${session_name[-36,-1]}"
        if [[ ! "$session_id" =~ "$uuid_pattern" ]]; then
            print -u2 "Cannot identify the session in: $session_file"
            (( failed += 1 ))
            (( proceed_on_fail )) && continue
            return 1
        fi
        session_ids+=("$session_id")
    done

    if (( ${#session_ids} == 0 )); then
        print 'No local Codex chats found.'
        return $(( failed > 0 ))
    fi

    local action=delete past=Deleted
    local -a action_options=(--force)
    if (( archive )); then
        action=archive
        past=Archived
        action_options=()
        print "Archive ${#session_ids} active local Codex chats?"
    else
        print "Permanently delete ${#session_ids} local Codex chats, including archived chats?"
    fi
    read -r "confirmation?Type $action to confirm: " || return 1
    if [[ "$confirmation" != "$action" ]]; then
        print 'Cancelled.'
        return 0
    fi

    for session_id in "${session_ids[@]}"; do
        if command codex "$action" "$session_id" "${action_options[@]}"; then
            (( succeeded += 1 ))
        else
            (( failed += 1 ))
            print -u2 "Could not $action session $session_id."
            (( proceed_on_fail )) && continue
            print -u2 "Stopped after $succeeded successful operations. Earlier changes remain in effect."
            return 1
        fi
    done

    print "$past $succeeded local Codex chats."
    if (( failed )); then
        print -u2 "$failed failures."
        return 1
    fi
    return 0
}
