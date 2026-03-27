from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class AgentInfo:
    id: str
    role: str = "general"
    working_dir: str = "."
    status: str = "starting"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> AgentInfo:
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})


class AgentRegistry:
    """Tracks active agents in a JSON file."""

    def __init__(self, registry_path: Path) -> None:
        self.registry_path = registry_path
        self._agents: dict[str, AgentInfo] = {}
        self.load()

    def register(self, agent: AgentInfo) -> None:
        self._agents[agent.id] = agent
        self.save()

    def unregister(self, agent_id: str) -> None:
        self._agents.pop(agent_id, None)
        self.save()

    def get(self, agent_id: str) -> AgentInfo | None:
        return self._agents.get(agent_id)

    def get_all(self) -> list[AgentInfo]:
        return list(self._agents.values())

    def update_status(self, agent_id: str, status: str) -> None:
        if agent_id in self._agents:
            self._agents[agent_id].status = status
            self.save()

    def save(self) -> None:
        self.registry_path.parent.mkdir(parents=True, exist_ok=True)
        data = [a.to_dict() for a in self._agents.values()]
        self.registry_path.write_text(
            json.dumps(data, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def load(self) -> None:
        if not self.registry_path.exists():
            self._agents = {}
            return
        try:
            data = json.loads(self.registry_path.read_text(encoding="utf-8"))
            self._agents = {}
            for item in data:
                agent = AgentInfo.from_dict(item)
                self._agents[agent.id] = agent
        except (json.JSONDecodeError, OSError):
            self._agents = {}
