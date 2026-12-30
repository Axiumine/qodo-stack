"""Read PR-Agent's review YAML and remove single comments from it, or add some, without writing the rest of it anew.

    review = read(content)          # the text of the model's answer, with or without its ```yaml fence
    review.issues                   # the entries of review.key_issues_to_review, every value as text
    review.without({1})             # the same text without the second entry, or None when that cannot be done safely
    review.with_entries({1: e})     # the same text with the entry `e` after the second one, or None

The dispatcher needs nothing beyond the standard library (and psycopg for the audit log), so this does not use PyYAML, although a
host may well have it. It reads only the part of YAML that such answers are written in: block mappings and lists, block scalars
(| and >), quoted and plain scalars, and the empty [] and {}. Whatever else it meets (anchors, tags, comments, filled flow
collections, a repeated key, a tab where YAML indents) makes the answer unreadable, and an unreadable answer is left as it is: a
comment is then kept, never lost. Every scalar is read as text, as PyYAML's BaseLoader does.
"""

from __future__ import annotations

import copy
import re

LIST_KEY = "key_issues_to_review"
MAX_DEPTH = 8
MAX_CHARS = 1 << 20                  # far above any answer a model gives within its max_tokens
# What a YAML reader takes as text. A carriage return and the other line breaks of YAML (NEL, U+2028, U+2029) are left out on purpose.
UNREADABLE_CHAR = re.compile("[^\t\n\x20-\x7e\xa0-\u2027\u202a-\ud7ff\ue000-\ufefe\uff00-\ufffd\U00010000-\U0010ffff]")
# a plain key, or a quoted one without escapes
KEY = re.compile(r"""(?:"([^"\\]*)"|'([^']*)'|([A-Za-z_][A-Za-z0-9_\[\]-]*)):(?: +|$)""")
BLOCK_HEADER = re.compile(r"([|>])(?:([+-])([1-9])?|([1-9])([+-])?)? *")
PLAIN_STOP = re.compile(r":(?: |$)| #|\t")          # inside a plain scalar: another mapping, a comment, a tab
PLAIN_FIRST = set("?:,[]{}#&*!|>'\"%@`")
ESCAPES = {"0": "\0", "a": "\x07", "b": "\x08", "t": "\t", "\t": "\t", "n": "\n", "v": "\x0b", "f": "\x0c", "r": "\r", "e": "\x1b",
           " ": " ", '"': '"', "\\": "\\", "/": "/", "N": "\x85", "_": "\xa0", "L": "\u2028", "P": "\u2029"}
HEX_ESCAPES = {"x": 2, "u": 4, "U": 8}


class Unreadable(ValueError):
    pass


class _Reader:
    """Lines (each with its "\\n", the last one maybe without) -> nested dicts, lists and strings. `i` is the next line to read."""

    def __init__(self, lines):
        self.lines = lines
        self.i = 0
        self.list_key_line = None          # the line of `review.key_issues_to_review:`
        self.spans = []                    # [first line, line after the last] of each entry of that list

    def peek(self):
        """(line number, indent, text) of the next line that is not blank, or None."""
        for n in range(self.i, len(self.lines)):
            line = self.lines[n].rstrip("\n")
            text = line.lstrip(" ")
            if not text:
                continue
            if text[0] in "\t#":
                raise Unreadable("a comment, or a tab in the indentation")
            return n, len(line) - len(text), text
        return None

    @staticmethod
    def is_entry(text):
        return text == "-" or text.startswith("- ")

    def document(self):
        first = self.peek()
        if first is None or first[1] != 0:
            raise Unreadable("no mapping at the top")
        doc = self.mapping(0, ())
        if self.peek() is not None:
            raise Unreadable("something follows the document")
        return doc

    def mapping(self, column, path, first=None):
        """The mapping whose keys start at `column`. `first`: (line, text) of a key that follows the "- " of a list entry."""
        if len(path) > MAX_DEPTH:
            raise Unreadable("nested too deeply")
        out = {}
        while True:
            if first is not None:
                (n, text), first = first, None
            else:
                nxt = self.peek()
                if nxt is None or nxt[1] < column or (nxt[1] == column and self.is_entry(nxt[2])):
                    return out
                n, indent, text = nxt
                if indent != column:
                    raise Unreadable("indentation")
            found = KEY.match(text)
            if not found:
                raise Unreadable("not a key")
            key = next(g for g in found.groups() if g is not None)
            if key in out:
                raise Unreadable("a key is there twice")
            self.i = n + 1
            if path == ("review",) and key == LIST_KEY:
                self.list_key_line = n
            out[key] = self.value(text[found.end():].rstrip(" "), column, path + (key,), n)

    def sequence(self, column, path):
        out = []
        starts = []
        while True:
            nxt = self.peek()
            if nxt is None or nxt[1] < column or (nxt[1] == column and not self.is_entry(nxt[2])):
                break
            n, indent, text = nxt
            if indent != column:
                raise Unreadable("indentation")
            starts.append(n)
            self.i = n + 1
            after = text[1:].lstrip(" ")
            inner = column + len(text) - len(after)
            if after and KEY.match(after):
                out.append(self.mapping(inner, path + (len(out),), (n, after)))
            elif self.is_entry(after):
                raise Unreadable("a list in a list")
            else:
                out.append(self.value(after.rstrip(" "), column, path + (len(out),), n))
        if path == ("review", LIST_KEY):
            last = self.peek()
            end = len(self.lines) if last is None else last[0]
            self.spans = list(zip(starts, starts[1:] + [end]))
        return out

    def value(self, rest, column, path, n):
        """What follows a key or a "- " at `column` on line `n`: `rest` of that line, and the lines after it that belong to it."""
        if rest.startswith(("|", ">")):
            return self.block(rest, column)
        if rest:
            return self.flow(rest, column, n)
        nxt = self.peek()
        if nxt is None:
            return ""
        line, indent, text = nxt
        if self.is_entry(text) and (indent > column or (indent == column and isinstance(path[-1], str))):
            return self.sequence(indent, path)
        if indent <= column:
            return ""
        if KEY.match(text):
            return self.mapping(indent, path)
        self.i = line + 1
        return self.flow(text.rstrip(" "), column, line)

    def flow(self, rest, column, n):
        if rest in ("[]", "{}"):
            return [] if rest == "[]" else {}
        if rest[0] in "\"'":
            return self.quoted(rest[0], n)
        return self.plain(rest, column)

    def plain(self, rest, column):
        if rest[0] in PLAIN_FIRST or (rest[0] == "-" and rest[1:2] in ("", " ")) or PLAIN_STOP.search(rest):
            raise Unreadable("not a plain value")
        out, blank = [rest], 0
        n = self.i
        while n < len(self.lines):
            line = self.lines[n].rstrip("\n")
            text = line.strip(" ")
            if not text:
                blank += 1
            elif len(line) - len(line.lstrip(" ")) <= column:
                break
            else:
                if text[0] in "#\t" or PLAIN_STOP.search(text):
                    raise Unreadable("not a plain value")
                out.append("\n" * blank if blank else " ")
                out.append(text)
                blank = 0
                self.i = n + 1
            n += 1
        return "".join(out)

    def quoted(self, quote, n):
        """The quoted value that starts at the first `quote` of line `n` (after its key), over as many lines as it takes."""
        line = self.lines[n]
        start = len(line) - len(line.lstrip(" "))
        if line.startswith("- ", start):
            start += 2 + len(line[start + 2:]) - len(line[start + 2:].lstrip(" "))
        found = KEY.match(line.rstrip("\n"), start)
        if found:
            start = found.end()
        start = line.index(quote, start)
        s = "".join(self.lines[n:]) + "\0"
        p = start + 1
        out = []

        def breaks():
            """After a line break inside the quotes: skip indentation and empty lines, keep one "\\n" per empty line."""
            nonlocal p
            found = []
            while True:
                if s[p:p + 3] in ("---", "...") and s[p + 3:p + 4] in ("\0", " ", "\t", "\n"):
                    raise Unreadable("a document marker inside quotes")
                while s[p] in " \t":
                    p += 1
                if s[p] != "\n":
                    return found
                found.append("\n")
                p += 1

        while True:
            c = s[p]
            if c == quote:
                if quote == "'" and s[p + 1] == "'":
                    out.append("'")
                    p += 2
                    continue
                break
            if c == "\\" and quote == '"':
                p += 1
                c = s[p]
                if c in ESCAPES:
                    out.append(ESCAPES[c])
                    p += 1
                elif c in HEX_ESCAPES:
                    digits = s[p + 1:p + 1 + HEX_ESCAPES[c]]
                    if len(digits) != HEX_ESCAPES[c] or not re.fullmatch(r"[0-9A-Fa-f]+", digits):
                        raise Unreadable("a wrong escape")
                    code = int(digits, 16)
                    if code > 0x10FFFF or 0xD800 <= code <= 0xDFFF:
                        raise Unreadable("a wrong escape")
                    out.append(chr(code))
                    p += 1 + len(digits)
                elif c == "\n":
                    p += 1
                    out.extend(breaks())
                else:
                    raise Unreadable("a wrong escape")
            elif c in " \t\n":
                q = p
                while s[q] in " \t":
                    q += 1
                if s[q] == "\n":
                    p = q + 1
                    found = breaks()
                    out.extend(found or [" "])
                else:
                    out.append(s[p:q])
                    p = q
            elif c == "\0":
                raise Unreadable("the quotes are not closed")
            else:
                out.append(c)
                p += 1
        last = n + s.count("\n", 0, p)
        if self.lines[last].rstrip("\n")[len(s[:p + 1].rsplit("\n", 1)[-1]):].strip(" "):
            raise Unreadable("something follows the quotes")
        self.i = last + 1
        return "".join(out)

    def block(self, header, column):
        """A | or > scalar. The same rules as PyYAML's scan_block_scalar, one line at a time."""
        found = BLOCK_HEADER.fullmatch(header)
        if not found:
            raise Unreadable("a wrong block header")
        folded = found.group(1) == ">"
        chomp = found.group(2) or found.group(5)
        increment = found.group(3) or found.group(4)
        lines, n = self.lines, self.i
        lowest = column + 1
        breaks = []

        def spaces(line):
            return len(line) - len(line.lstrip(" "))

        if increment:
            indent = lowest + int(increment) - 1
        else:
            deepest = 0
            while n < len(lines) and not lines[n].strip(" \n"):
                deepest = max(deepest, spaces(lines[n].rstrip("\n")))
                if lines[n].endswith("\n"):
                    breaks.append("\n")
                n += 1
            if n < len(lines):
                deepest = max(deepest, spaces(lines[n]))
            indent = max(lowest, deepest)

        def is_content(k):
            return k < len(lines) and len(lines[k].rstrip("\n")) > indent and spaces(lines[k]) >= indent

        def empty_lines(k):
            while k < len(lines) and len(lines[k].rstrip("\n")) <= indent and not lines[k].strip(" \n"):
                if lines[k].endswith("\n"):
                    breaks.append("\n")
                k += 1
            return k

        if increment:
            n = empty_lines(n)
        out, end = [], ""
        while is_content(n):
            text = lines[n][indent:].rstrip("\n")
            end = "\n" if lines[n].endswith("\n") else ""
            out.extend(breaks)
            out.append(text)
            breaks = []
            n = empty_lines(n + 1)
            if not is_content(n):
                break
            if folded and end == "\n" and text[0] not in " \t" and lines[n][indent] not in " \t":
                if not breaks:
                    out.append(" ")
            else:
                out.append(end)
        if chomp != "-":
            out.append(end)
        if chomp == "+":
            out.extend(breaks)
        self.i = n
        return "".join(out)


class Review:
    """A review that could be read: `issues` is its key_issues_to_review."""

    def __init__(self, head, lines, tail, doc, key_line, spans):
        self._head, self._lines, self._tail, self._doc = head, lines, tail, doc
        self._key_line, self._spans = key_line, spans
        self.issues = doc["review"][LIST_KEY]

    def without(self, drop):
        """The text without the entries `drop` (their positions in `issues`), every other character as it was. None when the result
        does not read back as exactly the old review without those entries."""
        drop = set(drop)
        if not drop:
            return self._head + "".join(self._lines) + self._tail
        if not drop <= set(range(len(self.issues))) or len(self._spans) != len(self.issues):
            return None
        lines = list(self._lines)
        for i in sorted(drop, reverse=True):
            del lines[slice(*self._spans[i])]
        if len(drop) == len(self.issues):
            key = lines[self._key_line]
            stripped = key.rstrip("\n").rstrip(" ")
            lines[self._key_line] = stripped + " []" + ("\n" if key.endswith("\n") else "")
        return self._checked(lines, [issue for i, issue in enumerate(self.issues) if i not in drop])

    def with_entries(self, extra):
        """The text with one entry more after each entry that has one in `extra` (its position in `issues` -> a dict of numbers and of
        texts of one line), every other character as it was. None when the result does not read back as exactly that."""
        if not set(extra) <= set(range(len(self.issues))) or len(self._spans) != len(self.issues):
            return None
        lines, issues = list(self._lines), list(self.issues)
        for i in sorted(extra, reverse=True):
            start, end = self._spans[i]
            column = len(lines[start]) - len(lines[start].lstrip(" "))
            lines[end:end] = _entry_lines(extra[i], column)
            issues.insert(i + 1, {key: str(value) if isinstance(value, int) else value + "\n" for key, value in extra[i].items()})
        return self._checked(lines, issues)

    def _checked(self, lines, issues):
        """The text of `lines` when it reads back as this review with `issues` as its entries, else None."""
        text = self._head + "".join(lines) + self._tail
        expected = copy.deepcopy(self._doc)
        expected["review"][LIST_KEY] = issues
        again = read(text)
        return text if again is not None and again._doc == expected else None


def _entry_lines(fields, column):
    """The lines of a list entry whose "- " is at `column`. A text is a block scalar, in which no character has a meaning."""
    out = []
    for key, value in fields.items():
        lead = " " * column + ("  " if out else "- ") + key + ": "
        out += [f"{lead}{value}\n"] if isinstance(value, int) else [f"{lead}|\n", f"{' ' * column}    {value}\n"]
    return out


def _unfence(content):
    """(before the YAML, the YAML lines, after it). Models do not always pair the ```yaml fence: either half may be missing."""
    lines = [line + "\n" for line in content.split("\n")]
    lines[-1] = lines[-1][:-1]
    if not lines[-1]:
        del lines[-1]
    start, stop = 0, len(lines)
    while start < stop and not lines[start].strip():
        start += 1
    if start < stop and re.fullmatch(r"```(?:yaml|yml)? *\n?", lines[start]):
        start += 1
    last = stop
    while last > start and not lines[last - 1].strip():
        last -= 1
    if last > start and lines[last - 1].rstrip("\n ") == "```":
        stop = last - 1
    return "".join(lines[:start]), lines[start:stop], "".join(lines[stop:])


def looks_like_review(content):
    """True for an answer that is meant to be a review with comments, whether it can be read or not."""
    return bool(re.search(r"(?m)^review:", content)) and bool(re.search(r"(?m)^[ \t]+key_issues_to_review:", content))


def read(content):
    """The Review in `content`, or None when it is not one or cannot be read safely."""
    if len(content) > MAX_CHARS or UNREADABLE_CHAR.search(content):
        return None
    try:
        head, lines, tail = _unfence(content)
        reader = _Reader(lines)
        doc = reader.document()
    except (ValueError, IndexError, RecursionError):       # Unreadable is a ValueError
        return None
    review = doc.get("review")
    if not isinstance(review, dict) or not isinstance(review.get(LIST_KEY), list) or reader.list_key_line is None:
        return None
    if not all(isinstance(issue, dict) for issue in review[LIST_KEY]):
        return None
    return Review(head, lines, tail, doc, reader.list_key_line, reader.spans)
