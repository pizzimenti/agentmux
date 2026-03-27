from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path


def _detect_shell() -> str:
    """Return the user's login shell, falling back to zsh then sh."""
    # 1. Honour an already-set SHELL env var
    if shell := os.environ.get("SHELL"):
        return shell
    # 2. Ask the OS (works on macOS and Linux)
    try:
        import pwd
        entry = pwd.getpwuid(os.getuid())
        if entry.pw_shell:
            return entry.pw_shell
    except Exception:
        pass
    # 3. Prefer zsh if available, otherwise sh
    for candidate in ("/bin/zsh", "/usr/bin/zsh", "/bin/sh"):
        if os.path.isfile(candidate):
            return candidate
    return "sh"

from agentmux.messages import MessageBus
from agentmux.prompts import generate_agent_context
from agentmux.registry import AgentInfo, AgentRegistry
from agentmux.utils import generate_session_id, get_bus_dir, get_session_dir


class AgentController:
    """Orchestrates multiple Claude Code agent sessions."""

    def __init__(
        self,
        project_dir: Path,
        session_id: str | None = None,
        default_cmd: str = "claude",
    ) -> None:
        self.project_dir = project_dir.resolve()
        self.session_id = session_id or generate_session_id()
        self.default_cmd = default_cmd
        self._session_dir = get_session_dir(self.session_id)
        self._session_dir.mkdir(parents=True, exist_ok=True)

        self._bus = MessageBus(get_bus_dir(self.session_id))
        self._registry = AgentRegistry(self._session_dir / "agents.json")
        self._next_index = self._compute_next_index()

    def _compute_next_index(self) -> int:
        agents = self._registry.get_all()
        if not agents:
            return 1
        indices = []
        for a in agents:
            try:
                indices.append(int(a.id.split("-")[-1]))
            except (ValueError, IndexError):
                pass
        return max(indices, default=0) + 1

    def create_agent(self, role: str = "general") -> AgentInfo:
        agent_id = f"agent-{self._next_index}"
        self._next_index += 1
        agent = AgentInfo(
            id=agent_id,
            role=role,
            working_dir=str(self.project_dir),
            status="starting",
        )
        self._registry.register(agent)
        return agent

    def remove_agent(self, agent_id: str) -> None:
        self._registry.unregister(agent_id)
        # Clean up per-agent context directory
        agent_dir = self._session_dir / agent_id
        if agent_dir.exists():
            shutil.rmtree(agent_dir, ignore_errors=True)

    def get_agents(self) -> list[AgentInfo]:
        return self._registry.get_all()

    def update_status(self, agent_id: str, status: str) -> None:
        self._registry.update_status(agent_id, status)

    def write_agent_context(self, agent: AgentInfo) -> Path:
        """Write CLAUDE.md for this agent and return the path to the context dir."""
        other_agents = [
            {"id": a.id, "role": a.role, "status": a.status}
            for a in self._registry.get_all()
            if a.id != agent.id
        ]
        content = generate_agent_context(
            agent_id=agent.id,
            role=agent.role,
            project_dir=self.project_dir,
            bus_dir=self._bus.bus_dir,
            other_agents=other_agents,
        )
        # Write to a per-agent .claude dir inside the session directory
        agent_claude_dir = self._session_dir / agent.id / ".claude"
        agent_claude_dir.mkdir(parents=True, exist_ok=True)
        context_path = agent_claude_dir / "CLAUDE.md"
        context_path.write_text(content, encoding="utf-8")
        return context_path

    def get_agent_env(self, agent: AgentInfo) -> dict[str, str]:
        """Return environment variables to set for the agent's PTY process."""
        env = os.environ.copy()
        env["AGENTMUX_SESSION_ID"] = self.session_id
        env["AGENTMUX_AGENT_ID"] = agent.id
        env["AGENTMUX_BUS_DIR"] = str(self._bus.bus_dir)
        env["AGENTMUX_SESSION_DIR"] = str(self._session_dir)
        env["TERM"] = "xterm-256color"
        # Ensure SHELL is set so agents inherit the user's shell (zsh, fish, etc.)
        env.setdefault("SHELL", _detect_shell())
        return env

    def get_agent_cmd(self, agent: AgentInfo) -> list[str]:
        """Return the command list to spawn this agent's Claude Code process."""
        context_path = self.write_agent_context(agent)
        cmd = [self.default_cmd]
        # Only append Claude-specific flags when actually running claude
        if self.default_cmd in ("claude", "claude-code"):
            context_content = context_path.read_text(encoding="utf-8")
            cmd += [
                "--append-system-prompt",
                context_content,
                "--name",
                agent.id,
            ]
        return cmd

    def get_agent_cwd(self, agent: AgentInfo) -> str:
        """Return the working directory for the agent process."""
        return str(self.project_dir)

    def refresh_all_contexts(self) -> None:
        """Re-generate CLAUDE.md for all agents (e.g., when a new agent joins)."""
        for agent in self._registry.get_all():
            self.write_agent_context(agent)

    @property
    def session_dir(self) -> Path:
        return self._session_dir

    @property
    def message_bus(self) -> MessageBus:
        return self._bus

    @property
    def registry(self) -> AgentRegistry:
        return self._registry

    def cleanup(self) -> None:
        """Remove the entire session directory."""
        if self._session_dir.exists():
            shutil.rmtree(self._session_dir, ignore_errors=True)
