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
% A partial style file: keys that aren't MATLAB names, a one-item list, a nested setting.
p = styleFile(tc, "paper.lbd.json", ['{"lbd_style": 4, "name": "Paper ü", "rcparams": {"figure.figsize": ' ...
    '[4.72, 3.0], "font.family": ["DejaVu Sans"], "xtick.major.pad": 2}, "kwargs": {"scatter": {"alpha": 0.5}}, ' ...
    '"quantities": {"signal.db": {"vmin": -20, "vmax": 0}}}']);
end

function testTheBuiltinStyleIsLbdsStyleVersion(tc)
tc.verifyEqual(jsondecode(fileread(tc.TestData.builtin)).lbd_style, 4);
end

function testSetStyleSavesTheCompleteStyle(tc)
d = small();
d.Style = '{"rcparams": {"font.size": 9}}';                 % the file's own changes stay
d.setStyle(paper(tc));
tc.verifyEqual(d.StyleName, "Paper ü");
tc.verifyEqual(d.StyleBase.rcparams.xtick_major_pad, 2);
f = d.save(fullfile(tc.TestData.dir, "styled.lbd"));
raw = string(h5readatt(f, '/plot', 'style_base'));
got = jsondecode(raw);
want = jsondecode(fileread(tc.TestData.builtin));
want.rcparams.figure_figsize = [4.72; 3];                   % the file's settings over the defaults
want.rcparams.font_family = {'DejaVu Sans'};                % a list is replaced, not merged
want.rcparams.xtick_major_pad = 2;
want.kwargs.scatter.alpha = 0.5;                            % objects are merged key by key
want.quantities = struct('signal_db', struct('vmin', -20, 'vmax', 0, 'cmap', [], 'scale', 'linear', 'prefix', []));   % each complete
tc.verifyEqual(got, want);
tc.verifyFalse(isfield(got, 'name'));
tc.verifyTrue(startsWith(raw, '{"lbd_style":4,'));
tc.verifyTrue(contains(raw, '"xtick.major.pad":2'));      % keys as written
tc.verifyTrue(contains(raw, '"signal.db":{"vmin":-20,"vmax":0,"cmap":null,"scale":"linear","prefix":null}'));
tc.verifyTrue(contains(raw, '"font.family":["DejaVu Sans"]'));   % a one-item list stays a list
tc.verifyEqual(string(h5readatt(f, '/plot', 'style_name')), "Paper ü");
tc.verifyEqual(string(h5readatt(f, '/plot', 'style')), "{""lbd_style"":4,""rcparams"": {""font.size"": 9}}");
end

function testStyleBaseReadAndKeptExactly(tc)
d = small();
d.setStyle(paper(tc));
f = d.save(fullfile(tc.TestData.dir, "kept.lbd"));
raw = string(h5readatt(f, '/plot', 'style_base'));
r = lbd.load(f);
tc.verifyEqual(r.StyleBase.kwargs.scatter.alpha, 0.5);
tc.verifyEqual(r.StyleBase.rcparams.xtick_major_pad, 2);
tc.verifyEqual(r.StyleName, "Paper ü");
g = r.save(fullfile(tc.TestData.dir, "kept2.lbd"));
tc.verifyEqual(string(h5readatt(g, '/plot', 'style_base')), raw);
r.StyleBase.kwargs.scatter.alpha = 0.3;                     % changed: the rest stays as written
h = r.save(fullfile(tc.TestData.dir, "kept3.lbd"));
raw3 = string(h5readatt(h, '/plot', 'style_base'));
tc.verifyEqual(jsondecode(raw3).kwargs.scatter.alpha, 0.3);
tc.verifyTrue(contains(raw3, '"xtick.major.pad":2'));
tc.verifyTrue(startsWith(raw3, '{"lbd_style":4,'));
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
d.setStyle(styleFile(tc, "thesis-wide.lbd.json", '{"lbd_style": 4, "rcparams": {"font.size": 12}}'));
tc.verifyEqual(d.StyleName, "thesis-wide");
d.setStyle(styleFile(tc, "plain.json", '{"lbd_style": 4, "name": "", "description": "no name"}'));
tc.verifyEqual(d.StyleName, "plain");
tc.verifyEqual(string(d.StyleBase.description), "no name");
tc.verifyEqual(d.StyleBase.rcparams.font_size, 10);         % LBD's built-in default
end

function testOlderStyleFilesAreRefused(tc)
% A style file of an older LBD is not read: older styles are not converted (spec 1.5).
d = small();
files = {"old3.lbd.json", '{"lbd_style": 3, "figure": {"width_mm": 120}}', "style version 3"; ...
         "old.lbd.json", '{"figure": {"width_mm": 120}}', "no style version"};
for k = 1:size(files, 1)
    p = styleFile(tc, files{k, 1}, files{k, 2});
    try
        d.setStyle(p);
        tc.verifyFail("an older style file was read");
    catch err
        tc.verifyEqual(string(err.identifier), "lbd:olderStyle");
        tc.verifyTrue(startsWith(string(err.message), files{k, 1} + ": this style was made by an older LBD (" + ...
            files{k, 3} + "; this LBD reads version 4) and is not read: older styles are not converted"));
    end
end
tc.verifyEmpty(d.StyleBase);                               % nothing set
tc.verifyEmpty(d.StyleName);
end

function testUnreadableStyleFiles(tc)
d = small();
tc.verifyError(@() d.setStyle(fullfile(tc.TestData.dir, "missing.lbd.json")), 'lbd:notFound');
tc.verifyError(@() d.setStyle(styleFile(tc, "bad.lbd.json", '{"lbd_style": ')), 'lbd:invalid');
tc.verifyError(@() d.setStyle(styleFile(tc, "list.lbd.json", '[1, 2]')), 'lbd:invalid');
tc.verifyError(@() d.setStyle(styleFile(tc, "num.lbd.json", '{"lbd_style": 4, "name": 3}')), 'lbd:invalid');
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
tc.verifyEqual(r.StyleBase.kwargs.scatter.alpha, 0.5);
tc.verifyEqual(r.StyleBase.rcparams.font_size, 10);
end
