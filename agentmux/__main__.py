from __future__ import annotations

import argparse
from pathlib import Path

from agentmux.app import AgentMuxApp
from agentmux.controller import _detect_shell


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="agentmux",
        description="AgentMux — multi-agent Claude Code terminal multiplexer",
    )
    parser.add_argument(
        "-n", "--agents",
        type=int,
        default=0,
        help="Number of Claude agents to spawn on startup (default: 0)",
    )
    parser.add_argument(
        "-d", "--dir",
        type=str,
        default=".",
        help="Project directory for agents to work in (default: cwd)",
    )
    parser.add_argument(
        "--cmd",
        type=str,
        default="claude",
        help=f"Command to run in each pane (default: claude). Use --cmd $SHELL to spawn {_detect_shell()} panes.",
    )
    args = parser.parse_args()

    app = AgentMuxApp(
        project_dir=Path(args.dir).resolve(),
        num_agents=args.agents,
        default_cmd=args.cmd,
    )
    app.run()


if __name__ == "__main__":
    main()
