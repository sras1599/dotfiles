# Only start the X server automatically on the first TTY, not during SSH or another TTY
# The user may start it manually on other TTYs
# For one, this prevents SSH sessions from being aborted automatically, which happens
# because a console user is not allowed to start an X session
if [[ -z "$DISPLAY" && "$XDG_VTNR" == 1 ]]; then
    exec startx
fi

export EDITOR=nano
