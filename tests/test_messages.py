"""Tests for the message bus and registry."""
import time
from pathlib import Path

import pytest

from agentmux.messages import AgentMessage, MessageBus
from agentmux.registry import AgentInfo, AgentRegistry


@pytest.fixture
def bus(tmp_path):
    return MessageBus(tmp_path / "messages")


@pytest.fixture
def registry(tmp_path):
    return AgentRegistry(tmp_path / "agents.json")


class TestMessageBus:
    def test_send_and_receive_direct(self, bus):
        bus.send(AgentMessage(sender="agent-1", recipient="agent-2", content="hello"))
        msgs = bus.receive("agent-2")
        assert len(msgs) == 1
        assert msgs[0].content == "hello"
        assert msgs[0].sender == "agent-1"

    def test_broadcast_received_by_all(self, bus):
        bus.send(AgentMessage(sender="agent-1", recipient="*", content="broadcast"))
        assert len(bus.receive("agent-2")) == 1
        assert len(bus.receive("agent-3")) == 1

    def test_direct_not_received_by_others(self, bus):
        bus.send(AgentMessage(sender="agent-1", recipient="agent-2", content="private"))
        assert len(bus.receive("agent-3")) == 0

    def test_since_filter(self, bus):
        t0 = time.time()
        bus.send(AgentMessage(sender="agent-1", recipient="*", content="old"))
        t1 = time.time()
        bus.send(AgentMessage(sender="agent-1", recipient="*", content="new"))

        all_msgs = bus.get_all()
        assert len(all_msgs) == 2

        recent = bus.get_all(since=t1 - 0.001)
        assert len(recent) >= 1
        assert recent[-1].content == "new"

    def test_get_all(self, bus):
        bus.send(AgentMessage(sender="a", recipient="b", content="1"))
        bus.send(AgentMessage(sender="b", recipient="a", content="2"))
        bus.send(AgentMessage(sender="a", recipient="*", content="3"))
        msgs = bus.get_all()
        assert len(msgs) == 3
        # Sorted by timestamp
        assert [m.content for m in msgs] == ["1", "2", "3"]

    def test_clear(self, bus):
        bus.send(AgentMessage(sender="a", recipient="b", content="msg"))
        assert len(bus.get_all()) == 1
        bus.clear()
        assert len(bus.get_all()) == 0

    def test_message_types(self, bus):
        bus.send(AgentMessage(sender="a", recipient="b", content="task!", msg_type="task"))
        msgs = bus.receive("b")
        assert msgs[0].msg_type == "task"

    def test_malformed_files_skipped(self, bus, tmp_path):
        bus.bus_dir.mkdir(parents=True, exist_ok=True)
        # Write a garbage file
        (bus.bus_dir / "bad.json").write_text("not json")
        bus.send(AgentMessage(sender="a", recipient="b", content="good"))
        msgs = bus.get_all()
        assert len(msgs) == 1
        assert msgs[0].content == "good"


class TestAgentRegistry:
    def test_register_and_get_all(self, registry):
        agent = AgentInfo(id="agent-1", role="backend")
        registry.register(agent)
        all_agents = registry.get_all()
        assert len(all_agents) == 1
        assert all_agents[0].id == "agent-1"

    def test_unregister(self, registry):
        registry.register(AgentInfo(id="agent-1"))
        registry.register(AgentInfo(id="agent-2"))
        registry.unregister("agent-1")
        assert len(registry.get_all()) == 1
        assert registry.get_all()[0].id == "agent-2"

    def test_update_status(self, registry):
        registry.register(AgentInfo(id="agent-1", status="starting"))
        registry.update_status("agent-1", "active")
        assert registry.get("agent-1").status == "active"

    def test_persistence(self, tmp_path):
        path = tmp_path / "agents.json"
        r1 = AgentRegistry(path)
        r1.register(AgentInfo(id="agent-1", role="frontend"))
        r1.register(AgentInfo(id="agent-2", role="backend"))

        # Load from same file
        r2 = AgentRegistry(path)
        agents = r2.get_all()
        assert len(agents) == 2
        ids = {a.id for a in agents}
        assert ids == {"agent-1", "agent-2"}

    def test_empty_registry(self, registry):
        assert registry.get_all() == []
        assert registry.get("nonexistent") is None
