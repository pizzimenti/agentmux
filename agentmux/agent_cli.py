"""CLI tool for agents to send/read messages via the AgentMux message bus.

Usage:
    agentmux-msg send --from agent-1 --to agent-2 --content "hello" [--type chat]
    agentmux-msg read --agent agent-1 [--since TIMESTAMP]
    agentmux-msg list [--since TIMESTAMP]
    agentmux-msg status --agent agent-1 --status "working on X"
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import uuid
from pathlib import Path


def _get_bus_dir() -> Path:
    """Resolve the bus directory from env or default."""
    raw = os.environ.get("AGENTMUX_BUS_DIR", "")
    if raw:
        bus = Path(raw)
    else:
        # Fall back to scanning /tmp for an active session
        bus = Path("/tmp/agentmux/messages")
    bus.mkdir(parents=True, exist_ok=True)
    return bus


def _write_message(bus_dir: Path, sender: str, recipient: str, content: str, msg_type: str = "chat") -> None:
    msg = {
        "sender": sender,
        "recipient": recipient,
        "content": content,
        "msg_type": msg_type,
        "id": str(uuid.uuid4()),
        "timestamp": time.time(),
    }
    filename = f"{msg['timestamp']:.6f}_{msg['id']}.json"
    path = bus_dir / filename
    path.write_text(json.dumps(msg, ensure_ascii=False), encoding="utf-8")
    print(f"Message sent: {sender} -> {recipient} [{msg_type}]")


def _read_messages(bus_dir: Path, agent_id: str | None, since: float = 0) -> list[dict]:
    messages = []
    if not bus_dir.exists():
        return messages
    for path in sorted(bus_dir.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("timestamp", 0) <= since:
                continue
            if agent_id is not None and data.get("recipient") not in (agent_id, "*"):
                continue
            messages.append(data)
        except (json.JSONDecodeError, OSError):
            continue
    return messages


def _format_message(msg: dict) -> str:
    ts = time.strftime("%H:%M:%S", time.localtime(msg.get("timestamp", 0)))
    sender = msg.get("sender", "?")
    recipient = msg.get("recipient", "?")
    msg_type = msg.get("msg_type", "chat")
    content = msg.get("content", "")
    arrow = "-> *" if recipient == "*" else f"-> {recipient}"
    return f"[{ts}] ({msg_type}) {sender} {arrow}: {content}"


def cmd_send(args: argparse.Namespace) -> None:
    bus_dir = _get_bus_dir()
    _write_message(bus_dir, args.sender, args.recipient, args.content, args.msg_type)


def cmd_read(args: argparse.Namespace) -> None:
    bus_dir = _get_bus_dir()
    messages = _read_messages(bus_dir, args.agent, args.since)
    if not messages:
        print(f"No messages for {args.agent}.")
        return
    for msg in messages:
        print(_format_message(msg))


def cmd_list(args: argparse.Namespace) -> None:
    bus_dir = _get_bus_dir()
    messages = _read_messages(bus_dir, None, args.since)
    if not messages:
        print("No messages.")
        return
    for msg in messages:
        print(_format_message(msg))


def cmd_status(args: argparse.Namespace) -> None:
    bus_dir = _get_bus_dir()
    _write_message(bus_dir, args.agent, "*", args.status, "status")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="agentmux-msg",
        description="AgentMux inter-agent message CLI",
    )
    subparsers = parser.add_subparsers(dest="command")

    # send
    p_send = subparsers.add_parser("send", help="Send a message to another agent")
    p_send.add_argument("--from", dest="sender", required=True, help="Your agent ID")
    p_send.add_argument("--to", dest="recipient", required=True, help='Target agent ID or "*" for broadcast')
    p_send.add_argument("--content", required=True, help="Message content")
    p_send.add_argument("--type", dest="msg_type", default="chat", help="Message type: chat, status, task, request")

    # read
    p_read = subparsers.add_parser("read", help="Read messages addressed to you")
    p_read.add_argument("--agent", required=True, help="Your agent ID")
    p_read.add_argument("--since", type=float, default=0, help="Only show messages after this timestamp")

    # list
    p_list = subparsers.add_parser("list", help="List all messages")
    p_list.add_argument("--since", type=float, default=0, help="Only show messages after this timestamp")

    # status
    p_status = subparsers.add_parser("status", help="Send a status update (broadcasts to all)")
    p_status.add_argument("--agent", required=True, help="Your agent ID")
    p_status.add_argument("--status", required=True, help="Status message")

    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        sys.exit(1)

    handlers = {
        "send": cmd_send,
        "read": cmd_read,
        "list": cmd_list,
        "status": cmd_status,
    }
    handlers[args.command](args)


if __name__ == "__main__":
    main()
