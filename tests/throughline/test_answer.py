import json

import pytest

from throughline.ai import CannotAsk
from throughline.answer import MOST_LINES, MOST_LINES_OF_FILES, Excerpt, answer, gather_code, gather_files

SAVE = """\
import { check } from "./auth";

/** Saves a goal. */
export function save(ctx, goal) {
  const user = check(ctx);
  if (goal.amount <= 0) throw new Error("Too small");
  return ctx.db.insert("goals", goal);
}

export function unrelated() {}
"""
FILES = {
    "save.ts": SAVE,
    "auth.ts": "export function check(ctx) {\n  return ctx.user;\n}\n",
    "page.tsx": "\n".join(f"// {n}" for n in range(1, 20)) + "\nsave(ctx, goal);\n",
    "big.ts": "\n".join(f"line{n};" for n in range(1, 2001)),
}
GRAPH = {
    "nodes": {
        "save": {"file": "save.ts", "start": 4, "end": 8, "type": "FUNCTION"},
        "unrelated": {"file": "save.ts", "start": 10, "end": 10, "type": "FUNCTION"},
        "check": {"file": "auth.ts", "start": 1, "end": 3, "type": "FUNCTION"},
        "big": {"file": "big.ts", "start": 1, "end": 2000, "type": "FUNCTION"},
    },
    "edges": [{"src": "save", "dst": "check", "sites": [{"file": "save.ts", "line": 5, "column": 16}]}],
    "refs": [],
}


def gather(file="save.ts", line=6, graph=GRAPH, steps=(), effects=(), files=FILES):
    return gather_code({f: t.split("\n") for f, t in files.items()}, graph, file, line, list(steps), list(effects))


def test_reads_the_whole_function_and_its_comment_but_not_its_neighbours():
    code = gather()
    assert (code[0].file, code[0].start, code[0].end) == ("save.ts", 3, 8)


def test_adds_the_functions_it_calls():
    assert Excerpt("auth.ts", 1, 3, "used by this code") in gather()


def test_adds_what_trace_followed_across_the_network():
    graph = GRAPH | {"edges": []}
    steps = [{"to": {"file": "auth.ts", "line": 1}}, {"to": None}]
    assert Excerpt("auth.ts", 1, 3, "used by this code") in gather(graph=graph, steps=steps)


def test_adds_the_places_that_depend_on_it_but_not_tests():
    effects = [
        {"site": {"file": "page.tsx", "line": 20}, "distance": 1, "test": False},
        {"site": {"file": "auth.ts", "line": 1}, "distance": 1, "test": True},
    ]
    code = gather(graph=GRAPH | {"edges": []}, effects=effects)
    assert [(e.file, e.why) for e in code[1:]] == [("page.tsx", "uses this code")]
    assert code[1].start <= 20 <= code[1].end


def test_never_reads_a_file_it_was_not_given():
    steps = [{"to": {"file": ".env.local", "line": 1}}]
    assert ".env.local" not in {e.file for e in gather(steps=steps)}


def test_the_same_code_is_never_sent_twice():
    steps = [{"to": {"file": "auth.ts", "line": 1}}, {"to": {"file": "save.ts", "line": 4}}]
    code = gather(steps=steps)
    assert len(code) == 2


def test_a_huge_function_is_cut_around_the_line():
    (code,) = gather(file="big.ts", line=1000)
    assert code.start < 1000 < code.end
    assert code.end - code.start < 200


def test_without_a_line_it_reads_the_file():
    code = gather(line=None)
    assert (code[0].start, code[0].end) == (1, 11)
    assert code[1].file == "auth.ts"


def test_the_total_is_limited():
    files = FILES | {f"f{n}.ts": "x;\n" * 79 for n in range(30)}
    nodes = {f"f{n}": {"file": f"f{n}.ts", "start": 1, "end": 79, "type": "FUNCTION"} for n in range(30)}
    steps = [{"to": {"file": f"f{n}.ts", "line": 1}} for n in range(30)]
    code = gather(graph=GRAPH | {"nodes": GRAPH["nodes"] | nodes}, steps=steps, files=files)
    assert 5 < len(code) < 30
    assert sum(e.end - e.start + 1 for e in code) <= MOST_LINES


def test_picked_files_are_read_from_the_top_until_there_is_enough():
    lines = {"a.ts": ["x"] * 5000, "b.ts": ["x"] * 30, "c.ts": ["x"] * 790, "d.ts": ["x"] * 700, "e.ts": ["x"] * 9}
    code = gather_files(lines, list(lines))
    assert [(e.file, e.start, e.end) for e in code[:3]] == [("a.ts", 1, 800), ("b.ts", 1, 30), ("c.ts", 1, 790)]
    assert sum(e.end for e in code) <= MOST_LINES_OF_FILES


CODE = [Excerpt("save.ts", 3, 8, "the code asked about"), Excerpt("auth.ts", 1, 3, "used by this code")]


def told(reply, code=CODE):
    lines = {f: t.split("\n") for f, t in FILES.items()}
    return answer("why?", "save.ts", 6, code, lines, lambda prompt, schema: json.dumps(reply))


def claim(text="It refuses small amounts.", line=4, quote="goal.amount <= 0"):
    return {"text": text, "line": line, "quote": quote}


def test_each_statement_links_to_the_line_it_cites():
    result = told({"statements": [claim(), claim("It reads the user.", 8, "return ctx.user")], "missing": ""})
    assert [(s["text"], s["site"]) for s in result["statements"]] == [
        ("It refuses small amounts.", {"file": "save.ts", "line": 6}),
        ("It reads the user.", {"file": "auth.ts", "line": 2}),
    ]
    assert result["statements"][0]["code"] == 'if (goal.amount <= 0) throw new Error("Too small");'
    assert result["dropped"] == 0


@pytest.mark.parametrize(
    "bad", [claim(line=0), claim(line=99), claim(line=5), claim(quote="amount > 5"), claim(quote=" ")]
)
def test_a_statement_whose_line_or_quote_is_wrong_is_dropped_and_counted(bad):
    result = told({"statements": [bad, claim()], "missing": ""})
    assert (len(result["statements"]), result["dropped"]) == (1, 1)


def test_spacing_in_a_quote_does_not_matter():
    assert told({"statements": [claim(quote="goal.amount  <=0")], "missing": ""})["dropped"] == 0


def test_says_what_the_code_does_not_show_and_what_was_read():
    result = told({"statements": [], "missing": "The code does not say why."})
    assert result["missing"] == "The code does not say why."
    assert result["read"][1] == {"file": "auth.ts", "start": 1, "end": 3, "why": "used by this code"}


def test_the_ai_sees_every_line_numbered():
    seen = []

    def ask(prompt, schema):
        seen.append(prompt)
        return '{"statements": [], "missing": "x"}'

    answer("why?", "save.ts", 6, CODE, {f: t.split("\n") for f, t in FILES.items()}, ask)
    assert "4| " + SAVE.split("\n")[5] in seen[0]
    assert "8|   return ctx.user;" in seen[0]
    assert "unrelated" not in seen[0]


@pytest.mark.parametrize(
    "reply", ["", "[]", "{}", '{"statements": [1], "missing": ""}', '{"statements": [], "missing": 3}']
)
def test_an_unreadable_answer_is_an_error(reply):
    with pytest.raises(CannotAsk):
        answer("why?", "save.ts", 6, CODE, {f: t.split("\n") for f, t in FILES.items()}, lambda *_: reply)
