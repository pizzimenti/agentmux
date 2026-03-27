from __future__ import annotations

import asyncio
from functools import lru_cache

from rich.style import Style
from rich.text import Text
from textual import work
from textual.events import Key, Resize
from textual.message import Message
from textual.reactive import reactive
from textual.strip import Strip
from textual.widget import Widget

from agentmux.key_map import key_to_bytes
from agentmux.pty_session import PtySession

# pyte color names to Rich color names
PYTE_COLORS: dict[str, str] = {
    "black": "black",
    "red": "red",
    "green": "green",
    "brown": "yellow",
    "blue": "blue",
    "magenta": "magenta",
    "cyan": "cyan",
    "white": "white",
    "default": "default",
    # Bright variants
    "brightblack": "bright_black",
    "brightred": "bright_red",
    "brightgreen": "bright_green",
    "brightbrown": "bright_yellow",
    "brightblue": "bright_blue",
    "brightmagenta": "bright_magenta",
    "brightcyan": "bright_cyan",
    "brightwhite": "bright_white",
}


def _pyte_color_to_rich(color: str) -> str | None:
    """Convert a pyte color value to a Rich color string."""
    if color == "default" or not color:
        return None
    # Named color
    if color in PYTE_COLORS:
        mapped = PYTE_COLORS[color]
        return None if mapped == "default" else mapped
    # 256-color index (string of digits)
    if color.isdigit():
        return f"color({color})"
    # RGB hex (6 chars)
    if len(color) == 6:
        try:
            int(color, 16)
            return f"#{color}"
        except ValueError:
            pass
    return None


class PaneClosed(Message):
    """Posted when the PTY process exits."""

    def __init__(self, pane: TerminalPane) -> None:
        super().__init__()
        self.pane = pane


class TerminalPane(Widget, can_focus=True):
    """A widget that runs a PTY subprocess and renders its terminal output."""

    DEFAULT_CSS = """
    TerminalPane {
        border: solid grey;
        overflow: hidden;
    }
    TerminalPane:focus {
        border: solid green;
    }
    """

    pane_index: reactive[int] = reactive(0)

    def __init__(
        self,
        cmd: list[str] | None = None,
        pane_index: int = 0,
        agent_id: str = "",
        env: dict[str, str] | None = None,
        cwd: str | None = None,
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)
        self.cmd = cmd or ["claude"]
        self.pane_index = pane_index
        self.agent_id = agent_id
        self.pty_env = env
        self.pty_cwd = cwd
        self.session: PtySession | None = None

    def on_mount(self) -> None:
        if self.agent_id:
            self.border_title = f" {self.agent_id} "
        else:
            self.border_title = f" pane-{self.pane_index} "
        content_size = self.content_size
        rows = max(content_size.height, 1)
        cols = max(content_size.width, 1)
        self.session = PtySession(
            rows=rows,
            cols=cols,
            cmd=self.cmd,
            env=self.pty_env,
            cwd=self.pty_cwd,
        )
        self.session.spawn()
        self._start_read_loop()

    @work(thread=True, exclusive=False)
    def _start_read_loop(self) -> None:
        """Background worker that reads PTY output and feeds it to pyte."""
        session = self.session
        if session is None:
            return
        while session.is_alive():
            try:
                data = session.read(65536)
                if data:
                    session.feed(data)
                    self.app.call_from_thread(self.refresh)
            except EOFError:
                break
            except Exception:
                break
        self.app.call_from_thread(self.post_message, PaneClosed(self))

    def render_line(self, y: int) -> Strip:
        """Render a single line of the terminal screen."""
        if self.session is None:
            return Strip.blank(self.content_size.width)

        screen = self.session.screen
        width = self.content_size.width

        if y >= screen.lines:
            return Strip.blank(width)

        line = Text(no_wrap=True, overflow="crop")
        buffer_row = screen.buffer.get(y, {})
        cursor = screen.cursor

        for x in range(min(screen.columns, width)):
            char = buffer_row.get(x)
            if char is None:
                ch = " "
                fg_color = None
                bg_color = None
                bold = False
                italics = False
                underscore = False
                strikethrough = False
            else:
                ch = char.data or " "
                fg_color = _pyte_color_to_rich(char.fg)
                bg_color = _pyte_color_to_rich(char.bg)
                bold = char.bold
                italics = char.italics
                underscore = char.underscore
                strikethrough = char.strikethrough

            # Cursor rendering: reverse colors at cursor position
            is_cursor = (
                self.has_focus and y == cursor.y and x == cursor.x
            )
            if is_cursor:
                fg_color, bg_color = bg_color or "black", fg_color or "white"

            style = Style(
                color=fg_color,
                bgcolor=bg_color,
                bold=bold or None,
                italic=italics or None,
                underline=underscore or None,
                strike=strikethrough or None,
            )
            line.append(ch, style=style)

        # Pad to full width
        if line.cell_len < width:
            line.append(" " * (width - line.cell_len))

        return Strip(line.render(self.app.console))

    def get_content_height(self, container, viewport, width: int) -> int:
        return self.content_size.height

    def on_key(self, event: Key) -> None:
        """Forward keyboard input to the PTY."""
        if self.session is None or not self.session.is_alive():
            return
        data = key_to_bytes(event)
        if data is not None:
            self.session.write(data)
            event.stop()
            event.prevent_default()

    def on_resize(self, event: Resize) -> None:
        """Resize the PTY to match the widget's content area."""
        if self.session is None:
            return
        content = self.content_size
        rows = max(content.height, 1)
        cols = max(content.width, 1)
        self.session.resize(rows, cols)

    def on_unmount(self) -> None:
        """Clean up the PTY process."""
        if self.session is not None:
            self.session.kill()
