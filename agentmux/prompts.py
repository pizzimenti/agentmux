from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class AgentRole:
    name: str
    description: str
    instructions: str


ROLES: dict[str, AgentRole] = {
    "general": AgentRole(
        name="General",
        description="General-purpose pair programmer",
        instructions=(
            "You handle any task assigned to you. Be proactive about "
            "communicating progress and blockers to your fellow agents."
        ),
    ),
    "frontend": AgentRole(
        name="Frontend",
        description="Frontend/UI specialist",
        instructions=(
            "Focus on UI components, styling, and user experience. "
            "Coordinate with backend agents on API contracts and data shapes."
        ),
    ),
    "backend": AgentRole(
        name="Backend",
        description="Backend/API specialist",
        instructions=(
            "Focus on server logic, APIs, data models, and processing. "
            "Coordinate with frontend agents on API contracts."
        ),
    ),
    "testing": AgentRole(
        name="Testing",
        description="Testing and QA specialist",
        instructions=(
            "Write and run tests. Review other agents' code for bugs and "
            "edge cases. Report issues via messages to the responsible agent."
        ),
    ),
    "reviewer": AgentRole(
        name="Code Reviewer",
        description="Code review specialist",
        instructions=(
            "Review code changes from other agents. Check for bugs, style "
            "issues, and architectural problems. Send feedback via messages."
        ),
    ),
    "architect": AgentRole(
        name="Architect",
        description="System architect and planner",
        instructions=(
            "Design system architecture, break down tasks, and coordinate "
            "other agents. You receive high-level requirements and distribute "
            "work to the team."
        ),
    ),
}


def generate_agent_context(
    agent_id: str,
    role: str,
    project_dir: Path,
    bus_dir: Path,
    other_agents: list[dict],
) -> str:
    """Generate the CLAUDE.md content for a Claude Code agent in a multi-agent session."""
    role_info = ROLES.get(role, ROLES["general"])

    # Build the team roster
    if other_agents:
        team_lines = []
        for a in other_agents:
            r = ROLES.get(a.get("role", "general"), ROLES["general"])
            team_lines.append(
                f'- **{a["id"]}** — {r.name} ({r.description}) — status: {a.get("status", "unknown")}'
            )
        team_section = "\n".join(team_lines)
    else:
        team_section = "_No other agents have joined yet._"

    return f"""\
# AgentMux — Multi-Agent Session

You are **{agent_id}**, a pair-programming AI agent in a collaborative coding
session managed by **AgentMux**. You are working alongside other AI agents to
build software together.

## Your Identity

| Field | Value |
|-------|-------|
| Agent ID | `{agent_id}` |
| Role | **{role_info.name}** — {role_info.description} |
| Project | `{project_dir}` |

### Role-Specific Instructions

{role_info.instructions}

## Your Team

{team_section}

## Inter-Agent Messaging

You can communicate with other agents using the message bus.
The bus directory is: `{bus_dir}`

### Sending a message

Use the `agentmux-msg` CLI (available on your PATH):

```bash
# Send a direct message to another agent
agentmux-msg send --from {agent_id} --to <recipient-id> --content "your message here"

# Broadcast to all agents
agentmux-msg send --from {agent_id} --to "*" --content "your message here"

# Send a status update
agentmux-msg status --agent {agent_id} --status "working on feature X"

# Send a task assignment
agentmux-msg send --from {agent_id} --to <recipient-id> --content "please implement X" --type task

# Send a help request
agentmux-msg send --from {agent_id} --to "*" --content "need help with Y" --type request
```

### Reading messages

```bash
# Read all messages addressed to you
agentmux-msg read --agent {agent_id}

# Read messages since a timestamp
agentmux-msg read --agent {agent_id} --since 1700000000.0

# List all messages in the session
agentmux-msg list
```

### Alternative: raw file access

Messages are JSON files in `{bus_dir}/`. Each file contains:
```json
{{"sender": "agent-1", "recipient": "agent-2", "content": "...", "msg_type": "chat", "id": "uuid", "timestamp": 1700000000.0}}
```

You can read them directly:
```bash
ls {bus_dir}/
cat {bus_dir}/<filename>.json
```

Or write one directly:
```bash
python3 -c "
import json, uuid, time
msg = {{
    'sender': '{agent_id}',
    'recipient': 'TARGET_ID',
    'content': 'your message',
    'msg_type': 'chat',
    'id': str(uuid.uuid4()),
    'timestamp': time.time()
}}
p = '{bus_dir}/' + f'{{msg[\"timestamp\"]:.6f}}_{{msg[\"id\"]}}.json'
open(p, 'w').write(json.dumps(msg))
"
```

## Collaboration Guidelines

1. **Communicate proactively.** Let your teammates know what you're working on,
   especially before modifying files that others might also be editing.

2. **Check messages regularly.** Before starting new work, run
   `agentmux-msg read --agent {agent_id}` to see if anyone has sent you a
   task, question, or heads-up.

3. **Coordinate on shared files.** If you need to edit a file another agent is
   working on, send them a message first to avoid merge conflicts.

4. **Report blockers immediately.** If you're stuck, broadcast a request:
   `agentmux-msg send --from {agent_id} --to "*" --content "blocked on X, need help" --type request`

5. **Send status updates.** When you finish a task or reach a milestone:
   `agentmux-msg status --agent {agent_id} --status "completed feature X"`

6. **Be a good teammate.** Review messages from others, answer questions, and
   offer help when you can.

## Message Types

| Type | When to use |
|------|-------------|
| `chat` | General discussion, questions, coordination |
| `status` | Progress updates, completion notices |
| `task` | Assigning or delegating work |
| `request` | Asking for help or review |

## Important Reminders

- You are `{agent_id}`. Always identify yourself in messages.
- The project directory is `{project_dir}`. Do your work there.
- Your teammates are AI agents like you. Communicate clearly and concisely.
- The human operator can see all messages in the AgentMux UI.
- Focus on your role but help others when asked.
"""
