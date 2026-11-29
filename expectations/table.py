"""Plain-ASCII table rendering with wrapped cells."""
import textwrap


class TableRenderer:
    EXPECTED_HEADER = ("#", "Question", "Expected value", "Behaviour", "Expected tools", "Severity")
    EXPECTED_WIDTHS = [2, 30, 38, 13, 38, 8]

    def render_expected(self, expected):
        rows = [self.EXPECTED_HEADER]
        for e in expected:
            rows.append((e.id, e.question, e.value, e.behaviour,
                         " -> ".join(map(str, e.tools)) or "(none)", e.severity))
        return self.render(rows, self.EXPECTED_WIDTHS)

    def render(self, rows, widths):
        out = [self._line(widths)]
        for i, row in enumerate(rows):
            cells = [textwrap.wrap(str(c), w) or [""] for c, w in zip(row, widths)]
            for k in range(max(map(len, cells))):
                out.append("| " + " | ".join((c[k] if k < len(c) else "").ljust(w)
                                             for c, w in zip(cells, widths)) + " |")
            out.append(self._line(widths, "=" if i == 0 else "-"))
        return "\n".join(out)

    @staticmethod
    def _line(widths, ch="-"):
        return "+" + "+".join(ch * (w + 2) for w in widths) + "+"
