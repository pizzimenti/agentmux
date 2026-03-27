"""Tests for agent prompt generation."""
from pathlib import Path

from agentmux.prompts import ROLES, generate_agent_context


class TestPrompts:
    def test_all_roles_defined(self):
        expected = {"general", "frontend", "backend", "testing", "reviewer", "architect"}
        assert set(ROLES.keys()) == expected

    def test_generate_context_contains_agent_id(self):
        ctx = generate_agent_context(
            agent_id="agent-3",
            role="frontend",
            project_dir=Path("/proj"),
            bus_dir=Path("/tmp/bus"),
            other_agents=[],
        )
        assert "agent-3" in ctx

    def test_generate_context_contains_role(self):
        ctx = generate_agent_context(
            agent_id="agent-1",
            role="backend",
            project_dir=Path("/proj"),
            bus_dir=Path("/tmp/bus"),
            other_agents=[],
        )
        assert "Backend" in ctx or "backend" in ctx

    def test_generate_context_contains_bus_dir(self):
        ctx = generate_agent_context(
            agent_id="agent-1",
            role="general",
            project_dir=Path("/proj"),
            bus_dir=Path("/tmp/test-bus"),
            other_agents=[],
        )
        assert "/tmp/test-bus" in ctx

    def test_generate_context_contains_other_agents(self):
        ctx = generate_agent_context(
            agent_id="agent-1",
            role="general",
            project_dir=Path("/proj"),
            bus_dir=Path("/tmp/bus"),
            other_agents=[
                {"id": "agent-2", "role": "backend", "status": "active"},
                {"id": "agent-3", "role": "testing", "status": "idle"},
            ],
        )
        assert "agent-2" in ctx
        assert "agent-3" in ctx

    def test_generate_context_contains_messaging_instructions(self):
        ctx = generate_agent_context(
            agent_id="agent-1",
            role="general",
            project_dir=Path("/proj"),
            bus_dir=Path("/tmp/bus"),
            other_agents=[],
        )
        assert "agentmux-msg" in ctx
        assert "send" in ctx
        assert "read" in ctx

    def test_no_other_agents_shows_placeholder(self):
        ctx = generate_agent_context(
            agent_id="agent-1",
            role="general",
            project_dir=Path("/proj"),
            bus_dir=Path("/tmp/bus"),
            other_agents=[],
        )
        assert "No other agents" in ctx

    def test_unknown_role_falls_back_to_general(self):
        ctx = generate_agent_context(
            agent_id="agent-1",
            role="nonexistent-role",
            project_dir=Path("/proj"),
            bus_dir=Path("/tmp/bus"),
            other_agents=[],
        )
        assert "agent-1" in ctx  # At minimum it renders without crashing
