function tests = test_style_base
% The complete style saved with the data (/plot style_base, spec 1.5): setStyle, reading, keeping.
% Run with:  results = runtests("tests")
tests = functiontests(localfunctions);
end

function setupOnce(tc)
here = fileparts(mfilename('fullpath'));
addpath(fullfile(here, '..'));
tc.TestData.dir = tempname;
mkdir(tc.TestData.dir);
tc.TestData.builtin = fullfile(here, '..', '+lbd', 'private', 'builtin-style.json');
end

function teardownOnce(tc)
rmdir(tc.TestData.dir, 's');
end

function p = styleFile(tc, name, text)
p = fullfile(tc.TestData.dir, name);
fid = fopen(p, 'w', 'n', 'UTF-8');
fwrite(fid, text, 'char');
fclose(fid);
end

function d = small()
d = lbd.Dataset("styled");
d.addAxis("x", 0:4, Unit="s");
d.addValue("y", (0:4) .^ 2, "x");
end

function p = paper(tc)
% A partial style file: a key that isn't a MATLAB name, a one-item list, a nested setting.
p = styleFile(tc, "paper.lbd.json", ['{"lbd_style": 3, "name": "Paper ü", "figure": {"width_mm": 120, ' ...
    '"axes": {"colors": ["#123456"], "grid": {"visible": true}}}, "rcparams": {"xtick.major.pad": 2}}']);
end

function testSetStyleSavesTheCompleteStyle(tc)
d = small();
d.Style = struct('figure', struct('height_mm', 50));      % the file's own changes stay
d.setStyle(paper(tc));
tc.verifyEqual(d.StyleName, "Paper ü");
tc.verifyEqual(d.StyleBase.figure.width_mm, 120);
f = d.save(fullfile(tc.TestData.dir, "styled.lbd"));
raw = string(h5readatt(f, '/plot', 'style_base'));
got = jsondecode(raw);
want = jsondecode(fileread(tc.TestData.builtin));
want.figure.width_mm = 120;                                % the file's settings over the defaults
want.figure.axes.colors = {'#123456'};                     % a list is replaced, not merged
want.figure.axes.grid.visible = true;
want.rcparams = struct('xtick_major_pad', 2);
tc.verifyEqual(got, want);
tc.verifyFalse(isfield(got, 'name'));
tc.verifyTrue(contains(raw, '"xtick.major.pad":2'));      % keys as written
tc.verifyTrue(contains(raw, '"colors":["#123456"]'));     % a one-item list stays a list
tc.verifyEqual(string(h5readatt(f, '/plot', 'style_name')), "Paper ü");
tc.verifyEqual(jsondecode(string(h5readatt(f, '/plot', 'style'))), struct('figure', struct('height_mm', 50)));
end

function testStyleBaseReadAndKeptExactly(tc)
d = small();
d.setStyle(paper(tc));
f = d.save(fullfile(tc.TestData.dir, "kept.lbd"));
raw = string(h5readatt(f, '/plot', 'style_base'));
r = lbd.load(f);
tc.verifyEqual(r.StyleBase.figure.width_mm, 120);
tc.verifyEqual(r.StyleBase.rcparams.xtick_major_pad, 2);
tc.verifyEqual(r.StyleName, "Paper ü");
g = r.save(fullfile(tc.TestData.dir, "kept2.lbd"));
tc.verifyEqual(string(h5readatt(g, '/plot', 'style_base')), raw);
r.StyleBase.figure.dpi = 300;                              % changed: the rest stays as written
h = r.save(fullfile(tc.TestData.dir, "kept3.lbd"));
raw3 = string(h5readatt(h, '/plot', 'style_base'));
tc.verifyEqual(jsondecode(raw3).figure.dpi, 300);
tc.verifyTrue(contains(raw3, '"xtick.major.pad":2'));
end

function testStyleBaseKeptInPlace(tc)
d = small();
d.setStyle(paper(tc));
f = d.save(fullfile(tc.TestData.dir, "inplace.lbd"));
raw = string(h5readatt(f, '/plot', 'style_base'));
o = lbd.open(f, Mode="r+");
o.Title = "renamed";
o.save();
o.close();
tc.verifyEqual(string(h5readatt(f, '/plot', 'style_base')), raw);
end

function testNameFromTheFileName(tc)
d = small();
d.setStyle(styleFile(tc, "thesis-wide.lbd.json", '{"figure": {"width_mm": 170}}'));
tc.verifyEqual(d.StyleName, "thesis-wide");
d.setStyle(styleFile(tc, "plain.json", '{"name": "", "description": "no name"}'));
tc.verifyEqual(d.StyleName, "plain");
tc.verifyEqual(string(d.StyleBase.description), "no name");
tc.verifyEqual(d.StyleBase.figure.width_mm, 85);           % LBD's built-in default
end

function testUnreadableStyleFiles(tc)
d = small();
tc.verifyError(@() d.setStyle(fullfile(tc.TestData.dir, "missing.lbd.json")), 'lbd:notFound');
tc.verifyError(@() d.setStyle(styleFile(tc, "bad.lbd.json", '{"figure": ')), 'lbd:invalid');
tc.verifyError(@() d.setStyle(styleFile(tc, "list.lbd.json", '[1, 2]')), 'lbd:invalid');
tc.verifyError(@() d.setStyle(styleFile(tc, "num.lbd.json", '{"name": 3}')), 'lbd:invalid');
tc.verifyEmpty(d.StyleBase);                               % nothing set by a failed call
tc.verifyEmpty(d.StyleName);
end

function testWriterSavesTheStyle(tc)
f = fullfile(tc.TestData.dir, "live-styled.lbd");
w = lbd.Writer(f, Title="live", FlushEvery=60);
w.addAxis("x", 0:2);
w.addValue("y", [], "x");
w.setStyle(paper(tc));
w.write(x=1, y=5);
w.close();
r = lbd.load(f);
tc.verifyEqual(r.StyleName, "Paper ü");
tc.verifyEqual(r.StyleBase.figure.width_mm, 120);
tc.verifyEqual(r.StyleBase.figure.font.size_pt, 10);
end
