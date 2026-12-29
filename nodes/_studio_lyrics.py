"""The words of a song and the second each line starts, and which part of the video sings which line.

The words are kept as people write and share them: one line each, with its time in front, "[1:02.5] Come on home". Plain
Python, so the tests run without a server.
"""

from __future__ import annotations

import re

STAMP = re.compile(r"\s*\[(\d{1,3}):(\d{1,2}(?:[.:]\d{1,3})?)\]")
WORD_STAMP = re.compile(r"<\d{1,3}:\d{1,2}(?:[.:]\d{1,3})?>")
HEADING = re.compile(r"\s*\[[^\]]*\]\s*$")  # "[Chorus]", or "[ar: somebody]" at the top of a downloaded file.
SUNG_A_WORD = 0.8  # Seconds. A line before a long break ends after its words, not at the next line.
SHORTEST_LINE = 1.5


def read_lines(text):
    """[(second or None, words)] in the order they are sung. A line with more than one time is sung at each of them."""
    timed, untimed = [], []
    for line in str(text or "").splitlines():
        times = []
        while match := STAMP.match(line):
            times.append(int(match.group(1)) * 60 + float(match.group(2).replace(":", ".")))
            line = line[match.end() :]
        words = "" if HEADING.match(line) else re.sub(r"\s+", " ", WORD_STAMP.sub("", line)).strip()
        timed += [(second, words) for second in times]
        if words and not times:
            untimed.append((None, words))
    return sorted(timed, key=lambda line: line[0]) + untimed


def lines_between(text, starts):
    """The lines each stretch of the song sings. starts holds the second every stretch starts at, and the last one's end.

    A line belongs to one stretch: the one it is sung in the longest. A time with no words ends the line before it."""
    found = [[] for _ in starts[1:]]
    lines = [line for line in read_lines(text) if line[0] is not None]
    for number, (begins, words) in enumerate(lines):
        if not words:
            continue
        ends = begins + max(SHORTEST_LINE, SUNG_A_WORD * len(words.split()))
        after = next((second for second, _ in lines[number + 1 :] if second > begins), None)
        ends = ends if after is None else min(ends, after)
        shares = [min(ends, right) - max(begins, left) for left, right in zip(starts, starts[1:])]
        if shares and max(shares) > 0:
            found[shares.index(max(shares))].append(words)
    return found
