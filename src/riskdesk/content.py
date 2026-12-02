"""Match browser selections to the visible text of an owned Markdown message."""

from markdown_it import MarkdownIt
import ipaddress
from urllib.parse import urlsplit


def is_public_image_url(value: object) -> bool:
    """Allow public HTTPS image URLs for provider vision; never fetch them server-side."""
    if not isinstance(value, str) or len(value) > 2000 or any(
        c.isspace() or ord(c) < 32 or ord(c) == 127 for c in value
    ):
        return False
    try:
        parsed = urlsplit(value)
        host = (parsed.hostname or "").lower().rstrip(".")
        if (parsed.scheme != "https" or parsed.username or parsed.password
                or parsed.port not in {None, 443} or "\\" in value or not host):
            return False
        try:
            return ipaddress.ip_address(host).is_global
        except ValueError:
            return "." in host and not host.rsplit(".", 1)[-1].isdigit() and "%" not in host and not host.endswith(
                (".localhost", ".local", ".internal", ".test", ".invalid")
            )
    except ValueError:
        return False


def markdown_image_sources(markdown: str) -> set[str]:
    parser = MarkdownIt("commonmark", {"html": False}).enable(["table", "strikethrough"])
    return {
        child.attrGet("src")
        for token in parser.parse(markdown)
        for child in token.children or []
        if child.type == "image" and child.attrGet("src")
    }


def visible_text(markdown: str) -> str:
    parser = MarkdownIt("commonmark", {"html": False}).enable(["table", "strikethrough"])
    pieces = []
    for token in parser.parse(markdown):
        if token.type == "inline":
            for child in token.children or []:
                if child.type in {"text", "code_inline"}:
                    pieces.append(child.content)
                elif child.type in {"softbreak", "hardbreak"}:
                    pieces.append(" ")
            pieces.append(" ")
        elif token.type in {"code_block", "fence"}:
            pieces.extend([token.content, " "])
    return " ".join("".join(pieces).split())


def contains_visible_selection(markdown: str, selected: str) -> bool:
    normalized = " ".join(selected.split())
    return bool(normalized) and normalized in visible_text(markdown)
