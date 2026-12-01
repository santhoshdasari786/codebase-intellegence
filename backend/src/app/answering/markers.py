"""Read source markers such as `[S2 L10-24]` out of text while it streams.

Text from an opening bracket is held back until it is known whether it is a marker.
Markers inside fenced code are left as they are. Only model output passes through
here, so repository text cannot create a citation.
"""

import re

from app.providers.llm import CitationMark, TextDelta

_COMPLETE = re.compile(r"\[S(\d{1,3}) L(\d{1,7})(?:-(\d{1,7}))?\]")
# Everything that could still become a marker.
_BEGINNING = re.compile(r"\[(?:S(?:\d{1,3}(?: (?:L(?:\d{1,7}(?:-(?:\d{1,7})?)?)?)?)?)?)?")
_FENCES = ("```", "~~~")
# What a list of markers is written with.
_SEPARATORS = frozenset(",; ")


class MarkerParser:
    def __init__(self) -> None:
        # Spaces that a following marker would leave behind.
        self._spaces = ""
        self._candidate = ""
        # Punctuation after a marker, dropped if another marker follows it.
        self._between: str | None = None
        self._ready: list[str] = []
        self._events: list[TextDelta | CitationMark] = []
        self._length = 0
        # The start of the current line, enough to recognise a code fence.
        self._line = ""
        self._fenced = False

    def feed(self, text: str) -> list[TextDelta | CitationMark]:
        for character in text:
            self._take(character)
        self._flush()
        found, self._events = self._events, []
        return found

    def finish(self) -> list[TextDelta | CitationMark]:
        """Release whatever is still held back."""

        self._release()
        self._end_list()
        self._ready.append(self._spaces)
        self._spaces = ""
        self._flush()
        found, self._events = self._events, []
        return found

    def _take(self, character: str) -> None:
        if self._candidate:
            extended = self._candidate + character
            if match := _COMPLETE.fullmatch(extended):
                self._mark(match, extended)
                return
            if _BEGINNING.fullmatch(extended):
                self._candidate = extended
                return
            self._release()
        if character == "[" and not self._fenced:
            self._candidate = character
            return
        if self._between is not None:
            if character in _SEPARATORS:
                self._between += character
                return
            self._end_list()
        if character == " ":
            self._spaces += character
            self._note(character)
        else:
            self._ready.append(self._spaces + character)
            self._spaces = ""
            self._note(character)

    def _end_list(self) -> None:
        """Ordinary text follows the marker, so its punctuation stays."""

        if self._between is None:
            return
        kept = self._between.rstrip(" ")
        self._ready.append(kept)
        # Trailing spaces are treated like any others, and may precede a marker.
        self._spaces = self._between[len(kept) :] + self._spaces
        self._between = None

    def _note(self, character: str) -> None:
        """Follow where lines start, to know when a code block opens or closes."""

        if character == "\n":
            self._line = ""
            return
        if len(self._line) < len(_FENCES[0]) and not (character == " " and not self._line):
            self._line += character
            if self._line in _FENCES:
                self._fenced = not self._fenced

    def _release(self) -> None:
        if self._candidate:
            self._end_list()
            self._ready.append(self._spaces + self._candidate)
            self._spaces = ""
            for character in self._candidate:
                self._note(character)
            self._candidate = ""

    def _mark(self, match: re.Match[str], written: str) -> None:
        source, first, last = match.groups()
        start = int(first)
        end = int(last) if last is not None else start
        self._candidate = written
        if start < 1 or end < start:
            self._release()
            return
        self._candidate = ""
        self._spaces = ""
        self._between = ""
        self._flush()
        self._events.append(
            CitationMark(source=f"S{source}", line_start=start, line_end=end, position=self._length)
        )

    def _flush(self) -> None:
        text = "".join(self._ready)
        self._ready.clear()
        if text:
            self._length += len(text)
            self._events.append(TextDelta(text=text))
