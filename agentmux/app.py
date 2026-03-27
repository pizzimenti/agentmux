from __future__ import annotations

import math
from pathlib import Path

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container
from textual.widgets import Footer, Header, Static

from agentmux.controller import AgentController
from agentmux.widgets.message_log import MessageLog
from agentmux.widgets.terminal_pane import PaneClosed, TerminalPane


class AgentMuxApp(App):
    """Terminal multiplexer for Claude Code agent sessions."""

    TITLE = "agentmux"

    CSS = """
    #pane-grid {
        layout: grid;
        grid-size: 1 1;
        width: 1fr;
        height: 1fr;
    }

    #empty-state {
        width: 1fr;
        height: 1fr;
        content-align: center middle;
        text-align: center;
        color: $text-muted;
    }
    """

    BINDINGS = [
        Binding("ctrl+shift+n", "new_pane", "New Agent", show=True),
        Binding("ctrl+shift+w", "close_pane", "Close Pane", show=True),
        Binding("ctrl+shift+left", "focus_prev", "Prev", show=True),
        Binding("ctrl+shift+right", "focus_next", "Next", show=True),
        Binding("ctrl+shift+z", "zoom_pane", "Zoom", show=True),
        Binding("ctrl+shift+m", "toggle_messages", "Messages", show=True),
    ]

    def __init__(
        self,
        project_dir: Path | None = None,
        num_agents: int = 0,
        default_cmd: str = "claude",
    ) -> None:
        super().__init__()
        self.project_dir = (project_dir or Path.cwd()).resolve()
        self.num_agents = num_agents
        self.default_cmd = default_cmd
        self.panes: list[TerminalPane] = []
        self._pane_agent_map: dict[str, TerminalPane] = {}  # agent_id -> pane
        self._zoomed: TerminalPane | None = None
        self.controller: AgentController | None = None

    def compose(self) -> ComposeResult:
        yield Header()
        yield Container(
            Static(
                "No agents running.\n\nPress Ctrl+Shift+N to spawn a Claude agent.",
                id="empty-state",
            ),
            id="pane-grid",
        )
        yield MessageLog(id="message-log")
        yield Footer()

    def on_mount(self) -> None:
        # Initialize the controller
        self.controller = AgentController(
            project_dir=self.project_dir,
            default_cmd=self.default_cmd,
        )
        # Wire up the message log
        msg_log = self.query_one("#message-log", MessageLog)
        msg_log.set_bus_dir(self.controller.message_bus.bus_dir)

        self.sub_title = f"session: {self.controller.session_id} | dir: {self.project_dir}"

        # Auto-spawn agents if requested
        for _ in range(self.num_agents):
            self._spawn_agent()

    def _spawn_agent(self, role: str = "general") -> None:
        """Create a new agent via the controller and spawn its pane."""
        if self.controller is None:
            return

        agent = self.controller.create_agent(role=role)
        self.controller.write_agent_context(agent)
        # Refresh all other agents' contexts so they know about the new agent
        self.controller.refresh_all_contexts()

        cmd = self.controller.get_agent_cmd(agent)
        env = self.controller.get_agent_env(agent)
        cwd = self.controller.get_agent_cwd(agent)

        pane = TerminalPane(
            cmd=cmd,
            pane_index=len(self.panes) + 1,
            agent_id=agent.id,
            env=env,
            cwd=cwd,
        )
        self.panes.append(pane)
        self._pane_agent_map[agent.id] = pane

        grid = self.query_one("#pane-grid")

        # Remove empty state if present
        for widget in grid.query("#empty-state"):
            widget.remove()

        grid.mount(pane)
        self._update_grid()
        pane.focus()

        # Update agent status
        self.controller.update_status(agent.id, "active")

    def action_new_pane(self) -> None:
        """Spawn a new Claude agent pane."""
        if self._zoomed:
            self._unzoom()
        self._spawn_agent()

    def action_close_pane(self) -> None:
        """Close the currently focused pane."""
        focused = self.focused
        if not isinstance(focused, TerminalPane):
            return
        self._remove_pane(focused)

    def action_focus_prev(self) -> None:
        if not self.panes:
            return
        focused = self.focused
        if isinstance(focused, TerminalPane) and focused in self.panes:
            idx = self.panes.index(focused)
            prev_idx = (idx - 1) % len(self.panes)
        else:
            prev_idx = 0
        self.panes[prev_idx].focus()

    def action_focus_next(self) -> None:
        if not self.panes:
            return
        focused = self.focused
        if isinstance(focused, TerminalPane) and focused in self.panes:
            idx = self.panes.index(focused)
            next_idx = (idx + 1) % len(self.panes)
        else:
            next_idx = 0
        self.panes[next_idx].focus()

    def action_zoom_pane(self) -> None:
        if self._zoomed:
            self._unzoom()
            return
        focused = self.focused
        if isinstance(focused, TerminalPane) and focused in self.panes:
            self._zoom(focused)

    def action_toggle_messages(self) -> None:
        """Toggle the message log panel."""
        msg_log = self.query_one("#message-log", MessageLog)
        msg_log.display = not msg_log.display

    def _zoom(self, pane: TerminalPane) -> None:
        self._zoomed = pane
        for p in self.panes:
            if p is not pane:
                p.display = False
        grid = self.query_one("#pane-grid")
        grid.styles.grid_size_columns = 1
        grid.styles.grid_size_rows = 1

    def _unzoom(self) -> None:
        self._zoomed = None
        for p in self.panes:
            p.display = True
        self._update_grid()

    def _remove_pane(self, pane: TerminalPane) -> None:
        if pane in self.panes:
            self.panes.remove(pane)
        # Remove from controller
        if self.controller and pane.agent_id:
            self.controller.remove_agent(pane.agent_id)
            self._pane_agent_map.pop(pane.agent_id, None)
        if self._zoomed is pane:
            self._zoomed = None
            for p in self.panes:
                p.display = True
        pane.remove()
        self._update_grid()

        if self.panes:
            self.panes[-1].focus()
        else:
            grid = self.query_one("#pane-grid")
            grid.mount(
                Static(
                    "No agents running.\n\nPress Ctrl+Shift+N to spawn a Claude agent.",
                    id="empty-state",
                )
            )

    def on_pane_closed(self, message: PaneClosed) -> None:
        self._remove_pane(message.pane)

    def _update_grid(self) -> None:
        n = len(self.panes)
        if n == 0:
            cols, rows = 1, 1
        else:
            cols = math.ceil(math.sqrt(n))
            rows = math.ceil(n / cols)
        grid = self.query_one("#pane-grid")
        grid.styles.grid_size_columns = cols
        grid.styles.grid_size_rows = rows

    def on_unmount(self) -> None:
        """Clean up the session directory on exit."""
        if self.controller:
            self.controller.cleanup()
