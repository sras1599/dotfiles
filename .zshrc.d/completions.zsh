# Loaded after Oh My Zsh initializes completion. Generate CLI completions lazily
# so they track the installed version without slowing every shell startup.
_codex_local() {
    if [[ "${words[2]}" == delete-all ]] && (( CURRENT > 2 )); then
        _arguments \
            '--proceed-on-fail[Continue processing sessions after a failure]' \
            '--archive[Archive active sessions instead of deleting chats]' \
            '(-h --help)'{-h,--help}'[Show bulk cleanup usage]'
        return
    fi

    if (( ! $+functions[_codex_cli] )); then
        local completion_script
        completion_script=$(command codex completion zsh 2>/dev/null) || return
        eval "$completion_script"
        functions[_codex_cli]=${functions[_codex]}
        functions[_codex_cli_commands]=${functions[_codex_commands]}
        _codex_commands() {
            local ret=1
            local -a bulk_commands=('delete-all:Delete or archive all local sessions')
            _describe -t commands 'local Codex commands' bulk_commands && ret=0
            _codex_cli_commands "$@" && ret=0
            return $ret
        }
        compdef _codex_local codex
    fi
    _codex_cli "$@"
}

if (( $+functions[compdef] )); then
    compdef _codex_local codex
fi
