"""Tests for the AgentController."""
from pathlib import Path

import pytest

from agentmux.controller import AgentController


@pytest.fixture
def ctrl(tmp_path):
    c = AgentController(project_dir=tmp_path / "project", session_id="test-session")
    (tmp_path / "project").mkdir(exist_ok=True)
    yield c
    c.cleanup()


class TestAgentController:
    def test_create_agent(self, ctrl):
        agent = ctrl.create_agent(role="backend")
        assert agent.id == "agent-1"
        assert agent.role == "backend"
        assert agent.status == "starting"

    def test_sequential_ids(self, ctrl):
        a1 = ctrl.create_agent()
        a2 = ctrl.create_agent()
        a3 = ctrl.create_agent()
        assert a1.id == "agent-1"
        assert a2.id == "agent-2"
        assert a3.id == "agent-3"

    def test_get_agents(self, ctrl):
        ctrl.create_agent(role="frontend")
        ctrl.create_agent(role="backend")
        agents = ctrl.get_agents()
        assert len(agents) == 2
        roles = {a.role for a in agents}
        assert roles == {"frontend", "backend"}

    def test_remove_agent(self, ctrl):
        ctrl.create_agent()
        ctrl.create_agent()
        ctrl.remove_agent("agent-1")
        agents = ctrl.get_agents()
        assert len(agents) == 1
        assert agents[0].id == "agent-2"

    def test_write_agent_context(self, ctrl):
        agent = ctrl.create_agent(role="architect")
        path = ctrl.write_agent_context(agent)
        assert path.exists()
        content = path.read_text()
        assert "agent-1" in content
        assert "architect" in content.lower() or "Architect" in content
        assert "agentmux-msg" in content

    def test_context_includes_other_agents(self, ctrl):
        a1 = ctrl.create_agent(role="frontend")
        a2 = ctrl.create_agent(role="backend")
        path = ctrl.write_agent_context(a1)
        content = path.read_text()
        assert "agent-2" in content

    def test_get_agent_env(self, ctrl):
        agent = ctrl.create_agent()
        env = ctrl.get_agent_env(agent)
        assert env["AGENTMUX_AGENT_ID"] == "agent-1"
        assert env["AGENTMUX_SESSION_ID"] == "test-session"
        assert env["AGENTMUX_BUS_DIR"] == str(ctrl.message_bus.bus_dir)

    def test_get_agent_cmd_with_claude(self, tmp_path):
        ctrl = AgentController(project_dir=tmp_path, session_id="test", default_cmd="claude")
        agent = ctrl.create_agent()
        cmd = ctrl.get_agent_cmd(agent)
        assert cmd[0] == "claude"
        assert "--append-system-prompt" in cmd
        assert "--name" in cmd
        assert "agent-1" in cmd
        ctrl.cleanup()

    def test_get_agent_cmd_non_claude(self, ctrl):
        # With bash, no claude-specific flags appended
        ctrl.default_cmd = "bash"
        agent = ctrl.create_agent()
        cmd = ctrl.get_agent_cmd(agent)
        assert cmd == ["bash"]

    def test_update_status(self, ctrl):
        ctrl.create_agent()
        ctrl.update_status("agent-1", "active")
        agents = ctrl.get_agents()
        assert agents[0].status == "active"

    def test_session_dir_created(self, ctrl):
        assert ctrl.session_dir.exists()

    def test_cleanup_removes_session_dir(self, ctrl):
        session_dir = ctrl.session_dir
        assert session_dir.exists()
        ctrl.cleanup()
        assert not session_dir.exists()

    def test_message_bus_accessible(self, ctrl):
        bus = ctrl.message_bus
        assert bus is not None
        assert bus.bus_dir.parent == ctrl.session_dir
