#!/bin/sh
# Run with Xvfb, xauth, ncurses tools, and an installed monospace font.
set -eu

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
tar -xzf "$1" -C "$work"
infocmp -A "$work/terminfo" st-256color >/dev/null

# Ask st to decode a 1×1 PNG via the Kitty graphics protocol.
png=iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4oCAEAAMmASPHYeXuAAAAAElFTkSuQmCC
printf '\033_Gi=7;OK\033\\' > "$work/expected"
timeout 20s xvfb-run -a "$work/bin/st" -f 'monospace:pixelsize=14' -e sh -ec '
    stty raw -echo
    printf "\033_Ga=q,i=7,f=100;%s\033\\\\" "$1"
    dd bs=1 count=11 of="$2" 2>/dev/null
' sh "$png" "$work/reply"
cmp "$work/expected" "$work/reply"
