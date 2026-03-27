from __future__ import annotations

import json
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class AgentMessage:
    sender: str
    recipient: str  # agent ID or "*" for broadcast
    content: str
    msg_type: str = "chat"  # chat, status, task, request
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: float = field(default_factory=time.time)

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)

    @classmethod
    def from_json(cls, data: str) -> AgentMessage:
        return cls(**json.loads(data))

    @classmethod
    def from_dict(cls, d: dict) -> AgentMessage:
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})


class MessageBus:
    """Filesystem-backed message bus for inter-agent communication."""

    def __init__(self, bus_dir: Path) -> None:
        self.bus_dir = bus_dir
        self.bus_dir.mkdir(parents=True, exist_ok=True)

    def send(self, msg: AgentMessage) -> None:
        """Write a message as a JSON file."""
        filename = f"{msg.timestamp:.6f}_{msg.id}.json"
        path = self.bus_dir / filename
        path.write_text(msg.to_json(), encoding="utf-8")

    def receive(self, agent_id: str, since: float = 0) -> list[AgentMessage]:
        """Read messages addressed to agent_id (direct + broadcast) since timestamp."""
        messages = []
        for msg in self._read_all(since):
            if msg.recipient in (agent_id, "*"):
                messages.append(msg)
        return messages

    def get_all(self, since: float = 0) -> list[AgentMessage]:
        """Read all messages since timestamp."""
        return self._read_all(since)

    def _read_all(self, since: float = 0) -> list[AgentMessage]:
        messages = []
        if not self.bus_dir.exists():
            return messages
        for path in self.bus_dir.glob("*.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                msg = AgentMessage.from_dict(data)
                if msg.timestamp > since:
                    messages.append(msg)
            except (json.JSONDecodeError, KeyError, TypeError, OSError):
                continue
        messages.sort(key=lambda m: m.timestamp)
        return messages

    def clear(self) -> None:
        """Remove all message files."""
        if self.bus_dir.exists():
            for path in self.bus_dir.glob("*.json"):
                try:
                    path.unlink()
                except OSError:
                    pass
