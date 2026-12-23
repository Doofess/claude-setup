"""A settings file of another program's, JSON with comments and trailing commas (Windows Terminal's, VS Code's), changed in
place: what a change does not name stays byte for byte. Why not through json: it reads no comment, and a file written
anew would have lost them all."""
import json
import re
from typing import NamedTuple

BETWEEN = re.compile(r"(?:[\s\ufeff]|//[^\r\n]*|/\*.*?\*/)*+", re.DOTALL)
SCALAR = re.compile(r'"(?:[^"\\]|\\.)*+"|[^\s,:\[\]{}"/]+', re.DOTALL)


class Node(NamedTuple):
    """A value and where the text has it. For an object or a list: its items' nodes, by key or in order, where the last
    one starts, its key included, and ends, and whether a comma follows that."""

    start: int
    end: int
    value: object
    items: dict | list | None = None
    last: tuple = ()
    comma: bool = False


class Document:
    """The text of one file, which must be an object, or nothing but comments; ValueError, with the line, for any other."""

    def __init__(self, text):
        self.text = text
        if self._skip(0) == len(text):
            newline = self._newline()
            self.text += (newline if text.strip("\ufeff") and not text.endswith("\n") else "") + "{" + newline + "}" + newline
        self._parse()

    def get(self, *path):
        """The value the keys lead to, comments left out; None where there is none."""
        node = self._root
        for key in path:
            node = node.items.get(key) if isinstance(node.items, dict) else None
            if node is None:
                return None
        return node.value

    def put(self, value, *path):
        """Have the keys lead to value, with an object made for each key on the way that is missing."""
        node = self._root
        for at, key in enumerate(path):
            if not isinstance(node.items, dict):
                raise ValueError("%s is no object" % ".".join(path[:at]))
            if key not in node.items:
                for later in reversed(path[at + 1:]):
                    value = {later: value}
                self._add(node, value, json.dumps(key, ensure_ascii=False) + ": ")
                return
            node = node.items[key]
        if node.value != value:
            self._splice((node.start, node.end, json.dumps(value, ensure_ascii=False)))

    def append(self, value, *path):
        """Add value at the end of the list the keys lead to, which must be there."""
        node = self._root
        for key in path:
            node = node.items[key]
        self._add(node, value)

    def _add(self, holder, value, key=""):
        """Put `key value` last in the object or list holder. After the comments there, as each is about what is before it."""
        after = holder.last[1] if holder.items else holder.start + 1
        tail = self.text[after:holder.end - 1]
        at = after + len(tail.rstrip())
        if "\n" in tail:
            indent = self._indent(holder.last[0]) if holder.items else self._indent(holder.end - 1) + "    "
            lead, close = self._newline() + indent, ""
            item = json.dumps(value, ensure_ascii=False, indent=4).replace("\n", lead)
        else:
            lead, close = " ", "" if tail or holder.items else " "
            item = json.dumps(value, ensure_ascii=False)
        self._splice((after, after, "," if holder.items and not holder.comma else ""), (at, at, lead + key + item + close))

    def _splice(self, *changes):
        """Put each text in place of the span before it; the spans are in order."""
        for start, end, new in reversed(changes):
            self.text = self.text[:start] + new + self.text[end:]
        self._parse()

    def _newline(self):
        return "\r\n" if "\r\n" in self.text else "\n"

    def _indent(self, at):
        """The blanks that the line which holds the position starts with."""
        return re.compile("[ \t]*").match(self.text, self.text.rfind("\n", 0, at) + 1)[0]

    # ---- Reading ----
    def _parse(self):
        self._root = self._node(self._skip(0))
        end = self._skip(self._root.end)
        if end != len(self.text) or not isinstance(self._root.items, dict):
            self._stop(end)

    def _skip(self, at):
        return BETWEEN.match(self.text, at).end()

    def _stop(self, at):
        raise ValueError("no JSON object with comments: line %d" % (self.text.count("\n", 0, at) + 1))

    def _node(self, at):
        opening = self.text[at:at + 1]
        if not opening or opening not in "{[":
            return self._scalar(at)
        items, last, comma, here = {} if opening == "{" else [], (), True, self._skip(at + 1)
        while self.text[here:here + 1] != ("}" if opening == "{" else "]"):
            if not comma:
                self._stop(here)
            first = here
            if opening == "{":
                key = self._scalar(here)
                here = self._skip(key.end)
                if not isinstance(key.value, str) or self.text[here:here + 1] != ":":
                    self._stop(here)
                item = items[key.value] = self._node(self._skip(here + 1))  # of a key twice there, the last counts
            else:
                item = self._node(here)
                items.append(item)
            last, here = (first, item.end), self._skip(item.end)
            comma = self.text[here:here + 1] == ","
            if comma:
                here = self._skip(here + 1)
        value = {key: item.value for key, item in items.items()} if opening == "{" else [item.value for item in items]
        return Node(at, here + 1, value, items, last, comma)

    def _scalar(self, at):
        found = SCALAR.match(self.text, at)
        try:
            return Node(at, found.end(), json.loads(found[0], strict=False))
        except (AttributeError, ValueError):  # no match, or a word JSON lacks
            self._stop(at)
