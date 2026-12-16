#!/usr/bin/env python3
"""Exercise configuration and terminal replies on an isolated X11 display."""

import ctypes
import os
import re
import select
import signal
import socket
import subprocess
import sys
import tempfile
import time
import tty
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def terminal(binary, env, *args, stderr=None, cwd=None):
    # Bridge a socket to the shell's PTY. Connecting also signals that termios is ready.
    with tempfile.TemporaryDirectory() as tmp, socket.socket(socket.AF_UNIX) as listener:
        address = str(Path(tmp) / "terminal")
        listener.bind(address)
        listener.listen()
        listener.settimeout(8)
        proc = subprocess.Popen(
            [binary, *args, "-e", sys.executable, str(Path(__file__).resolve()), "--bridge", address],
            env=env,
            stderr=stderr,
            cwd=cwd,
        )
        try:
            conn, _ = listener.accept()
            with conn:
                yield proc, conn
        finally:
            proc.terminate()
            proc.wait(timeout=5)


def bridge(address):
    tty.setraw(0)
    with socket.socket(socket.AF_UNIX) as conn:
        conn.connect(address)
        while True:
            ready, _, _ = select.select([0, conn], [], [])
            if 0 in ready:
                data = os.read(0, 4096)
                if not data:
                    break
                conn.sendall(data)
            if conn in ready:
                data = conn.recv(4096)
                if not data:
                    break
                sys.stdout.buffer.write(data)
                sys.stdout.buffer.flush()


def exchange(conn, query, pattern):
    conn.sendall(query)
    deadline = time.monotonic() + 3
    reply = b""
    while time.monotonic() < deadline:
        ready, _, _ = select.select([conn], [], [], max(0, deadline - time.monotonic()))
        if not ready:
            break
        data = conn.recv(4096)
        if not data:
            break
        reply += data
        if re.fullmatch(pattern, reply):
            return reply
    raise AssertionError(f"Unexpected terminal response to {query!r}: {reply!r}")


def color(conn, index=None, *, osc=11):
    ident = str(osc).encode() if index is None else f"4;{index}".encode()
    query = b"\x1b]" + ident + b";?\x07"
    pattern = b"\x1b\\]" + ident + b";rgb:([a-f0-9]{4}/){2}[a-f0-9]{4}\x07"
    return exchange(conn, query, pattern).split(b"rgb:")[1][:-1]


def rgb(hex_color):
    return "/".join(hex_color[i:i+2] * 2 for i in (0, 2, 4)).encode()


def dimensions(conn, operation):
    code = {16: 6, 18: 8}[operation]
    result = exchange(conn, f"\x1b[{operation}t".encode(), rb"\x1b\[" + str(code).encode() + rb";\d+;\d+t")
    return tuple(int(part) for part in result[4:-1].split(b";"))


def wait_until(test):
    deadline = time.monotonic() + 4
    while not test():
        if time.monotonic() >= deadline:
            raise AssertionError("Configuration did not take effect")
        time.sleep(0.05)


def write_resources(values):
    subprocess.run(["xrdb", "-nocpp", "-load"], input=values.encode(), check=True)


def terminal_window(proc):
    return subprocess.check_output(
        ["xdotool", "search", "--sync", "--onlyvisible", "--pid", str(proc.pid)],
        text=True, timeout=5,
    ).strip()


def key_window(proc, key):
    subprocess.run(["xdotool", "windowfocus", "--sync", terminal_window(proc), "key", key], check=True)


def run_dpi(binary, env, cfg):
    cfg.write_text("")
    write_resources("Xft.dpi: 96\n")
    with terminal(binary, env) as (proc, conn):
        normal = dimensions(conn, 16)
        conn.sendall(b"\x1b]11;#123456\x07")
        assert color(conn) == rgb("123456")

        write_resources("Xft.dpi: 144.5\n")
        wait_until(lambda: dimensions(conn, 16)[0] > normal[0])
        scaled = dimensions(conn, 16)
        assert scaled[1] > normal[1]
        assert color(conn) == rgb("123456")
        with terminal(binary, env) as (_, fresh):
            assert dimensions(fresh, 16) == scaled

        key_window(proc, "alt+equal")
        wait_until(lambda: dimensions(conn, 16)[0] > scaled[0])
        write_resources("Xft.dpi: 384\n")
        with terminal(binary, env) as (_, fresh):
            high_dpi = dimensions(fresh, 16)
        assert high_dpi[0] >= 3 * normal[0] and high_dpi[1] >= 3 * normal[1]
        wait_until(lambda: dimensions(conn, 16)[0] > high_dpi[0])
        key_window(proc, "alt+0")
        wait_until(lambda: dimensions(conn, 16) == high_dpi)

        write_resources("Xft.dpi: 96\n")
        wait_until(lambda: dimensions(conn, 16) == normal)
        write_resources("")
        with terminal(binary, env) as (_, fresh):
            screen_dpi = dimensions(fresh, 16)
        wait_until(lambda: dimensions(conn, 16) == screen_dpi)
        for invalid in ("nan", "192dpi", "-192", "1e9"):
            write_resources(f"Xft.dpi: {invalid}\n")
            with terminal(binary, env) as (_, fresh):
                assert dimensions(fresh, 16) == screen_dpi

    write_resources("Xft.dpi: 144\nst.font: monospace:pixelsize=16\n")
    with terminal(binary, env) as (_, conn):
        resource_font = dimensions(conn, 16)
    cfg.write_text("[theme]\nfont=monospace:size=12\n")
    with terminal(binary, env) as (_, points):
        assert dimensions(points, 16) == resource_font
        with terminal(binary, env, "-f", "monospace:pixelsize=24:dpi=96") as (_, fixed):
            assert dimensions(fixed, 16) == resource_font
            write_resources("Xft.dpi: 192\n")
            wait_until(lambda: dimensions(points, 16)[0] > resource_font[0])
            assert dimensions(fixed, 16) == resource_font
    write_resources("")


def run_clipboard(binary, env):
    x11 = ctypes.CDLL("libX11.so.6")
    display, xid, integer = ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int
    for name, result, args in (
        ("XOpenDisplay", display, [ctypes.c_char_p]),
        ("XDefaultRootWindow", xid, [display]),
        ("XCreateSimpleWindow", xid, [display, xid, integer, integer, ctypes.c_uint,
                                      ctypes.c_uint, ctypes.c_uint, xid, xid]),
        ("XInternAtom", xid, [display, ctypes.c_char_p, integer]),
        ("XConvertSelection", integer, [display, xid, xid, xid, xid, xid]),
        ("XDestroyWindow", integer, [display, xid]),
        ("XSync", integer, [display, integer]),
        ("XCloseDisplay", integer, [display]),
    ):
        function = getattr(x11, name)
        function.restype, function.argtypes = result, args

    with terminal(binary, env) as (proc, conn):
        exchange(conn, b"\x1b]52;c;dG11eCBjbGlwYm9hcmQ=\x07\x1b[6n", rb"\x1b\[1;1R")
        dpy = x11.XOpenDisplay(None)
        assert dpy
        root = x11.XDefaultRootWindow(dpy)
        requestor = x11.XCreateSimpleWindow(dpy, root, 0, 0, 1, 1, 0, 0, 0)
        clipboard = x11.XInternAtom(dpy, b"CLIPBOARD", 0)
        targets = x11.XInternAtom(dpy, b"TARGETS", 0)
        # A clipboard manager can cancel a queued request when ownership changes.
        proc.send_signal(signal.SIGSTOP)
        try:
            os.waitpid(proc.pid, os.WUNTRACED)
            x11.XConvertSelection(dpy, clipboard, targets, clipboard, requestor, 0)
            x11.XDestroyWindow(dpy, requestor)
            x11.XSync(dpy, 0)
        finally:
            x11.XCloseDisplay(dpy)
            proc.send_signal(signal.SIGCONT)
        key_window(proc, "ctrl+shift+v")
        exchange(conn, b"", b"tmux clipboard")


def run_quit(binary, env, cfg):
    cfg.write_text("")
    with terminal(binary, env) as (proc, _):
        key_window(proc, "ctrl+w")
        assert proc.wait(timeout=3) == 0

    with terminal(binary, env) as (proc, conn):
        cfg.write_text("[terminal]\nquit-on-ctrl-w=false\n[theme]\nbackground=#664422\n")
        wait_until(lambda: color(conn) == rgb("664422"))
        key_window(proc, "ctrl+w")
        exchange(conn, b"", b"\x17")


def run_links(binary, env, workspace, cfg):
    log = workspace / "link-actions"
    env = dict(env, ST_LINK_LOG=str(log))
    notes = workspace / "notes.TXT"
    with_space = workspace / "work notes.txt"
    archive = workspace / "archive.tar.gz"
    disabled = workspace / "disabled.pdf"
    for file in (notes, with_space, archive, disabled):
        file.touch()

    def action(gesture, name):
        return f'{gesture}=printf \'%s\\t%s\\n\' {name} "$1" >> "$ST_LINK_LOG"\n'

    settings = (
        "[window]\npadding=2\n[mouse]\ndouble-click-ms=1\ntriple-click-ms=1\n"
        "[links]\n" + action("click", "fallback") + action("alt-click", "alternate") +
        "[links.web]\n" + action("click", "personal") + action("alt-click", "work") +
        "[links.file]\n" + action("click", "desktop") +
        "[links.file.txt]\n" + action("click", "editor") +
        "[links.file.gz]\n" + action("click", "gzip") + action("alt-click", "unpack") +
        "[links.file.tar.gz]\n" + action("click", "archive") +
        "[links.file.pdf]\nclick=\n"
    )
    cfg.write_text(settings)
    expected = []

    def actions():
        return log.read_text().splitlines() if log.exists() else []

    with tempfile.TemporaryFile() as errors, terminal(binary, env, stderr=errors, cwd=workspace) as (proc, conn):
        wid = terminal_window(proc)
        height, width = dimensions(conn, 16)

        def point(row, col):
            return ["mousemove", "--window", wid, str(2 + col * width + width // 2),
                    str(2 + row * height + height // 2)]

        def click(row, col, modifier=None):
            keys = ["keydown", modifier] if modifier else []
            up = ["keyup", modifier] if modifier else []
            subprocess.run(["xdotool", *point(row, col), *keys, "click", "1", *up], check=True)

        def opened(handler, target):
            expected.append(f"{handler}\t{target}")
            wait_until(lambda: len(actions()) >= len(expected))
            assert actions() == expected, actions()

        def screen(lines):
            exchange(conn, b"\x1b[2J\x1b[H" + lines + b"\x1b[H\x1b[6n", rb"\x1b\[1;1R")

        url = "https://example.test/a(b)?p=one;two&raw=$HOME"
        label = b"\x1b]8;id=test;" + url.encode() + b"\x1b\\" + "日本語".encode() + b"\x1b]8;;\x07"
        screen(b"(" + url.encode() + b").\r\n" + label + b"\r\nnotes.TXT\r\n" +
               with_space.as_uri().encode() + b"\r\n" + archive.name.encode() + b"\r\n" +
               disabled.name.encode() + b"\r\nmissing.txt\r\n" +
               b"file://remote.invalid" + notes.as_posix().encode() + b"\r\n" +
               b"file:///tmp/invalid%00.txt\r\n" + b"notes.TXT\r\n")
        click(0, 5)
        opened("personal", url)
        click(1, 1, "Alt_L")
        opened("work", url)
        click(2, 2)
        opened("editor", notes)
        click(3, 6)
        opened("editor", with_space)
        click(4, 2)
        opened("archive", archive)
        click(4, 2, "Alt_L")
        opened("unpack", archive)
        for row in range(5, 9):
            click(row, 2)
        subprocess.run(["xdotool", *point(0, 5), "mousedown", "1", *point(0, 20),
                        *point(0, 5), "mouseup", "1"], check=True)
        # Clicks on links are local under mouse reporting. Drags and ordinary clicks are reported.
        conn.sendall(b"\x1b[?1002h\x1b[?1006h")
        assert dimensions(conn, 16) == (height, width)
        click(0, 5)
        opened("personal", url)
        click(1, 1, "Alt_L")
        opened("work", url)
        click(0, 5, "Shift_L")
        opened("personal", url)
        click(5, 2)
        exchange(conn, b"", re.escape(b"\x1b[<0;3;6M\x1b[<0;3;6m"))
        click(6, 2)
        exchange(conn, b"", re.escape(b"\x1b[<0;3;7M\x1b[<0;3;7m"))
        click(3, 6)
        opened("editor", with_space)
        subprocess.run(["xdotool", *point(0, 5), "mousedown", "1", *point(0, 20),
                        "mouseup", "1"], check=True)
        exchange(conn, b"", re.escape(b"\x1b[<0;6;1M\x1b[<32;21;1M\x1b[<0;21;1m"))
        conn.sendall(b"\x1b[?1002l\x1b[?1006l")

        wrapped = "https://example.test/" + "abc" * 25
        screen(wrapped.encode())
        click(1, 2)
        opened("personal", wrapped)
        replacement = settings.replace(action("click", "personal"), action("click", "reloaded"))
        swap = cfg.with_suffix(".tmp")
        swap.write_text(replacement + "[links.foo]\nclick=invalid\n")
        swap.replace(cfg)
        time.sleep(0.65)
        click(1, 2)
        opened("personal", wrapped)
        swap.write_text(replacement + "[theme]\nbackground=#443322\n")
        swap.replace(cfg)
        wait_until(lambda: color(conn) == rgb("443322"))
        click(1, 2)
        opened("reloaded", wrapped)
        # Erasing linked cells must drop the OSC 8 target along with the text.
        screen(label + b"\x1b[H\x1b[2Kplain text")
        click(0, 1)
        time.sleep(0.1)
        assert actions() == expected
        assert proc.poll() is None
        errors.seek(0)
        assert b"unknown str" not in errors.read()


def run(binary, workspace):
    home = workspace / "home"
    home.mkdir()
    configroot = workspace / "xdg"
    env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(configroot))
    cfg = configroot / "st/config.ini"
    baseline = "st.background: #112233\nmwm.normbg: #302010\n"
    write_resources(baseline)

    with tempfile.TemporaryFile() as log, terminal(binary, env, stderr=log) as (_, conn):
        # A capability probe can be the very first control string Neovim sends.
        exchange(conn, b"\x1bP+q4D73\x1b\\\x1b[6n", rb"\x1b\[1;1R")
        probes = b"".join(f"\x1b[?{mode}$p".encode() for mode in (69, 2026, 2027, 2031, 2048))
        probes += b"\x1b[?u\x1b[>4;2m\x1b[>4;0m"
        probes += b"\x1b[?2031h\x1b[?996n\x1b[>c\x1b[?2031l"
        exchange(conn, probes + b"\x1b[6n", rb"\x1b\[1;1R")

        cursor = color(conn, osc=12)
        conn.sendall(b"\x1b]12;#123456\x1b\\")
        assert color(conn, osc=12) == rgb("123456")
        conn.sendall(b"\x1b]112\x1b\\")
        assert color(conn, osc=12) == cursor

        progress = b"\x1b]9;4;1;50\x07\x1b]9;4;0;0\x1b\\"
        exchange(conn, progress + b"\x1b[6n", rb"\x1b\[1;1R")
        log.seek(0)
        assert log.read() == b"", "Neovim or tmux control sequences produced diagnostics"

        exchange(conn, b"\x1b]9;Notification\x1b\\\x1b[6n", rb"\x1b\[1;1R")
        log.seek(0)
        assert b"erresc: unknown str" in log.read()

    result = subprocess.run([binary, "-e", "true"], env=env, capture_output=True, timeout=5)
    assert result.returncode == 0 and not result.stderr, result
    # A PTY hangup can arrive before the child has an exit status to report.
    close_before_exit = (
        "import os, signal, time; signal.signal(signal.SIGHUP, signal.SIG_IGN); "
        "os.closerange(0, 3); time.sleep(0.1); os._exit(7)"
    )
    result = subprocess.run(
        [binary, "-e", sys.executable, "-c", close_before_exit], env=env, capture_output=True, timeout=5
    )
    assert result.returncode == 1 and result.stderr == b"child exited with status 7\n", result

    with terminal(binary, env) as (proc, conn):
        # The Sync terminfo capability uses complete DCS strings.
        exchange(conn, b"\x1bP=1s\x1b\\X\x1bP=2s\x1b\\\x1b[6n", rb"\x1b\[1;2R")
        assert color(conn) == rgb("112233")
        assert dimensions(conn, 18) == (24, 80)
        initial_cells = dimensions(conn, 16)

        # The application directory and config may first appear while st is idle.
        cfg.parent.mkdir(parents=True)
        cfg.write_text(
            "[theme]\nbackground=#224466\nfont=monospace:pixelsize=22\n"
            "[window]\nrows=20\ncolumns=72\npadding=12\n"
        )
        time.sleep(0.7)
        assert color(conn) == rgb("224466")
        new_cells = dimensions(conn, 16)
        assert new_cells[0] > initial_cells[0]

        # Fill history with wide glyphs and keep an alternate screen active across reloads.
        conn.sendall(("┌───┐ wide: 日本語\r\n" * 280).encode() + b"\x1b[?1049h")
        swap = cfg.with_suffix(".tmp")
        swap.write_text("[theme]\nbackground=#884422\ncolor42=#102030\nfont=monospace:pixelsize=18\n")
        swap.replace(cfg)
        wait_until(lambda: color(conn) == rgb("884422"))
        cells = dimensions(conn, 16)
        assert cells[0] < new_cells[0]
        assert color(conn, 42) == rgb("102030")
        conn.sendall(b"\x1b[?1049l")

        # Reject the entire update, including a valid font and palette entry.
        cfg.write_text("[theme]\nbackground=#665544\nforeground=bogus-color\nfont=monospace:pixelsize=29\n")
        time.sleep(0.7)
        assert color(conn) == rgb("884422")
        assert dimensions(conn, 16) == cells

        cfg.write_text("[theme]\nbackground=#665544\n[window]\npadding=bad\n")
        time.sleep(0.7)
        assert color(conn) == rgb("884422")
        assert dimensions(conn, 16) == cells

        cfg.unlink()
        wait_until(lambda: color(conn) == rgb("112233"))
        assert dimensions(conn, 16) == initial_cells

        write_resources("mwm.normbg: #453321\n")
        proc.send_signal(signal.SIGUSR1)
        wait_until(lambda: color(conn) == rgb("453321"))
        assert proc.poll() is None

    # A stowed symlink works at startup and when the target is saved in place.
    target = workspace / "dotfiles.ini"
    target.write_text("[theme]\nfont=monospace:pixelsize=30\n[window]\nrows=20\ncolumns=72\n")
    cfg.symlink_to(target)
    with terminal(binary, env, "-f", "monospace:pixelsize=13") as (_, conn):
        assert dimensions(conn, 18) == (20, 72)
        cells = dimensions(conn, 16)
        target.write_text("[theme]\nbackground=#887766\nfont=monospace:pixelsize=26\n")
        wait_until(lambda: color(conn) == rgb("887766"))
        assert dimensions(conn, 16) == cells

    # A relative XDG_CONFIG_HOME is ignored. -g overrides the startup grid.
    fallback = home / ".config/st/config.ini"
    fallback.parent.mkdir(parents=True)
    fallback.write_text("[theme]\nbackground=#998877\n[window]\nrows=22\ncolumns=75\n")
    env["XDG_CONFIG_HOME"] = "relative"
    with terminal(binary, env, "-g", "64x18") as (_, conn):
        assert color(conn) == rgb("998877")
        assert dimensions(conn, 18) == (18, 64)

    env["XDG_CONFIG_HOME"] = str(configroot)
    run_dpi(binary, env, target)
    run_links(binary, env, workspace, target)
    run_quit(binary, env, target)
    run_clipboard(binary, env)
    print("st configuration, live reload, DPI, link actions, and clipboard passed")


if __name__ == "__main__":
    if sys.argv[1] == "--bridge":
        bridge(sys.argv[2])
    else:
        with tempfile.TemporaryDirectory() as tmp:
            run(str(Path(sys.argv[1]).resolve()), Path(tmp))
