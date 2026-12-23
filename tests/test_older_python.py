"""ComfyUI also runs on Python 3.10 and 3.11, which cannot read an f-string that uses its own quote inside {}."""

import io
from pathlib import Path
import sys
import tokenize
import unittest

ROOT = Path(__file__).resolve().parents[1]


def quote(text):
    return text.lstrip("rRbBuUfF")[:1]


def reused_quotes(source):
    """The lines where a string inside an f-string uses the f-string's own quote."""
    open_quotes, lines = [], []
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        kind = tokenize.tok_name[token.type]
        if kind in ("FSTRING_START", "STRING") and open_quotes and quote(token.string) == open_quotes[-1]:
            lines.append(token.start[0])
        if kind == "FSTRING_START":
            open_quotes.append(quote(token.string))
        elif kind == "FSTRING_END":
            open_quotes.pop()
    return lines


class OlderPython(unittest.TestCase):
    def test_no_f_string_reuses_its_quote(self):
        for path in [ROOT / "__init__.py", *sorted((ROOT / "nodes").glob("*.py"))]:
            source = path.read_text(encoding="utf-8")
            compile(source, str(path), "exec")  # Enough by itself on 3.10 and 3.11.
            if sys.version_info >= (3, 12):
                self.assertEqual(reused_quotes(source), [], path.name)


if __name__ == "__main__":
    unittest.main()
