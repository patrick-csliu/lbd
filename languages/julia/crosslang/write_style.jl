# The style check (tests/crosslang/README.md, "The style saved with the data"): the style file
# STYLE saved whole into OUT/styled.lbd (a Dataset) and OUT/styled-live.lbd (the Writer).
using LBD

style, out = ARGS[1], ARGS[2]
mkpath(out)
d = LBD.Dataset("Styled")
add_axis!(d, "x", [0.0, 1.0, 2.0]; unit="s")
add_value!(d, "y", [0.0, 1.0, 4.0], ["x"])
set_style!(d, style)
LBD.save(joinpath(out, "styled.lbd"), d)

w = LBD.Writer(joinpath(out, "styled-live.lbd"); title="Styled live")
add_axis!(w, "x", [0.0, 1.0, 2.0]; unit="s")
add_value!(w, "y"; axes=["x"])
set_style!(w, style)
write!(w; x=1, y=1.0)
close(w)
