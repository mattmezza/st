#!/usr/bin/env python3
"""Exercise configuration and terminal replies on an isolated X11 display."""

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
def terminal(binary, env, *args, stderr=None):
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

    print("st configuration and live reload passed")


if __name__ == "__main__":
    if sys.argv[1] == "--bridge":
        bridge(sys.argv[2])
    else:
        with tempfile.TemporaryDirectory() as tmp:
            run(str(Path(sys.argv[1]).resolve()), Path(tmp))
