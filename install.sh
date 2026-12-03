#!/bin/sh
set -eu

repo=https://github.com/mattmezza/st/releases
asset=st-linux-x86_64.tar.gz

die() {
    printf 'st: %s\n' "$*" >&2
    exit 1
}

download() {
    curl -fsSL --retry 3 --proto '=https' --proto-redir '=https' "$@"
}

is_tag() {
    [ -n "$1" ] &&
        [ "$(printf '%s\n' "$1" | LC_ALL=C grep -Ex 'v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)')" = "$1" ]
}

[ "$#" -le 1 ] || die 'Usage: install.sh [vX.Y.Z]'
case ${1:-} in
    -h|--help)
        printf '%s\n' 'Usage: install.sh [vX.Y.Z]' \
            'Defaults to the latest release and installs to ~/.local.' \
            'Use PREFIX, XDG_DATA_HOME, and TERMINFO to override destinations.'
        exit 0
        ;;
esac
[ "$(uname -s)/$(uname -m)" = Linux/x86_64 ] || die 'The release supports Linux x86_64.'

tag=${1:-}
if [ -z "$tag" ]; then
    latest=$(download -o /dev/null -w '%{url_effective}' "$repo/latest")
    tag=${latest#"$repo/tag/"}
fi
is_tag "$tag" || die 'Expected a release tag in the form vX.Y.Z.'

prefix=${PREFIX:-"$HOME/.local"}
data_home=${XDG_DATA_HOME:-"$prefix/share"}
terminfo=${TERMINFO:-"$HOME/.terminfo"}
for directory in "$prefix" "$data_home" "$terminfo"; do
    case $directory in /*) ;; *) die "Use an absolute path for $directory." ;; esac
done

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
trap 'exit 1' HUP INT TERM
download -o "$work/$asset.sha256" "$repo/download/$tag/$asset.sha256" ||
    die "Could not download the checksum for $tag."
download -o "$work/$asset" "$repo/download/$tag/$asset" ||
    die "Could not download the package for $tag."

cd "$work"
# Validate the checksum against only the expected archive.
checksum=$(awk -v asset="$asset" '$2 == asset {print $1}' "$asset.sha256")
[ "${#checksum}" -eq 64 ] || die 'Invalid release checksum.'
printf '%s  %s\n' "$checksum" "$asset" | sha256sum -c -
mkdir unpack
tar -xzf "$asset" -C unpack

install -d "$prefix/bin" "$data_home/applications" "$prefix/share/man/man1" "$terminfo"
install -m 755 unpack/bin/st "$prefix/bin/st"
install -m 644 unpack/share/applications/st.desktop "$data_home/applications/st.desktop"
install -m 644 unpack/share/man/man1/st.1 "$prefix/share/man/man1/st.1"
if [ -f unpack/share/st/config.ini ]; then
    install -d "$data_home/st"
    install -m 644 unpack/share/st/config.ini "$data_home/st/config.ini"
fi
for entry in unpack/terminfo/*/*; do
    relative=${entry#unpack/terminfo/}
    install -d "$terminfo/${relative%/*}"
    install -m 644 "$entry" "$terminfo/$relative"
done
printf 'Installed st %s to %s/bin/st\n' "$tag" "$prefix"
