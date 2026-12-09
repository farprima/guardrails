import pytest

from guardrails.scan import comments, has_comment_syntax


def texts(path, source):
    return [(c.start, c.end, c.text) for c in comments(path, source)]


@pytest.mark.parametrize(
    ("path", "source", "expected"),
    [
        ("a.py", "x = 1  # set x\n", [(1, 1, "# set x")]),
        ("a.py", 'def f():\n    """Does f."""\n    return 1\n', [(2, 2, "Does f.")]),
        ("a.sh", "echo hi\n# say hi\n", [(2, 2, "# say hi")]),
        ("a.ts", "const a = 1 // one\n", [(1, 1, "// one")]),
        ("a.go", "/* block\n   comment */\nfunc f() {}\n", [(1, 2, "/* block\n   comment */")]),
        ("a.css", "a { color: red; } /* red */\n", [(1, 1, "/* red */")]),
        ("a.yml", "on: push # trigger\n", [(1, 1, "# trigger")]),
        ("a.sql", "select 1; -- one\n", [(1, 1, "-- one")]),
        ("Dockerfile", "# base\nFROM alpine\n", [(1, 1, "# base")]),
        ("a.php", "<?php\n# note\n", [(2, 2, "# note")]),
        (
            "a.svelte",
            "<!-- note -->\n<script>\nlet a = 1 // one\n</script>\n",
            [(1, 1, "<!-- note -->"), (3, 3, "// one")],
        ),
    ],
)
def test_comments_found(path, source, expected):
    assert texts(path, source) == expected


@pytest.mark.parametrize(
    ("path", "source"),
    [
        ("a.py", 'url = "http://x#y"\ns = f"{a} # not"\n'),
        ("a.sh", "echo \"$#\" ${#x} '#' a#b\n"),
        ("a.sh", "cat <<'EOF'\n# not a comment\nEOF\n"),
        ("a.ts", "const u = 'http://x'\nconst t = `a\n// b`\n"),
        ("a.rs", "fn f<'a>(x: &'a str) -> &'a str { x }\n"),
        ("a.php", "<?php\n#[Attribute]\nclass A {}\n"),
        ("a.css", "a { background: url(//cdn.x/a.png); color: #fff; }\n"),
        ("a.yml", "color: '#fff'\nissue: a#1\n"),
    ],
)
def test_code_is_not_a_comment(path, source):
    assert texts(path, source) == []


def test_lines_after_a_multiline_string_keep_their_numbers():
    assert texts("a.ts", "const t = `a\nb`\n// c\n") == [(3, 3, "// c")]


def test_broken_python_falls_back_to_hash_scan():
    assert texts("a.py", "def (:\n# note\n") == [(2, 2, "# note")]


def test_languages_without_comment_syntax():
    assert not has_comment_syntax("notes.md")
    assert not has_comment_syntax("data.json")
    assert has_comment_syntax("Dockerfile.prod")
    assert has_comment_syntax("Makefile")
