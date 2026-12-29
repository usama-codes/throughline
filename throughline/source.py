"""Read the text and options a TypeScript expression can produce, without running it.

A value is a tuple of parts: literal text, a parameter still to be filled in by
the caller, or UNKNOWN. An expression with a choice in it has several values.
"""

from dataclasses import dataclass
from itertools import product
from pathlib import Path

import tree_sitter_typescript
from tree_sitter import Language, Node, Parser

TS = Language(tree_sitter_typescript.language_typescript())
TSX = Language(tree_sitter_typescript.language_tsx())

FUNCTIONS = {
    "function_declaration",
    "function_expression",
    "generator_function_declaration",
    "arrow_function",
    "method_definition",
}
SCOPES = {"statement_block", "program", "switch_body", "for_statement", "for_in_statement", "catch_clause"}
WRAPPERS = {"parenthesized_expression", "as_expression", "satisfies_expression", "non_null_expression"}
MAX_VALUES = 32


class Unknown:
    def __repr__(self) -> str:
        return "UNKNOWN"


UNKNOWN = Unknown()


@dataclass(frozen=True)
class Param:
    """Parameter *index* of the function starting at byte *function* of *file*, read as text or as fetch options."""

    file: str
    function: int
    index: int
    options: bool


Part = str | Param | Unknown
Value = tuple[Part, ...]


class Source:
    """One parsed TypeScript file."""

    def __init__(self, root: Path, file: str):
        self.file = file
        self.content = (root / file).read_bytes()
        self.lines = self.content.split(b"\n")
        self.tree = Parser(TS if file.endswith(".ts") else TSX).parse(self.content)

    def nodes(self, *types: str) -> list[Node]:
        found, stack = [], [self.tree.root_node]
        while stack:
            node = stack.pop()
            if node.type in types:
                found.append(node)
            stack.extend(reversed(node.children))
        return found

    def call_at(self, line: int, column: int) -> Node | None:
        """The call whose callee holds the name at this 1-based position."""
        prefix = self.lines[line - 1].decode(errors="replace")[: column - 1]
        point = (line - 1, len(prefix.encode()))
        node = self.tree.root_node.descendant_for_point_range(point, point)
        while node is not None:
            callee = node.child_by_field_name("function") if node.type == "call_expression" else None
            if callee is not None and callee.start_point <= point < callee.end_point:
                return node
            node = node.parent
        return None

    def function_at(self, start: int) -> Node:
        return next(n for n in self.nodes(*FUNCTIONS) if n.start_byte == start)

    def text(self, node: Node | None, seen: frozenset[str] = frozenset()) -> list[Value]:
        """The strings *node* can evaluate to."""
        if node is None:
            return [(UNKNOWN,)]
        if node.type in WRAPPERS:
            return self.text(node.named_children[0], seen)
        if node.type == "string":
            return [("".join(decode(c) for c in node.named_children),)]
        if node.type == "number":
            return [(decode(node),)]
        if node.type == "template_string":
            pieces = [
                self.text(c.named_children[0], seen) if c.type == "template_substitution" else [(decode(c),)]
                for c in node.named_children
            ]
            return _join(pieces)
        if node.type == "ternary_expression":
            return _either(self.text(part(node, side), seen) for side in ("consequence", "alternative"))
        if node.type == "binary_expression":
            left, right = part(node, "left"), part(node, "right")
            operator = decode(part(node, "operator"))
            if operator == "+":
                return _join([self.text(left, seen), self.text(right, seen)])
            if operator in ("||", "??"):
                return _either([self.text(left, seen), self.text(right, seen)])
        if node.type == "identifier":
            return self._variable(node, seen, options=False)
        return [(UNKNOWN,)]

    def options(self, node: Node | None, seen: frozenset[str] = frozenset()) -> list[Value]:
        """What a fetch options object says about `method`, in the order it is written; the last one wins."""
        if node is None or node.type in ("undefined", "null"):
            return [()]
        if node.type in WRAPPERS:
            return self.options(node.named_children[0], seen)
        if node.type == "ternary_expression":
            return _either(self.options(part(node, side), seen) for side in ("consequence", "alternative"))
        if node.type == "binary_expression" and decode(part(node, "operator")) in ("||", "??"):
            return _either(self.options(part(node, side), seen) for side in ("left", "right"))
        if node.type == "identifier":
            return self._variable(node, seen, options=True)
        if node.type == "object":
            pieces: list[list[Value]] = []
            for child in node.named_children:
                if child.type == "spread_element":
                    pieces.append(self.options(child.named_children[0], seen))
                elif child.type == "pair" and decode(part(child, "key")).strip("\"'") == "method":
                    pieces.append(self.text(child.child_by_field_name("value"), seen))
                elif child.type == "shorthand_property_identifier" and decode(child) == "method":
                    pieces.append(self._variable(child, seen, options=False))
            return _join(pieces, merge=False)
        return [(UNKNOWN,)]

    def argument(self, call: Node, param: Param, callee: "Source") -> list[Value]:
        """What *call* passes for *param* of a function in *callee*, or that parameter's default."""
        arguments = [a for a in part(call, "arguments").named_children if a.type != "comment"]
        if any(a.type == "spread_element" for a in arguments[: param.index + 1]):
            return [(UNKNOWN,)]
        if param.index < len(arguments):
            given = arguments[param.index]
            return self.options(given) if param.options else self.text(given)
        default = _parameters(callee.function_at(param.function))[param.index].child_by_field_name("value")
        return callee.options(default) if param.options else callee.text(default)

    def _variable(self, use: Node, seen: frozenset[str], options: bool) -> list[Value]:
        name = decode(use)
        read = self.options if options else self.text
        if name in seen:
            return [(UNKNOWN,)]
        seen = seen | {name}
        scope = use.parent
        while scope is not None:
            if scope.type in FUNCTIONS:
                for index, parameter in enumerate(_parameters(scope)):
                    pattern = parameter.child_by_field_name("pattern") or parameter
                    if pattern.type == "identifier" and decode(pattern) == name:
                        start: list[Value] = [(Param(self.file, scope.start_byte, index, options),)]
                        return self._reassigned(start, name, scope, seen, options)
                    if pattern.type != "identifier" and _binds(pattern, name):
                        return [(UNKNOWN,)]
            if scope.type in SCOPES:
                for declarator in _declarators(scope):
                    target = part(declarator, "name")
                    if target.type == "identifier" and decode(target) == name:
                        value = declarator.child_by_field_name("value")
                        return self._reassigned(read(value, seen) if value else [], name, scope, seen, options)
                    if target.type != "identifier" and _binds(target, name):
                        return [(UNKNOWN,)]
                if scope.type in ("for_in_statement", "catch_clause") and _binds(scope.named_children[0], name):
                    return [(UNKNOWN,)]
            scope = scope.parent
        return [(UNKNOWN,)]

    def _reassigned(
        self, values: list[Value], name: str, scope: Node, seen: frozenset[str], options: bool
    ) -> list[Value]:
        """Add what later `name = ...` and `name += ...` in *scope* can turn *values* into."""
        stack = [scope]
        while stack:
            node = stack.pop()
            stack.extend(reversed(node.children))
            if node.type not in ("assignment_expression", "augmented_assignment_expression"):
                continue
            if decode(part(node, "left")) != name:
                continue
            right = part(node, "right")
            if options:
                values = _either([values, self.options(right, seen)])
            elif node.type == "assignment_expression":
                values = _either([values, self.text(right, seen)])
            else:
                values = _either([values, _join([values, self.text(right, seen)])])
        return values or [(UNKNOWN,)]


def decode(node: Node) -> str:
    return (node.text or b"").decode(errors="replace")


def part(node: Node, field: str) -> Node:
    """The child the grammar always gives this kind of node."""
    found = node.child_by_field_name(field)
    if found is None:
        raise ValueError(f"{node.type} has no {field}")
    return found


def _parameters(function: Node) -> list[Node]:
    single = function.child_by_field_name("parameter")
    if single is not None:
        return [single]
    listed = function.child_by_field_name("parameters")
    return [p for p in listed.named_children if p.type != "comment"] if listed is not None else []


def _declarators(scope: Node) -> list[Node]:
    found = []
    for child in scope.named_children:
        if child.type == "export_statement":
            child = child.child_by_field_name("declaration") or child
        if child.type in ("lexical_declaration", "variable_declaration"):
            found += [c for c in child.named_children if c.type == "variable_declarator"]
    return found


def _binds(pattern: Node, name: str) -> bool:
    if pattern.type in ("identifier", "shorthand_property_identifier_pattern") and decode(pattern) == name:
        return True
    return any(_binds(c, name) for c in pattern.named_children)


def _tidy(value: Value) -> Value:
    """Merge neighbouring text and drop everything after a `?`, which never affects routing."""
    parts: list[Part] = []
    for part in value:
        if parts and isinstance(parts[-1], str):
            if "?" in parts[-1]:
                break
            if isinstance(part, str):
                parts[-1] += part
                continue
        parts.append(part)
    if parts and isinstance(parts[-1], str) and "?" in parts[-1]:
        parts[-1] = parts[-1].split("?")[0] + "?"
    return tuple(parts)


def _join(pieces: list[list[Value]], merge: bool = True) -> list[Value]:
    joined: list[Value] = [()]
    for piece in pieces:
        grown = [a + b for a, b in product(joined, piece)]
        joined = _either([[_tidy(v) for v in grown] if merge else grown])
    return joined


def _either(groups) -> list[Value]:
    values = list(dict.fromkeys(v for group in groups for v in group))
    return values if len(values) <= MAX_VALUES else [(UNKNOWN,)]


def fill(value: Value, replacements: dict[Param, Value], merge: bool) -> Value:
    """*value* with each parameter in *replacements* swapped for what the caller passed."""
    filled: Value = ()
    for part in value:
        filled += replacements[part] if isinstance(part, Param) and part in replacements else (part,)
    return _tidy(filled) if merge else filled
