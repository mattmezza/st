# st

My build of the [suckless X11 terminal](https://st.suckless.org/) with Kitty
graphics, scrollback, HarfBuzz ligatures, and a live-reloading INI. It was
originally part of my [dotfiles](https://github.com/mattmezza/dotfiles).

![st showing a live terminal session with INI settings, a rendered Kitty image, and its ANSI palette](media/terminal.png)

## Install

Install or upgrade the static Linux x86-64 release as your regular user.

```sh
curl -fsSL https://raw.githubusercontent.com/mattmezza/st/main/install.sh | sh
```

The installer verifies the SHA-256 checksum and installs under `~/.local`, with
terminfo under `~/.terminfo`. Run it again to upgrade, or pass a version with
`sh -s -- v0.1.0`. Use `PREFIX`, `XDG_DATA_HOME`, or `TERMINFO` to override
the install locations. Add the installation's `bin` directory to your PATH.
st needs an X11 display and uses installed fonts.

For a source build, install a C compiler, Make, pkg-config, and the development
packages for Xlib, Xft, Xrender, Fontconfig, FreeType, HarfBuzz, Imlib2, and zlib.

```sh
make
make install PREFIX="$HOME/.local"
```

st uses `TERM=st-256color`. For a remote host that lacks the entry, copy
[st.info](st.info) there and run `tic -x st.info`.

## Configure

st reads `${XDG_CONFIG_HOME:-$HOME/.config}/st/config.ini`. Copy
[config.ini](config.ini) from this checkout and uncomment the values you want
to set. New release packages also include the reference at `share/st/config.ini`
under the install prefix or under `$XDG_DATA_HOME/st` when that variable is set.

```sh
config_dir="${XDG_CONFIG_HOME:-$HOME/.config}/st"
mkdir -p "$config_dir"
cp -n config.ini "$config_dir/config.ini"
```

```ini
[theme]
font=Geist Mono:pixelsize=15
background=#181214
foreground=#fafafe

[window]
padding=12
```

Open windows pick up changes to appearance, selection, and timing within about
half a second. This works with editor saves that replace the file and with
symlinked dotfiles. A bad edit leaves the active settings in use and reports an
error on stderr. Removing the INI restores the fallback settings. The initial
grid, shell, TERM, alternate-screen policy, tab stops, box-drawing switches, and
graphics cache settings apply when you open a new window.

st starts with the built-in palette, picks up the [mwm](https://github.com/mattmezza/mwm)
normal foreground and background, then applies `st.*` and wildcard Xresources.
Explicit INI values override those settings. `-f`, `-g`, and `-a` take
precedence. A font passed with `-f` stays in effect on reload. If you still
update your colors through `xrdb`, send SIGUSR1 to refresh the Xresources in
running windows.

```sh
xrdb -merge ~/.Xresources
pkill -USR1 -x st
```

| Action | Default shortcut |
| --- | --- |
| Zoom in, zoom out, reset | **Alt+=**, **Alt+-**, **Alt+0** |
| Scroll history | **Shift+Page Up/Down**, mouse wheel on the primary screen |
| Copy or paste the clipboard | **Ctrl+Shift+C/V** |
| Paste the primary selection | **Shift+Insert**, **Ctrl+Shift+Y**, or middle click |

The keyboard and mouse bindings are in [keymap.h](keymap.h). The Kitty graphics
build handles raw pixels and formats including PNG, JPEG, GIF, and WebP. Try
`sh icat-mini.sh image.png` inside st.

## Desktop integration

The desktop entry lets [Launch](https://github.com/mattmezza/launch) find st.
[Dirlane](https://github.com/mattmezza/dirlane) can drop file paths into an open
terminal over XDND. st shares the XDG config layout and Xresources palette used
by [Undocked](https://github.com/mattmezza/undocked),
[Desktop](https://github.com/mattmezza/desktop), and
[Sound](https://github.com/mattmezza/sound).

## Patches and maintenance

See the [patch inventory](PATCHES.md) for the status of all 16 bundled diffs and
the inherited graphics changes. See [LICENSE](LICENSE) for credits and terms.

Run `make check` with Python 3, Xvfb, xauth, xrdb, and an installed monospace font.
The checks exercise live reload, rollback, option precedence, and Xresources
fallback in a running terminal. They also cover the capability query that
could crash st when Neovim first opened with `TERM=st-256color`.

Push the release commit and run the following with an authenticated GitHub CLI.

```sh
make release name=v0.1.1
```

Publishing the release starts the [release workflow](.github/workflows/release.yml).
It builds the tagged commit in Alpine, verifies static linking, and tests Kitty
PNG decoding and live configuration under Xvfb. It then attaches the package,
checksum, and relink archive.
