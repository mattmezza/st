# st

My build of the [suckless X11 terminal](https://st.suckless.org/), based on the [graphics-with-patches branch of st-graphics](https://github.com/sergei-grechanik/st-graphics/tree/graphics-with-patches). It was originally maintained in [my dotfiles](https://github.com/mattmezza/dotfiles).

It includes Kitty graphics, scrollback, ligatures, box drawing, wide glyph support, Xresources reloads, synchronized updates, and drag and drop. Patch files are kept in [patches/](patches/).

## Install

The release package includes a statically linked Linux x86_64 executable, terminfo, a man page, and an X11 desktop entry. Run this as your regular user.

```sh
curl -fsSL https://raw.githubusercontent.com/mattmezza/st/main/install.sh | sh
```

Pass a tag with `sh -s -- v0.1.0` to choose a specific release. The installer verifies the archive’s SHA-256 checksum and puts st in `~/.local/bin` and terminfo in `~/.terminfo`. Set `PREFIX`, `XDG_DATA_HOME`, or `TERMINFO` to override the install locations. Add `~/.local/bin` to your `PATH` if needed.

The release runs in an X11 session and uses the system’s fonts. The static Kitty graphics build reads PNG, JPEG, GIF, WebP, and Imlib2’s built-in formats listed in the [build script](tools/build-release.sh), in addition to raw Kitty pixel data.

With my dotfiles, use `./manage.sh install st` from the dotfiles checkout.

## Configure and build

Edit `config.h` for compile-time settings. For fonts and colors at runtime, merge the example Xresources and signal any running st processes.

```sh
xrdb -merge Xresources
pkill -USR1 -x st
```

Use **Alt+=**, **Alt+-**, and **Alt+0** to zoom in, zoom out, and reset zoom.

For a native build, install a C compiler, Make, pkg-config, Xlib, Xft, libXrender, Fontconfig, FreeType, HarfBuzz, Imlib2, and zlib development files. Run `make` and then `sudo make install` to install under `/usr/local`.

## Release

Push the release commit and run this from the checkout with an authenticated GitHub CLI.

```sh
make release name=v0.1.0
```

Publishing the GitHub release starts the [release workflow](.github/workflows/release.yml). It builds the tagged commit in Alpine, checks the ELF for dynamic dependencies, and tests Kitty PNG decoding under Xvfb. The workflow attaches the package, checksum, and a relink archive with the library sources and notices. The installer can download the release after the package and checksum appear.
