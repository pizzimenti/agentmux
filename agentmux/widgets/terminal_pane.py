from __future__ import annotations

from rich.style import Style
from rich.text import Text
from textual import work
from textual.events import Key, MouseDown, MouseMove, MouseScrollDown, MouseScrollUp, MouseUp, Resize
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
    if not color or color == "default":
        return None
    if color in PYTE_COLORS:
        mapped = PYTE_COLORS[color]
        return None if mapped == "default" else mapped
    try:
        n = int(color)
        if 0 <= n <= 255:
            return f"color({n})"
    except ValueError:
        pass
    if len(color) == 6:
        try:
            int(color, 16)
            return f"#{color}"
        except ValueError:
            pass
    return None


def _copy_to_clipboard(text: str) -> None:
    """Copy text to system clipboard, best-effort."""
    import subprocess, os
    # macOS
    if os.path.isfile("/usr/bin/pbcopy"):
        try:
            subprocess.run(["pbcopy"], input=text.encode(), check=True, timeout=2)
            return
        except Exception:
            pass
    # Linux (xclip or xsel)
    for cmd in (["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]):
        try:
            subprocess.run(cmd, input=text.encode(), check=True, timeout=2)
            return
        except FileNotFoundError:
            continue
        except Exception:
            pass
    # Wayland
    try:
        subprocess.run(["wl-copy"], input=text.encode(), check=True, timeout=2)
    except Exception:
        pass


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
        # Scrollback state: how many lines we've scrolled back from live view
        self._scroll_offset: int = 0
        # Selection state for copy-on-select
        self._selecting: bool = False
        self._sel_start: tuple[int, int] | None = None  # (row, col) in buffer coords
        self._sel_end: tuple[int, int] | None = None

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
                    # When new output arrives and user is at live view, stay there
                    self.app.call_from_thread(self.refresh)
            except EOFError:
                break
            except Exception:
                break
        self.app.call_from_thread(self.post_message, PaneClosed(self))

    # ── Scrollback ───────────────────────────────────────────────────────

    @property
    def _history_lines(self) -> list[dict]:
        """Return the scrollback history rows (scrolled off the top)."""
        if self.session is None:
            return []
        return list(self.session.screen.history.top)

    @property
    def _max_scroll(self) -> int:
        return len(self._history_lines)

    def _get_row(self, virtual_y: int) -> dict | None:
        """Get a row from the combined history + screen buffer.

        virtual_y 0 = top of history. Rows continue through history into the
        live screen buffer.
        """
        if self.session is None:
            return None
        history = self._history_lines
        history_len = len(history)
        if virtual_y < history_len:
            return history[virtual_y]
        screen_y = virtual_y - history_len
        if screen_y < self.session.screen.lines:
            return self.session.screen.buffer.get(screen_y, {})
        return None

    @property
    def _total_lines(self) -> int:
        if self.session is None:
            return 0
        return len(self._history_lines) + self.session.screen.lines

    def _update_title(self) -> None:
        label = self.agent_id or f"pane-{self.pane_index}"
        if self._scroll_offset > 0:
            self.border_title = f" {label} [scroll: -{self._scroll_offset}] "
        else:
            self.border_title = f" {label} "

    def on_mouse_scroll_down(self, event: MouseScrollDown) -> None:
        """Scroll down (toward live view)."""
        if self._scroll_offset > 0:
            self._scroll_offset = max(0, self._scroll_offset - 3)
            self._update_title()
            self.refresh()
            event.stop()

    def on_mouse_scroll_up(self, event: MouseScrollUp) -> None:
        """Scroll up (into history)."""
        max_scroll = self._max_scroll
        if max_scroll > 0:
            self._scroll_offset = min(max_scroll, self._scroll_offset + 3)
            self._update_title()
            self.refresh()
            event.stop()

    # ── Selection / copy-on-select ───────────────────────────────────────

    def _widget_to_buffer_coords(self, x: int, y: int) -> tuple[int, int]:
        """Convert widget-relative (x, y) to virtual buffer row/col."""
        history_len = len(self._history_lines)
        screen_lines = self.session.screen.lines if self.session else 0
        # The viewport shows rows starting at:
        #   total_lines - screen_lines - scroll_offset
        viewport_start = history_len + screen_lines - self.content_size.height - self._scroll_offset
        viewport_start = max(0, viewport_start)
        buf_row = viewport_start + y
        return (buf_row, x)

    def on_mouse_down(self, event: MouseDown) -> None:
        """Start a text selection."""
        if event.button == 1:
            self._selecting = True
            self._sel_start = self._widget_to_buffer_coords(event.x, event.y)
            self._sel_end = self._sel_start
            self.capture_mouse()
            self.refresh()
            event.stop()

    def on_mouse_move(self, event: MouseMove) -> None:
        """Extend the selection as the mouse drags."""
        if self._selecting and self._sel_start is not None:
            self._sel_end = self._widget_to_buffer_coords(
                max(0, min(event.x, self.content_size.width - 1)),
                max(0, min(event.y, self.content_size.height - 1)),
            )
            self.refresh()
            event.stop()

    def on_mouse_up(self, event: MouseUp) -> None:
        """Finish selection, copy to clipboard."""
        if self._selecting:
            self._selecting = False
            self.release_mouse()
            if self._sel_start and self._sel_end and self._sel_start != self._sel_end:
                text = self._extract_selection()
                if text.strip():
                    _copy_to_clipboard(text)
                    self.notify(f"Copied {len(text)} chars", timeout=1.5)
            self._sel_start = None
            self._sel_end = None
            self.refresh()
            event.stop()

    def _extract_selection(self) -> str:
        """Extract the selected text from the buffer."""
        if not self._sel_start or not self._sel_end:
            return ""
        r1, c1 = self._sel_start
        r2, c2 = self._sel_end
        # Normalize so (r1,c1) is before (r2,c2)
        if (r1, c1) > (r2, c2):
            r1, c1, r2, c2 = r2, c2, r1, c1

        lines = []
        for row_idx in range(r1, r2 + 1):
            row = self._get_row(row_idx)
            if row is None:
                lines.append("")
                continue
            start_col = c1 if row_idx == r1 else 0
            end_col = c2 if row_idx == r2 else (self.session.screen.columns if self.session else 80)
            chars = []
            for col in range(start_col, end_col + 1):
                char = row.get(col)
                chars.append(char.data if char and char.data else " ")
            lines.append("".join(chars).rstrip())
        return "\n".join(lines)

    def _is_selected(self, virtual_row: int, col: int) -> bool:
        """Check if a cell is within the current selection."""
        if not self._sel_start or not self._sel_end:
            return False
        r1, c1 = self._sel_start
        r2, c2 = self._sel_end
        if (r1, c1) > (r2, c2):
            r1, c1, r2, c2 = r2, c2, r1, c1
        if virtual_row < r1 or virtual_row > r2:
            return False
        if virtual_row == r1 and virtual_row == r2:
            return min(c1, c2) <= col <= max(c1, c2)
        if virtual_row == r1:
            return col >= c1
        if virtual_row == r2:
            return col <= c2
        return True

    # ── Rendering ────────────────────────────────────────────────────────

    def render_line(self, y: int) -> Strip:
        """Render a single line of the terminal screen."""
        if self.session is None:
            return Strip.blank(self.content_size.width)

        screen = self.session.screen
        width = self.content_size.width
        height = self.content_size.height
        history_len = len(self._history_lines)

        # Calculate which virtual row this widget line corresponds to
        viewport_start = history_len + screen.lines - height - self._scroll_offset
        viewport_start = max(0, viewport_start)
        virtual_row = viewport_start + y

        row = self._get_row(virtual_row)
        if row is None:
            return Strip.blank(width)

        line = Text(no_wrap=True, overflow="crop")
        # Determine if cursor is on this line (only when at live view)
        cursor = screen.cursor
        is_live = self._scroll_offset == 0
        cursor_virtual_row = history_len + cursor.y if is_live else -1

        for x in range(min(screen.columns, width)):
            char = row.get(x)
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
                if char.reverse:
                    fg_color, bg_color = bg_color or "black", fg_color or "white"

            # Cursor
            if self.has_focus and virtual_row == cursor_virtual_row and x == cursor.x:
                fg_color, bg_color = bg_color or "black", fg_color or "white"

            # Selection highlight
            if self._is_selected(virtual_row, x):
                fg_color = "white"
                bg_color = "blue"

            style = Style(
                color=fg_color,
                bgcolor=bg_color,
                bold=bold or None,
                italic=italics or None,
                underline=underscore or None,
                strike=strikethrough or None,
            )
            line.append(ch, style=style)

        if line.cell_len < width:
            line.append(" " * (width - line.cell_len))

        return Strip(line.render(self.app.console))

    def get_content_height(self, container, viewport, width: int) -> int:
        return self.content_size.height

    # ── Keyboard ─────────────────────────────────────────────────────────

    _APP_KEYS = {"ctrl+n", "ctrl+x", "ctrl+left", "ctrl+right", "f11", "f12"}

    def on_key(self, event: Key) -> None:
        """Forward keyboard input to the PTY, except app-level bindings."""
        if event.key in self._APP_KEYS:
            return
        # Any keypress returns to live view
        if self._scroll_offset > 0:
            self._scroll_offset = 0
            self._update_title()
            self.refresh()
        if self.session is None or not self.session.is_alive():
            return
        data = key_to_bytes(event)
        if data is not None:
            self.session.write(data)
            event.stop()
            event.prevent_default()

    def on_resize(self, event: Resize) -> None:
        if self.session is None:
            return
        content = self.content_size
        rows = max(content.height, 1)
        cols = max(content.width, 1)
        self.session.resize(rows, cols)

    def on_unmount(self) -> None:
        if self.session is not None:
            self.session.kill()
