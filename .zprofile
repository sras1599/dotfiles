# Only start the X server automatically on the first TTY, not during SSH or another TTY
# The user may start it manually on other TTYs
if [ -z "$DISPLAY" && "$XDG_VTNR" == 1 ]; then
    exec startx
fi

export EDITOR=nano
