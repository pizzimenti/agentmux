from __future__ import annotations

import os
import re
import signal

import pyte
from ptyprocess import PtyProcess

# CSI sequences with private-parameter prefixes (<, =, >, ?) followed by SGR
# final byte 'm'. pyte doesn't understand the private marker and misinterprets
# the numeric params as real SGR codes (e.g. >4;1m → underline+bold).
# Strip these before feeding to pyte; they're protocol negotiation bytes
# (kitty keyboard protocol, etc.) that don't affect screen content.
_PRIVATE_SGR_RE = re.compile(rb"\x1b\[[><=?][^a-zA-Z]*m")


class PtySession:
    """Manages a PTY subprocess with pyte terminal emulation."""

    def __init__(
        self,
        rows: int = 24,
        cols: int = 80,
        cmd: list[str] | None = None,
        env: dict[str, str] | None = None,
        cwd: str | None = None,
    ):
        self.cmd = cmd or ["claude"]
        self.rows = rows
        self.cols = cols
        self.env = env
        self.cwd = cwd
        self.screen = pyte.HistoryScreen(cols, rows, history=5000)
        self.screen.set_mode(pyte.modes.LNM)
        self.stream = pyte.ByteStream(self.screen)
        self.process: PtyProcess | None = None

    def spawn(self) -> None:
        env = self.env if self.env is not None else os.environ.copy()
        env.setdefault("TERM", "xterm-256color")
        self.process = PtyProcess.spawn(
            self.cmd,
            dimensions=(self.rows, self.cols),
            env=env,
            cwd=self.cwd,
        )

    def read(self, size: int = 65536) -> bytes:
        """Read available bytes from the PTY. Blocks until data is available."""
        if self.process is None:
            raise RuntimeError("Process not spawned")
        return self.process.read(size)

    def feed(self, data: bytes) -> None:
        """Feed raw bytes from PTY into the pyte terminal emulator."""
        self.stream.feed(_PRIVATE_SGR_RE.sub(b"", data))

    def write(self, data: bytes) -> None:
        """Write input bytes to the PTY subprocess."""
        if self.process is None:
            raise RuntimeError("Process not spawned")
        self.process.write(data)

    def resize(self, rows: int, cols: int) -> None:
        """Resize the PTY and pyte screen."""
        if rows < 1 or cols < 1:
            return
        self.rows = rows
        self.cols = cols
        self.screen.resize(rows, cols)
        if self.process is not None and self.is_alive():
            self.process.setwinsize(rows, cols)

    def is_alive(self) -> bool:
        if self.process is None:
            return False
        return self.process.isalive()

    def kill(self) -> None:
        if self.process is not None and self.is_alive():
            self.process.kill(signal.SIGTERM)

    @property
    def fd(self) -> int:
        if self.process is None:
            raise RuntimeError("Process not spawned")
        return self.process.fd
