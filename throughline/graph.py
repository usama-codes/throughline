"""Helpers for the engine's dumped graph."""


def owner(nodes: dict[str, dict], file: str, line: int) -> str:
    """The innermost function around a line, or the file itself."""
    around = [
        (node["end"] - node["start"], name)
        for name, node in nodes.items()
        if node["file"] == file and node["type"] in ("FUNCTION", "METHOD") and node["start"] <= line <= node["end"]
    ]
    return min(around)[1] if around else file
