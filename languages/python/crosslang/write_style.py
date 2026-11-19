"""The style check (tests/crosslang/README.md, "The style saved with the data"): the style file
FILE saved whole into OUT/styled.lbd (a Dataset) and OUT/styled-live.lbd (the Writer)."""

import sys
from pathlib import Path

import lbd

style, out = sys.argv[1], Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
d = lbd.Dataset(title="Styled")
d.add_axis("x", [0.0, 1.0, 2.0], unit="s")
d.add_value("y", [0.0, 1.0, 4.0], axes=["x"])
d.set_style(style)
d.save(out / "styled.lbd")

w = lbd.Writer(out / "styled-live.lbd", title="Styled live")
w.add_axis("x", [0.0, 1.0, 2.0], unit="s")
w.add_value("y", axes=["x"])
w.set_style(style)
w.write(x=0, y=1.0)
w.close()
