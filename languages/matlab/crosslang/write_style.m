function write_style(style, out)
%WRITE_STYLE The style check (tests/crosslang/README.md, "The style saved with the data"): the
%   style file STYLE saved whole into OUT/styled.lbd (a Dataset) and OUT/styled-live.lbd (the Writer).
if ~isfolder(out), mkdir(out); end
d = lbd.Dataset("Styled");
d.addAxis("x", [0 1 2], Unit="s");
d.addValue("y", [0 1 4], "x");
d.setStyle(style);
d.save(fullfile(out, "styled.lbd"));

w = lbd.Writer(fullfile(out, "styled-live.lbd"), Title="Styled live");
w.addAxis("x", [0 1 2], Unit="s");
w.addValue("y", [], "x");
w.setStyle(style);
w.write(x=1, y=1);
w.close();
end
