from __future__ import annotations

import time
from pathlib import Path

from rich.text import Text
from textual.reactive import reactive
from textual.widget import Widget
from textual.strip import Strip

from agentmux.messages import AgentMessage, MessageBus

# Colors by message type
TYPE_COLORS: dict[str, str] = {
    "chat": "white",
    "status": "cyan",
    "task": "yellow",
    "request": "bright_red",
}


class MessageLog(Widget, can_focus=True):
    """Displays inter-agent messages from the message bus."""

    DEFAULT_CSS = """
    MessageLog {
        height: 10;
        dock: bottom;
        border-top: solid green;
        overflow-y: auto;
        background: $surface;
    }
    MessageLog:focus {
        border-top: solid lime;
    }
    """

    show_log: reactive[bool] = reactive(True)

    def __init__(
        self,
        bus_dir: Path | None = None,
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)
        self._bus: MessageBus | None = None
        self._bus_dir = bus_dir
        self._messages: list[AgentMessage] = []
        self._last_poll: float = 0

    def on_mount(self) -> None:
        if self._bus_dir is not None:
            self._bus = MessageBus(self._bus_dir)
        self.set_interval(1.5, self._poll_messages)
        self.border_title = " Messages "

    def set_bus_dir(self, bus_dir: Path) -> None:
        self._bus_dir = bus_dir
        self._bus = MessageBus(bus_dir)

    def _poll_messages(self) -> None:
        if self._bus is None:
            return
        new_messages = self._bus.get_all(since=self._last_poll)
        if new_messages:
            self._messages.extend(new_messages)
            # Keep last 200 messages
            if len(self._messages) > 200:
                self._messages = self._messages[-200:]
            self._last_poll = new_messages[-1].timestamp
            self.refresh()

    def render_line(self, y: int) -> Strip:
        width = self.content_size.width
        if not self._messages:
            if y == 0:
                line = Text("  No messages yet. Agents can communicate via agentmux-msg.", style="dim")
                line.truncate(width)
                if line.cell_len < width:
                    line.append(" " * (width - line.cell_len))
                return Strip(line.render(self.app.console))
            return Strip.blank(width)

        # Show messages from bottom, most recent at the bottom
        # The visible area is content_size.height lines
        visible_height = self.content_size.height
        # Show the last `visible_height` messages
        start = max(0, len(self._messages) - visible_height)
        visible = self._messages[start:]

        if y >= len(visible):
            return Strip.blank(width)

        msg = visible[y]
        line = self._format_message(msg, width)
        return Strip(line.render(self.app.console))

    def _format_message(self, msg: AgentMessage, width: int) -> Text:
        ts = time.strftime("%H:%M:%S", time.localtime(msg.timestamp))
        color = TYPE_COLORS.get(msg.msg_type, "white")
        arrow = "-> *" if msg.recipient == "*" else f"-> {msg.recipient}"

        line = Text(no_wrap=True, overflow="crop")
        line.append(f"  [{ts}] ", style="dim")
        line.append(f"({msg.msg_type}) ", style=color)
        line.append(f"{msg.sender} ", style="bold")
        line.append(f"{arrow}", style="dim")
        line.append(f": {msg.content}")

        line.truncate(width)
        if line.cell_len < width:
            line.append(" " * (width - line.cell_len))
        return line

    def get_content_height(self, container, viewport, width: int) -> int:
        if not self._messages:
            return 1
        return min(len(self._messages), self.content_size.height or 10)
