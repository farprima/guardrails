from __future__ import annotations

import ast
import io
import re
import tokenize
from dataclasses import dataclass
from pathlib import PurePath


@dataclass(frozen=True)
class Comment:
    start: int
    end: int
    text: str


@dataclass(frozen=True)
class Syntax:
    line: re.Pattern
    blocks: tuple[tuple[str, str], ...] = ()
    quotes: str = "'\""
    multiline_quotes: str = ""
    heredocs: bool = False


HASH = Syntax(re.compile(r"(?<!\S)#"))
SHELL = Syntax(re.compile(r"(?<!\S)#"), heredocs=True)
C_LIKE = Syntax(re.compile(r"(?<!:)//"), (("/*", "*/"),), "'\"`", "`")
RUST = Syntax(re.compile(r"//"), (("/*", "*/"),), '"')
CSS = Syntax(re.compile(r"(?!)"), (("/*", "*/"),))
PHP = Syntax(re.compile(r"(?<!:)//|#(?!\[)"), (("/*", "*/"),))
SQL = Syntax(re.compile(r"--"), (("/*", "*/"),), "'")
LUA = Syntax(re.compile(r"--"), (("--[[", "]]"),))
MARKUP = Syntax(re.compile(r"(?!)"), (("<!--", "-->"),), "")

BY_SUFFIX = {
    suffix: syntax
    for syntax, suffixes in [
        (SHELL, ".sh .bash .zsh"),
        (HASH, ".rb .yml .yaml .toml .pl .r .mk"),
        (C_LIKE, ".js .jsx .ts .tsx .mjs .cjs .mts .cts .go .java .kt .kts .swift .c .h .cc .cpp .hpp"),
        (C_LIKE, ".cs .dart .scala .groovy .gradle .proto .scss .less"),
        (RUST, ".rs"),
        (CSS, ".css"),
        (PHP, ".php"),
        (SQL, ".sql"),
        (LUA, ".lua"),
    ]
    for suffix in suffixes.split()
}
BY_NAME = {"Makefile": HASH, "makefile": HASH, "GNUmakefile": HASH, "Dockerfile": HASH}
MARKUP_SUFFIXES = {".html", ".htm", ".svelte", ".vue"}
EMBEDDED = re.compile(r"<(script|style)\b[^>]*>(.*?)</\1\s*>", re.S | re.I)
HEREDOC = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")


def has_comment_syntax(path: str) -> bool:
    p = PurePath(path)
    return (
        p.suffix in (".py", ".pyi")
        or p.suffix.lower() in BY_SUFFIX
        or p.suffix.lower() in MARKUP_SUFFIXES
        or p.name in BY_NAME
        or p.name.startswith("Dockerfile.")
    )


def comments(path: str, text: str) -> list[Comment]:
    p = PurePath(path)
    suffix = p.suffix.lower()
    if p.suffix in (".py", ".pyi"):
        return python_comments(text)
    if suffix in MARKUP_SUFFIXES:
        return markup_comments(text)
    syntax = BY_SUFFIX.get(suffix) or BY_NAME.get(p.name)
    if syntax is None and p.name.startswith("Dockerfile."):
        syntax = HASH
    return scan(text, syntax) if syntax else []


def python_comments(text: str) -> list[Comment]:
    try:
        found = [
            Comment(tok.start[0], tok.start[0], tok.string)
            for tok in tokenize.generate_tokens(io.StringIO(text).readline)
            if tok.type == tokenize.COMMENT
        ]
        tree = ast.parse(text)
    except (tokenize.TokenError, SyntaxError, ValueError):
        return scan(text, HASH)
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            found.append(Comment(node.lineno, node.end_lineno or node.lineno, node.value.value))
    return sorted(found, key=lambda c: c.start)


def markup_comments(text: str) -> list[Comment]:
    found = scan(text, MARKUP)
    for match in EMBEDDED.finditer(text):
        offset = text.count("\n", 0, match.start(2))
        inner = scan(match.group(2), C_LIKE if match.group(1).lower() == "script" else CSS)
        found += [Comment(c.start + offset, c.end + offset, c.text) for c in inner]
    return sorted(found, key=lambda c: c.start)


def scan(text: str, syntax: Syntax) -> list[Comment]:
    found: list[Comment] = []
    i, line, n = 0, 1, len(text)
    while i < n:
        char = text[i]
        if char == "\n":
            line += 1
            i += 1
            continue
        if syntax.heredocs and text.startswith("<<", i) and not text.startswith("<<<", i):
            match = HEREDOC.match(text, i)
            if match:
                end = heredoc_end(text, match.end(), match.group(2))
                line += text.count("\n", i, end)
                i = end
                continue
        block = next(((o, c) for o, c in syntax.blocks if text.startswith(o, i)), None)
        if block:
            close = text.find(block[1], i + len(block[0]))
            end = n if close < 0 else close + len(block[1])
            body = text[i:end]
            found.append(Comment(line, line + body.count("\n"), body))
            line += body.count("\n")
            i = end
            continue
        if syntax.line.match(text, i):
            newline = text.find("\n", i)
            end = n if newline < 0 else newline
            found.append(Comment(line, line, text[i:end]))
            i = end
            continue
        if char in syntax.quotes:
            end = string_end(text, i, char in syntax.multiline_quotes)
            line += text.count("\n", i, end)
            i = end
            continue
        i += 1
    return found


def string_end(text: str, start: int, multiline: bool) -> int:
    quote, j, n = text[start], start + 1, len(text)
    while j < n:
        char = text[j]
        if char == "\\":
            j += 2
            continue
        if char == quote:
            return j + 1
        if char == "\n" and not multiline:
            return j
        j += 1
    return n


def heredoc_end(text: str, start: int, word: str) -> int:
    newline = text.find("\n", start)
    while newline >= 0:
        following = text.find("\n", newline + 1)
        end = len(text) if following < 0 else following
        if text[newline + 1 : end].strip() == word:
            return end
        newline = following
    return len(text)
