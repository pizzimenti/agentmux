from __future__ import annotations

from textual.events import Key

# Mapping of Textual key names to terminal byte sequences
KEY_MAP: dict[str, bytes] = {
    # Arrow keys
    "up": b"\x1b[A",
    "down": b"\x1b[B",
    "right": b"\x1b[C",
    "left": b"\x1b[D",
    # Navigation
    "home": b"\x1b[H",
    "end": b"\x1b[F",
    "insert": b"\x1b[2~",
    "delete": b"\x1b[3~",
    "pageup": b"\x1b[5~",
    "pagedown": b"\x1b[6~",
    # Whitespace / control
    "escape": b"\x1b",
    "tab": b"\t",
    "shift+tab": b"\x1b[Z",
    "enter": b"\r",
    "backspace": b"\x7f",
    "space": b" ",
    # Function keys
    "f1": b"\x1bOP",
    "f2": b"\x1bOQ",
    "f3": b"\x1bOR",
    "f4": b"\x1bOS",
    "f5": b"\x1b[15~",
    "f6": b"\x1b[17~",
    "f7": b"\x1b[18~",
    "f8": b"\x1b[19~",
    "f9": b"\x1b[20~",
    "f10": b"\x1b[21~",
    "f11": b"\x1b[23~",
    "f12": b"\x1b[24~",
}

# Generate ctrl+a through ctrl+z
for i, ch in enumerate("abcdefghijklmnopqrstuvwxyz", start=1):
    KEY_MAP[f"ctrl+{ch}"] = bytes([i])


def key_to_bytes(event: Key) -> bytes | None:
    """Convert a Textual Key event to terminal byte sequence.

    Returns None if the key cannot be mapped (e.g., modifier-only keys).
    """
    key = event.key

    # Check direct mapping first
    if key in KEY_MAP:
        return KEY_MAP[key]

    # Single printable character
    if event.character and len(event.character) == 1:
        return event.character.encode("utf-8")

    # Multi-byte unicode character
    if event.character and len(event.character) > 0:
        return event.character.encode("utf-8")

    return None
