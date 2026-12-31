function tests = test_lbd
% Run with:  results = runtests("matlab/tests")
tests = functiontests(localfunctions);
end

function setupOnce(tc)
here = fileparts(mfilename('fullpath'));
addpath(fullfile(here, '..'));
tc.TestData.dir = tempname;
mkdir(tc.TestData.dir);
tc.TestData.examples = fullfile(here, '..', '..', '..', 'examples', 'data');
end

function teardownOnce(tc)
rmdir(tc.TestData.dir, 's');
end

function d = makeSweep()
f = linspace(4e9, 8e9, 41);
p = -40:4:0;
s21 = exp(1i * (p' * f) * 1e-10);           % 11 x 41 = (power, freq)
d = lbd.Dataset("Resonator power sweep", "test");
d.addAxis("power", p, Unit="dBm", Label="Power");
d.addAxis("freq", f, Unit="Hz", Label="Frequency");
d.addValue("S21", s21, ["power" "freq"]);
d.addValue("mag", abs(s21), "power,freq", Label="|S21|");
end

function testRoundTrip(tc)
d = makeSweep();
p = d.save(fullfile(tc.TestData.dir, "sweep.lbd"));
r = lbd.load(p);
v = lbd.version();
tc.verifyEqual(r.Title, "Resonator power sweep");
tc.verifyEqual(r.Description, "test");
tc.verifyEqual(r.Writer, "matlab lbd " + v.package);
tc.verifyEqual(r.Axes.power.Data, d.Axes.power.Data);
tc.verifyEqual(r.Axes.freq.Unit, "Hz");
tc.verifyEqual(r.Values.S21.Axes, ["power" "freq"]);
tc.verifySize(r.Values.S21.Data, [11 41]);
tc.verifyFalse(isreal(r.Values.S21.Data));
tc.verifyEqual(r.Values.S21.Data, d.Values.S21.Data);
tc.verifyEqual(r.Values.mag.Label, "|S21|");
tc.verifyEqual(r.Values.S21.Dtype, "complex128");
end

function testReadBackByName(tc)
% The format has no order of values or axes: a file lists them by name.
d = lbd.Dataset();
d.addAxis("zeta_axis", [0 1]);
d.addAxis("alpha_axis", [0 1 2]);
d.addValue("zeta", ones(2, 3), ["zeta_axis" "alpha_axis"]);
d.addValue("alpha", zeros(2, 3), ["zeta_axis" "alpha_axis"]);
r = lbd.load(d.save(fullfile(tc.TestData.dir, "order.lbd")));
tc.verifyEqual(string(fieldnames(r.Values))', ["alpha" "zeta"]);
tc.verifyEqual(string(fieldnames(r.Axes))', ["alpha_axis" "zeta_axis"]);
tc.verifyEqual(r.Values.alpha.Axes, ["zeta_axis" "alpha_axis"]);   % a value's own axes keep their order
end

function testLayoutOnDisk(tc)
p = fullfile(tc.TestData.dir, "layout.lbd");
makeSweep().save(p);
info = h5info(p, '/values/S21');
% h5info reports dims in MATLAB (reversed) order: logical (11, 41) -> [41 11]
tc.verifyEqual(info.Dataspace.Size, [41 11]);
tc.verifyEqual(info.Datatype.Class, 'H5T_COMPOUND');
tc.verifyEqual(string(h5readatt(p, '/values/S21', 'axes')), "power,freq");
end

function testDtypes(tc)
d = lbd.Dataset();
d.addAxis("x", 1:5);
d.addValue("i16", int16(1:5), "x");
d.addValue("f32", single(1:5), "x");
d.addValue("c64", complex(single(1:5)), "x");
d.addValue("mask", logical([1 0 1 0 1]), "x");
d.addValue("forced", 1:5, "x", Dtype="float32");
r = lbd.load(d.save(fullfile(tc.TestData.dir, "t.lbd")));
tc.verifyClass(r.Values.i16.Data, 'int16');
tc.verifyClass(r.Values.f32.Data, 'single');
tc.verifyClass(r.Values.c64.Data, 'single');
tc.verifyFalse(isreal(r.Values.c64.Data));
tc.verifyClass(r.Values.mask.Data, 'logical');
tc.verifyEqual(r.Values.mask.Data, logical([1 0 1 0 1])');
tc.verifyClass(r.Values.forced.Data, 'single');
tc.verifyEqual(r.Values.mask.Dtype, "bool");
end

function testScalarValue(tc)
d = lbd.Dataset();
d.addValue("fit_Q", 12345.6);
r = lbd.load(d.save(fullfile(tc.TestData.dir, "s.lbd")));
tc.verifyEmpty(r.Values.fit_Q.Axes);
tc.verifyEqual(r.Values.fit_Q.Data, 12345.6);
end

function testThreeD(tc)
d = lbd.Dataset();
d.addAxis("a", 1:2); d.addAxis("b", 1:3); d.addAxis("c", 1:4);
A = reshape(1:24, 2, 3, 4);
d.addValue("A", A, ["a" "b" "c"]);
r = lbd.load(d.save(fullfile(tc.TestData.dir, "3d.lbd")));
tc.verifyEqual(r.Values.A.Data, A);
tc.verifyEqual(r.Values.A.Shape, [2 3 4]);
end

function testMeta(tc)
d = lbd.Dataset();
d.Meta.T_mK = 12;
d.Meta.sample = "R7 – chip 3";
d.Meta.gain = 1.5;
d.Meta.flag = true;
d.Meta.z = 1 + 2i;
d.Meta.vec = [1 2 3];
d.Meta.mat = [0 1 2; 3 4 5];
d.Meta.names = ["a" "b"];
d.Meta.vna = struct('ifbw_Hz', 1000, 'averages', 4, 'port', struct('n', 2));
m = lbd.load(d.save(fullfile(tc.TestData.dir, "m.lbd"))).Meta;
tc.verifyEqual(m.T_mK, 12);
tc.verifyEqual(m.sample, "R7 – chip 3");
tc.verifyEqual(m.gain, 1.5);
tc.verifyEqual(m.flag, int64(1));
tc.verifyEqual(m.z, 1 + 2i);
tc.verifyEqual(m.vec, [1 2 3]');
tc.verifyEqual(m.mat, [0 1 2; 3 4 5]);
tc.verifyEqual(m.names, ["a" "b"]);
tc.verifyEqual(m.vna.averages, 4);
tc.verifyEqual(m.vna.port.n, 2);
end

function testMetaHoldsAtMost64KB(tc)
% spec 1.4 (F-1000): an entry over 64 KB is refused when set, with one plain message; one read
% from an older writer's file is saved back as it was.
msg = "metadata 'big_array' is 800 KB; metadata holds at most 64 KB: store it as a value";
d = makeSweep();
err = [];
try, d.Meta = struct('big_array', 0:99999); catch err, end
tc.verifyNotEmpty(err);
tc.verifyEqual(string(err.message), msg);
tc.verifyFalse(isfield(d.Meta, 'big_array'));
err = [];
try, d.Meta.vna = struct('trace', zeros(1, 10000)); catch err, end
tc.verifyTrue(startsWith(string(err.message), "metadata 'vna/trace' is 80 KB; metadata holds at most 64 KB"));
err = [];
try, d.Meta.names = repmat("x", 1, 5000); catch err, end
tc.verifyTrue(startsWith(string(err.message), "metadata 'names' is 85 KB"));
d.Meta.ok = 1:7000;                                    % 56 KB: stored
r = lbd.load(d.save(fullfile(tc.TestData.dir, "meta-ok.lbd")));
tc.verifyEqual(r.Meta.ok, (1:7000)');

w = lbd.Writer(fullfile(tc.TestData.dir, "meta-w.lbd"));
err = [];
try, w.Meta = struct('big_array', 0:99999); catch err, end
tc.verifyEqual(string(err.message), msg);
tc.verifyFalse(isfile(fullfile(tc.TestData.dir, "meta-w.lbd.writing")));
delete(w);

% an older writer's file holding one: read, changed and saved, it keeps the entry as it was
p = fullfile(tc.TestData.dir, "meta-old.lbd");
makeSweep().save(p);
fid = H5F.open(p, 'H5F_ACC_RDWR', 'H5P_DEFAULT');
H5L.delete(fid, 'meta', 'H5P_DEFAULT');
gcpl = H5P.create('H5P_GROUP_CREATE');
H5P.set_attr_creation_order(gcpl, H5ML.get_constant_value('H5P_CRT_ORDER_TRACKED'));
H5G.close(H5G.create(fid, 'meta', 'H5P_DEFAULT', gcpl, 'H5P_DEFAULT'));
H5P.close(gcpl);
H5F.close(fid);
h5writeatt(p, '/meta', 'big_array', (0:99999)');
e = lbd.load(p);
tc.verifyEqual(e.Meta.big_array, (0:99999)');
e.Title = "edited";
e.Meta.note = "changed";
e.save(p);
g = lbd.load(p);
tc.verifyEqual(g.Title, "edited");
tc.verifyEqual(g.Meta.note, "changed");
tc.verifyEqual(g.Meta.big_array, (0:99999)');
err = [];
try, g.Meta.big_array = (1:100000)'; catch err, end      % another large one: refused
tc.verifyTrue(startsWith(string(err.message), "metadata 'big_array' is 800 KB"));
end

function testPlotAndStyle(tc)
d = makeSweep();
d.Plot = struct('kind', "heatmap", 'values', {{"S21"}}, 'complex', "db");
d.Style = '{"rcparams": {"font.size": 9}}';               % a key that isn't a MATLAB name: JSON text
d.StyleName = "thesis";
d.Matplotlib = "3.10.1";
% set by the user: this LBD's view and style versions first (spec 1.5)
tc.verifyEqual(fieldnames(d.Plot), {'lbd_view'; 'kind'; 'values'; 'complex'});
tc.verifyEqual(d.Plot.lbd_view, 2);
tc.verifyEqual(string(d.Style), string('{"lbd_style":4,"rcparams": {"font.size": 9}}'));
p = d.save(fullfile(tc.TestData.dir, "p.lbd"));
tc.verifyTrue(startsWith(string(h5readatt(p, '/plot', 'spec')), '{"lbd_view":2,'));
tc.verifyTrue(startsWith(string(h5readatt(p, '/plot', 'style')), '{"lbd_style":4,'));
r = lbd.load(p);
tc.verifyEqual(string(r.Plot.kind), "heatmap");
tc.verifyEqual(string(r.Plot.values), "S21");
tc.verifyEqual(r.Style.rcparams.font_size, 9);
tc.verifyEqual(r.StyleName, "thesis");
tc.verifyEqual(r.Matplotlib, "3.10.1");        % kept as is through a MATLAB save
r2 = lbd.load(r.save(fullfile(tc.TestData.dir, "p2.lbd")));
tc.verifyEqual(r2.Matplotlib, "3.10.1");
% JSON text gets the version too; a version given is kept; an older view is not written
d.Plot = '{"kind": "curve"}';
tc.verifyEqual(string(d.Plot), string('{"lbd_view":2,"kind": "curve"}'));
d.Plot = '{}';
tc.verifyEqual(string(d.Plot), string('{"lbd_view":2}'));
d.Style = struct('lbd_style', 5);
tc.verifyEqual(d.Style.lbd_style, 5);
tc.verifyError(@() setProp(d, 'Plot', struct('lbd_view', 1, 'kind', "curve")), 'lbd:invalid');
tc.verifyError(@() setProp(d, 'Plot', '{"lbd_view": "2"}'), 'lbd:invalid');
end

function testViewKeysOfThePlacesAddedLater(tc)
% plan 30, 0f: the view's drawings and a plot type's plugins options are names a view has
d = makeSweep();
d.Plot = '{"kind": "curve", "drawings": [{"type": "mark", "options": {"x": 1}}], "lbd": {"curve": {"plugins": {"someone": {"on": true}}, "axis_formats": {"x": "number"}}}}';
r = lbd.load(d.save(fullfile(tc.TestData.dir, "places.lbd")));
tc.verifyEqual(string(r.Plot.drawings(1).type), "mark");
tc.verifyEqual(r.Plot.drawings(1).options.x, 1);
tc.verifyTrue(r.Plot.lbd.curve.plugins.someone.on);
tc.verifyEqual(string(r.Plot.lbd.curve.axis_formats.x), "number");
end

function testOlderViewAndStyleKeptNotRead(tc)
% A view and style of an older LBD (spec 1.5): not read, said in words, written back unchanged
% until a new one replaces it.
spec = '{"kind": "curve", "values": ["S21"], "curves": [{"color": "red"}]}';
style = '{"lbd_style": 3, "figure": {"width_mm": 120}}';
base = '{"figure": {"width_mm": 85}}';
d = makeSweep();
d.StyleName = "thesis";
p = d.save(fullfile(tc.TestData.dir, "older.lbd"));
h5writeatt(p, '/plot', 'spec', spec);
h5writeatt(p, '/plot', 'style', style);
h5writeatt(p, '/plot', 'style_base', base);
tc.verifyWarning(@() lbd.load(p), 'lbd:olderView');
tc.verifyWarning(@() lbd.load(p), 'lbd:olderStyle');
[r, msg, id] = loadLastWarning(p);                             % the last: the complete style's
tc.verifyEqual(id, "lbd:olderStyle");
tc.verifyTrue(startsWith(msg, "older.lbd: its complete style (/plot style_base) was made by an older LBD " + ...
    "(no style version; this LBD reads version 4) and is not read"));
tc.verifyTrue(contains(msg, "the style named by StyleName (""thesis"") if there is one, else the default style"));
tc.verifyEmpty(r.Plot);
tc.verifyEmpty(r.Style);
tc.verifyEmpty(r.StyleBase);
tc.verifyEqual([r.PlotOlder r.StyleOlder r.StyleBaseOlder], [true true true]);   % said by a flag too
tc.verifyEqual(r.StyleName, "thesis");
q = r.save(fullfile(tc.TestData.dir, "older2.lbd"));           % written back unchanged
tc.verifyEqual(string(h5readatt(q, '/plot', 'spec')), string(spec));
tc.verifyEqual(string(h5readatt(q, '/plot', 'style')), string(style));
tc.verifyEqual(string(h5readatt(q, '/plot', 'style_base')), string(base));
state = warning('off', 'lbd:olderView');
restoreView = onCleanup(@() warning(state));
state2 = warning('off', 'lbd:olderStyle');
restoreStyle = onCleanup(@() warning(state2));
o = lbd.open(p, Mode="r+");                                    % in place: the same
o.Title = "renamed";
o.save();
o.close();
tc.verifyEqual(string(h5readatt(p, '/plot', 'spec')), string(spec));
% a new view replaces the older one whole; removing the style removes the older one
r.Plot = struct('kind', "heatmap", 'values', {{"S21"}});
r.Style = [];
tc.verifyEqual([r.PlotOlder r.StyleOlder r.StyleBaseOlder], [false false true]);
q = r.save(fullfile(tc.TestData.dir, "older3.lbd"));
tc.verifyEqual(string(h5readatt(q, '/plot', 'spec')), string('{"lbd_view":2,"kind":"heatmap","values":["S21"]}'));
tc.verifyFalse(any(string({h5info(q, '/plot').Attributes.Name}) == "style"));
tc.verifyEqual(string(h5readatt(q, '/plot', 'style_base')), string(base));   % not set: still kept
tc.verifyEqual(string(lbd.load(q).Plot.kind), "heatmap");
end

function testOlderViewAndStyleSaidInWords(tc)
% Each older part says what it is, which version it has and what to do.
d = makeSweep();
d.StyleName = "thesis";                                        % so the file has a /plot group
p = d.save(fullfile(tc.TestData.dir, "olderview.lbd"));
h5writeatt(p, '/plot', 'spec', '{"lbd_view": 1, "kind": "curve"}');
[~, msg, id] = loadLastWarning(p);
tc.verifyEqual(id, "lbd:olderView");
tc.verifyEqual(msg, "olderview.lbd: its saved view was made by an older LBD (view version 1; this LBD " + ...
    "reads version 2) and is not read: d.Plot is empty, and LBD draws the file as one without a saved " + ...
    "view. The older view stays in the file until a new one replaces it (d.Plot = ..., or Save view in LBD Viewer)");
q = d.save(fullfile(tc.TestData.dir, "olderstyle.lbd"));
h5writeatt(q, '/plot', 'style', '{"figure": {"width_mm": 120}}');
[r, msg, id] = loadLastWarning(q);
tc.verifyEqual(id, "lbd:olderStyle");
tc.verifyEqual(msg, "olderstyle.lbd: its own style changes (/plot style) were made by an older LBD (no " + ...
    "style version; this LBD reads version 4) and are not read: d.Style is empty; older styles are not " + ...
    "converted. They stay in the file until d.Style is set");
tc.verifyEmpty(r.Style);
end

function [r, msg, id] = loadLastWarning(p)
% lbd.load(P) and the last warning it gave.
lastwarn('', '');
r = lbd.load(p);
[msg, id] = lastwarn;
msg = string(msg);
id = string(id);
end

function p = writeRawPlot(tc, name)
% A file whose saved view was written by another language: keys MATLAB can't use as field names,
% one-item lists, a key this LBD doesn't know, and an unknown /plot attribute.
d = makeSweep();
d.StyleName = "thesis";
p = d.save(fullfile(tc.TestData.dir, name));
h5writeatt(p, '/plot', 'spec', '{"lbd_view": 2, "values": ["signal"], "kind": "curve", "zzz": {"a": 1}}');
h5writeatt(p, '/plot', 'style', '{"lbd_style": 4, "quantities": {"S21.db": {"vmin": -20}}, "rcparams": {"xtick.major.pad": 2}}');
h5writeatt(p, '/plot', 'zzz_attr', 'kept');
end

function t = compact(text)
t = regexprep(string(text), '\s', '');
end

function testSavedViewKeptExactly(tc)
% /plot read and written again is the same JSON: keys as written, lists stay lists (plan 20.17).
p = writeRawPlot(tc, "rawplot.lbd");
r = lbd.load(p);
tc.verifyEqual(string(r.Plot.values), "signal");          % decoded for reading, as before
tc.verifyEqual(r.Style.quantities.S21_db.vmin, -20);
q = r.save(fullfile(tc.TestData.dir, "rawplot2.lbd"));
tc.verifyEqual(string(h5readatt(q, '/plot', 'spec')), ...
    "{""lbd_view"": 2, ""values"": [""signal""], ""kind"": ""curve"", ""zzz"": {""a"": 1}}");
tc.verifyEqual(string(h5readatt(q, '/plot', 'style')), ...
    "{""lbd_style"": 4, ""quantities"": {""S21.db"": {""vmin"": -20}}, ""rcparams"": {""xtick.major.pad"": 2}}");
tc.verifyEqual(string(h5readatt(q, '/plot', 'zzz_attr')), "kept");
tc.verifyEqual(string(h5readatt(q, '/plot', 'style_name')), "thesis");
end

function testSavedViewChangedKeepsTheRest(tc)
% Changing the decoded struct changes only what was changed; the rest stays as written.
p = writeRawPlot(tc, "rawplot3.lbd");
r = lbd.load(p);
r.Plot.kind = "heatmap";
r.Plot.axes = struct('title', "T");                       % a key the user adds
r.Style.quantities.S21_db.vmin = -30;
q = r.save(fullfile(tc.TestData.dir, "rawplot4.lbd"));
tc.verifyEqual(compact(h5readatt(q, '/plot', 'spec')), ...
    "{""lbd_view"":2,""values"":[""signal""],""kind"":""heatmap"",""zzz"":{""a"":1},""axes"":{""title"":""T""}}");
tc.verifyEqual(compact(h5readatt(q, '/plot', 'style')), ...
    "{""lbd_style"":4,""quantities"":{""S21.db"":{""vmin"":-30}},""rcparams"":{""xtick.major.pad"":2}}");
r.Plot.values = {'signal', 'other'};                      % a list changed keeps being a list
r.Plot = rmfield(r.Plot, 'zzz');                           % a key the user removes
q = r.save(fullfile(tc.TestData.dir, "rawplot5.lbd"));
tc.verifyEqual(compact(h5readatt(q, '/plot', 'spec')), ...
    "{""lbd_view"":2,""values"":[""signal"",""other""],""kind"":""heatmap"",""axes"":{""title"":""T""}}");
end

function t = usersCase()
% The user's case (plan 29 item 7): the title, the y label and lines set at the top of the view;
% in view 2 they are axes.title, axes.ylabel and calls. The same words as Python's.
t = "'annotations', 'title' (did you mean 'axes.title'?), 'y_label' (did you mean 'axes.ylabel'?)";
end

function testViewWithUnknownNamesRefused(tc)
d = makeSweep();
try
    d.Plot = struct('kind', "curve", 'title', "T", 'y_label', "Y", 'annotations', {{}});
    tc.verifyFail("a view with unknown names was set");
catch err
    tc.verifyEqual(string(err.identifier), "lbd:invalid");
    tc.verifySubstring(string(err.message), "plot: unknown plot setting(s) " + usersCase() + ...
        "; a view's names are lbd_view, kind, values,");
    tc.verifySubstring(string(err.message), "(see Plot settings)");
end
tc.verifyEmpty(d.Plot);                                    % nothing was set
try
    d.Plot = '{"colour": "z", "S21.db": 1}';               % JSON text: the names as written
    tc.verifyFail("a view with unknown names was set");
catch err
    tc.verifySubstring(string(err.message), "'S21.db', 'colour' (did you mean 'color'?)");
end
d.Plot = struct('kind', "curve", 'axes', struct('title', "T", 'ylabel', "Y"));   % where they belong
tc.verifyEqual(d.Plot.axes.title, "T");
end

function testUnknownViewNamesReadAndKept(tc)
spec = '{"lbd_view": 2, "kind": "curve", "title": "T", "y_label": "Y", "annotations": []}';
d = makeSweep();
d.StyleName = "thesis";                                    % a /plot group to write the view into
p = d.save(fullfile(tc.TestData.dir, "unknownnames.lbd"));
h5writeatt(p, '/plot', 'spec', spec);                      % as a program could write it
words = "unknownnames.lbd: the saved view has setting(s) this LBD doesn't know: " + usersCase() + ...
    ". They are kept in the file but not used. If a program wrote them, see Plot settings for the names " + ...
    "LBD reads; if a newer LBD wrote them, update LBD.";
tc.verifyWarning(@() lbd.load(p), 'lbd:unknownView');
lastwarn('');
r = lbd.load(p);
[msg, id] = lastwarn();
tc.verifyEqual(string(id), "lbd:unknownView");
tc.verifyEqual(string(msg), words);
q = r.save(fullfile(tc.TestData.dir, "unknownnames2.lbd"));
tc.verifyEqual(string(h5readatt(q, '/plot', 'spec')), string(spec));   % written back as read
r.Plot.kind = "heatmap";                                   % read, changed: the names read are kept
q = r.save(fullfile(tc.TestData.dir, "unknownnames3.lbd"));
tc.verifyEqual(compact(h5readatt(q, '/plot', 'spec')), ...
    "{""lbd_view"":2,""kind"":""heatmap"",""title"":""T"",""y_label"":""Y"",""annotations"":[]}");
tc.verifyError(@() setTitle(r), 'lbd:invalid');           % but not a changed one
end

function setTitle(r)
r.Plot.title = "changed";
end

function testViewNameHints(tc)
% the closest of the view's names and its groups' names, as Python's difflib measures it
names = ["x_label" "xlim" "clim" "annotations" "legend" string(repmat('q', 1, 300))];
d = makeSweep();
expected = ["'x_label' (did you mean 'axes.xlabel'?)", "'xlim' (did you mean 'axes.xlim'?)", ...
    "'clim' (did you mean 'mappable.clim'?)", "'annotations'", "'legend'", "'" + names(6) + "'"];
for k = 1:numel(names)
    try
        d.Plot = "{""" + names(k) + """: 1}";
        tc.verifyFail("refused");
    catch err
        tc.verifySubstring(string(err.message), "unknown plot setting(s) " + expected(k) + ";");
    end
end
end

function testSavedViewKeptInPlace(tc)
% Saving an opened file in place keeps its saved view as written too.
p = writeRawPlot(tc, "rawplot6.lbd");
o = lbd.open(p, Mode="r+");
o.Title = "renamed";
o.save();
o.close();
tc.verifyEqual(string(h5readatt(p, '/plot', 'spec')), ...
    "{""lbd_view"": 2, ""values"": [""signal""], ""kind"": ""curve"", ""zzz"": {""a"": 1}}");
tc.verifyEqual(string(h5readatt(p, '/plot', 'zzz_attr')), "kept");
end

function testInfoPartialCompression(tc)
p = fullfile(tc.TestData.dir, "sweep2.lbd");
makeSweep().save(p);
i = lbd.info(p);
tc.verifyEmpty(i.Values.S21.Data);
tc.verifyEqual(i.Values.S21.Shape, [11 41]);
tc.verifyEqual(i.Values.S21.Dtype, "complex128");
part = lbd.load(p, Values="mag");
tc.verifyNotEmpty(part.Values.mag.Data);
tc.verifyEmpty(part.Values.S21.Data);
tc.verifyError(@() lbd.load(p, Values="nope"), 'lbd:notFound');
tc.verifyError(@() i.save(fullfile(tc.TestData.dir, "x.lbd")), 'lbd:invalid');

d = lbd.Dataset();
d.addAxis("x", 1:100); d.addAxis("y", 1:200);
d.addValue("z", zeros(100, 200), ["x" "y"]);
pc = d.save(fullfile(tc.TestData.dir, "c.lbd"), Compression=true);
tc.verifyEqual(lbd.load(pc).Values.z.Data, zeros(100, 200));
info = h5info(pc, '/values/z');
tc.verifyNotEmpty(info.Filters);
end

function testValidation(tc)
d = lbd.Dataset();
d.addAxis("x", [1 2]);
tc.verifyError(@() d.addAxis("1bad", [1 2]), 'lbd:invalid');
tc.verifyError(@() d.addAxis("x2", [1 2; 3 4]), 'lbd:invalid');
tc.verifyError(@() d.addValue("v", [1 2 3], "x"), 'lbd:invalid');
tc.verifyError(@() d.addValue("v", [1 2], "nope"), 'lbd:invalid');
tc.verifyError(@() d.addValue("x", [1 2], "x"), 'lbd:invalid');
tc.verifyError(@() d.addValue("v", ["a" "b"], "x"), 'lbd:invalid');
tc.verifyError(@() d.addValue("v", [1i 2i], "x", Dtype="float64"), 'lbd:invalid');
tc.verifyError(@() setMetaBad(d, []), 'lbd:invalid');   % when it is set, before measuring
tc.verifyFalse(isfield(d.Meta, 'bad'));
end

function testNumbersThatDontFitTheirDtypeAreRefused(tc)
d = lbd.Dataset();
d.addAxis("x", [1 2]);
tc.verifyError(@() d.addValue("v", [1.5 2], "x", Dtype="int32"), 'lbd:invalid');
tc.verifyError(@() d.addValue("v", [NaN 2], "x", Dtype="int32"), 'lbd:invalid');
tc.verifyError(@() d.addValue("v", [300 2], "x", Dtype="int8"), 'lbd:invalid');
tc.verifyError(@() d.addValue("v", [-1 2], "x", Dtype="uint16"), 'lbd:invalid');
tc.verifyError(@() d.addValue("v", [2^63 0], "x", Dtype="int64"), 'lbd:invalid');
tc.verifyError(@() d.addValue("v", uint64([2^63 0]), "x", Dtype="int64"), 'lbd:invalid');
tc.verifyError(@() d.addValue("v", [2 0], "x", Dtype="bool"), 'lbd:invalid');
tc.verifyError(@() d.addValue("v", [NaN 0], "x", Dtype="bool"), 'lbd:invalid');
tc.verifyError(@() d.addValue("v", [1e300 0], "x", Dtype="float32"), 'lbd:invalid');
tc.verifyError(@() d.addValue("v", [1e300i 0], "x", Dtype="complex64"), 'lbd:invalid');
d.addValue("big", intmax("int64") - int64([0 1]), "x", Dtype="int64");
tc.verifyEqual(d.Values.big.Data(:), intmax("int64") - int64([0; 1]));
d.addValue("edge", [127 -128], "x", Dtype="int8");
tc.verifyEqual(d.Values.edge.Data(:), int8([127; -128]));
d.addValue("inf", [Inf NaN], "x", Dtype="float32");
tc.verifyEqual(d.Values.inf.Data(:), single([Inf; NaN]));
end

function testIdMadeKeptAndNew(tc)
% The identity: a UUID version 7, made at the first save, kept when saved again to the same
% file, new (the old one as ParentId) when saved to another file or by newId.
f = fullfile(tc.TestData.dir, "id.lbd");
g = fullfile(tc.TestData.dir, "id other.lbd");
d = lbd.Dataset("t");
d.addAxis("x", [1 2]);
d.addValue("y", [1 2], "x");
tc.verifyEmpty(d.Id);
d.save(f);
first = d.Id;
verifyUuid7(tc, first);
tc.verifyEmpty(d.ParentId);
r = lbd.load(f);
tc.verifyEqual(r.Id, first);
r.Description = "edited";
r.save(f);                                                   % the same file: kept
tc.verifyEqual(lbd.load(f).Id, first);
r.save(g);                                                   % another file: new, with its parent
tc.verifyNotEqual(r.Id, first);
verifyUuid7(tc, r.Id);
tc.verifyEqual(r.ParentId, first);
tc.verifyEqual(lbd.load(g).Id, r.Id);
tc.verifyEqual(lbd.load(g).ParentId, first);
tc.verifyEqual(lbd.load(f).Id, first);                       % the original untouched
before = r.Id;
r.newId();
tc.verifyEqual(r.ParentId, before);
verifyUuid7(tc, r.Id);
tc.verifyNotEqual(r.Id, before);
tc.verifyError(@() setId(r), 'MATLAB:class:SetProhibited');  % read-only
end

function setId(d)
d.Id = "x";
end

function testIdNotFromRngAndUnique(tc)
% ids come from the operating system's source: rng(0) doesn't repeat them
ids = strings(1, 2);
for k = 1:2
    rng(0);
    d = lbd.Dataset("t");
    d.addAxis("x", [1 2]);
    d.addValue("y", [1 2], "x");
    d.save(fullfile(tc.TestData.dir, "seeded" + k + ".lbd"));
    ids(k) = d.Id;
end
tc.verifyNotEqual(ids(1), ids(2));
many = strings(1, 10000);
for k = 1:numel(many)
    many(k) = lbd.Dataset.newIdText();
end
tc.verifyEqual(numel(unique(many)), numel(many));
for k = 1:200
    verifyUuid7(tc, many(k));
end
end

function testMalformedIdWarns(tc)
f = fullfile(tc.TestData.dir, "badid.lbd");
d = lbd.Dataset("t");
d.addAxis("x", [1 2]);
d.addValue("y", [1 2], "x");
d.save(f);
fid = H5F.open(f, 'H5F_ACC_RDWR', 'H5P_DEFAULT');
H5A.delete(fid, 'id');
H5F.close(fid);
h5writeatt(f, '/', 'id', 'not-a-uuid');
r = tc.verifyWarning(@() lbd.load(f), 'lbd:badId');
tc.verifyEmpty(r.Id);
end

function verifyUuid7(tc, id)
id = char(id);
tc.verifyEqual(numel(id), 36);
tc.verifyNotEmpty(regexp(id, '^[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$', 'once'), id);
ms = hex2dec([id(1:8) id(10:13)]);
now = posixtime(datetime('now', 'TimeZone', 'UTC')) * 1000;
tc.verifyLessThan(abs(now - ms), 60000, "the time field is now");
end

function testCreatedKeptAndSettable(tc)
f = fullfile(tc.TestData.dir, "created.lbd");
d = lbd.Dataset("t");
d.addAxis("x", [1 2]);
d.addValue("y", [1 2], "x");
tc.verifyEmpty(d.Created);
d.save(f);
first = d.Created;
r = lbd.load(f);
tc.verifyEqual(r.Created, first);
r.Description = "edited later";
r.save(f);
tc.verifyEqual(lbd.load(f).Created, first);                  % saved again: kept
d2 = lbd.Dataset("t", Created="2025-03-01T23:30:00+08:00");
d2.addAxis("x", [1 2]);
d2.addValue("y", [1 2], "x");
d2.save(f);
tc.verifyEqual(lbd.load(f).Created, "2025-03-01T23:30:00+08:00");
d2.Created = datetime(2024, 1, 2, 3, 4, 5, 'TimeZone', '-05:00');
d2.save(f);
tc.verifyEqual(lbd.load(f).Created, "2024-01-02T03:04:05-05:00");
d2.Created = "2024-06-01T12:00:00";                          % no offset: this computer's
d2.save(f);
tc.verifyTrue(startsWith(lbd.load(f).Created, "2024-06-01T12:00:00") && strlength(lbd.load(f).Created) == 25);
for bad = ["yesterday", "2025-03-01", "2025-13-01T00:00:00+00:00"]
    tc.verifyError(@() lbd.Dataset("t", Created=bad), 'lbd:invalid');
end
tc.verifyError(@() lbd.Dataset("t", Created=20250301), 'lbd:invalid');
end

function testVersions(tc)
p = fullfile(tc.TestData.dir, "v.lbd");
makeSweep().save(p);
setVersion(p, "1.7");
tc.verifyWarning(@() lbd.load(p), 'lbd:newerVersion');
setVersion(p, "2.0");
lbd.load(p);                                        % 2.0 is known: no warning
setVersion(p, "2.1");                               % with labels: known too
lbd.load(p);
setVersion(p, "2.2");                               % with categories: known too
lbd.load(p);
setVersion(p, "2.3");
tc.verifyWarning(@() lbd.load(p), 'lbd:newerVersion');
setVersion(p, "3.0");                               % data points on the value: known
lbd.load(p);
setVersion(p, "4.0");
tc.verifyError(@() lbd.load(p), 'lbd:version');
v = lbd.version();
tc.verifyEqual(v.lbd_version, "3.0");
end

function setVersion(p, ver)
fid = H5F.open(p, 'H5F_ACC_RDWR', 'H5P_DEFAULT');
H5A.delete(fid, 'lbd_version');
H5F.close(fid);
h5writeatt(p, '/', 'lbd_version', char(ver));
end

function testReadsPythonExamples(tc)
ex = tc.TestData.examples;
tc.assumeTrue(isfolder(ex), "examples/data not found; make it with: uv run python examples/make_examples.py");
r = lbd.load(fullfile(ex, "2026", "resonator", "power_sweep.lbd"));
tc.verifyEqual(r.Values.S21.Axes, ["power" "freq"]);
tc.verifySize(r.Values.S21.Data, [numel(r.Axes.power.Data) numel(r.Axes.freq.Data)]);
tc.verifyEqual(r.Meta.vna.averages, int64(4));
tc.verifyEqual(string(r.Plot.complex), "db");
t = lbd.load(fullfile(ex, "temperature_map.lbd"));
tc.verifySize(t.Values.temperature.Data, [81 121]);
tc.verifyEqual(t.Values.temperature.Unit, "K");
end

function testSavedViewMustBeAnObject(tc)
d = makeSweep();
p = fullfile(tc.TestData.dir, "view.lbd");
tc.verifyError(@() setProp(d, 'Plot', 5), 'lbd:invalid');          % when it is set
tc.verifyError(@() setProp(d, 'Plot', '[1, 2]'), 'lbd:invalid');
tc.verifyError(@() setProp(d, 'Plot', '{"kind": '), 'lbd:invalid');
tc.verifyFalse(isfile(p));
d.Plot = '{"kind": "heatmap"}';
d.Style = struct("figure", struct("width_mm", 120));
tc.verifyError(@() setProp(d, 'StyleName', ""), 'lbd:invalid');
d.StyleName = "thesis";
d.save(p);
r = lbd.load(p);
tc.verifyEqual(r.Plot.kind, 'heatmap');
end

function testMetaProblemsWarn(tc)
d = makeSweep();
p = fullfile(tc.TestData.dir, "metaodd.lbd");
d.save(p);
h5create(p, "/meta/table", [1 3]);
h5write(p, "/meta/table", [1 2 3]);
fid = H5F.open(p, 'H5F_ACC_RDWR', 'H5P_DEFAULT');
gid = H5G.open(fid, '/meta');
for name = ["a b", "aB"]   % makeValidName("a b") is "aB"
    sid = H5S.create('H5S_SCALAR');
    aid = H5A.create(gid, char(name), 'H5T_NATIVE_DOUBLE', sid, 'H5P_DEFAULT');
    H5A.write(aid, 'H5ML_DEFAULT', 1);
    H5A.close(aid); H5S.close(sid);
end
H5G.close(gid); H5F.close(fid);
tc.verifyWarning(@() lbd.load(p), 'lbd:metaDataset');
r = tc.verifyWarning(@() lbd.load(p), 'lbd:metaKey');      % both kept, each under a field of its own
tc.verifyEqual(numel(fieldnames(r.Meta)), 2);
end

function testInvalidSavedJsonWarns(tc)
d = makeSweep();
p = fullfile(tc.TestData.dir, "badjson.lbd");
d.save(p);
fid = H5F.open(p, 'H5F_ACC_RDWR', 'H5P_DEFAULT');
gid = H5G.create(fid, 'plot', 'H5P_DEFAULT', 'H5P_DEFAULT', 'H5P_DEFAULT');
H5G.close(gid); H5F.close(fid);
h5writeatt(p, '/plot', 'spec', '[1, 2]');
r = tc.verifyWarning(@() lbd.load(p), 'lbd:json');
tc.verifyEmpty(r.Plot);
end

function testAxisElements(tc)
p = fullfile(tc.TestData.dir, "elements.lbd");
d = lbd.Dataset("elements");
d.addAxis("state", [], Elements=["ground" "excited"], Label="Prepared state");
d.addAxis("device", [1 2 5], Elements=["Q1" "état 1" "量子"]);
d.addAxis("one", 7, Elements="only");
d.addAxis("t", linspace(0, 1, 3));
d.addValue("I", zeros(2, 3), ["state" "t"]);
d.save(p);
r = lbd.load(p);
tc.verifyEqual(r.Axes.state.Elements, ["ground" "excited"]);
tc.verifyEqual(double(r.Axes.state.Data'), [0 1]);
tc.verifyEqual(r.Axes.device.Elements, ["Q1" "état 1" "量子"]);
tc.verifyEqual(r.Axes.one.Elements, "only");
tc.verifyEmpty(r.Axes.t.Elements);
tc.verifyEqual(r.LbdVersion, "1.2");
tc.verifyError(@() d.addAxis("x", [0 1], Elements=["a" "b" "c"]), 'lbd:invalid');
tc.verifyError(@() d.addAxis("y"), 'lbd:invalid');
end

function testDataPointShape(tc)
p = fullfile(tc.TestData.dir, "shape.lbd");
d = lbd.Dataset("shape");
d.addAxis("amp", linspace(0, 0.5, 4), Unit="V");
b = reshape(1:12, 4, 3);
v = d.addValue("bloch", b, "amp", Shape=3, Elements=["x" "y" "z"]);
tc.verifyEqual(v.Axes, "amp");                      % what was swept
tc.verifyEqual(v.PointShape, 3);                    % one data point
tc.verifyEqual(v.Dims, {"amp"});
tc.verifyFalse(isfield(d.Axes, "bloch_dim1"));      % a data point isn't a sweep axis
d.addValue("cov", zeros(4, 2, 2), "amp", Shape=[2 2], Elements={["I" "Q"], []}, PointLabels=["row" "column"]);
d.save(p);
r = lbd.load(p);
tc.verifyEqual(r.Values.bloch.Data, b);
tc.verifyEqual(r.Values.bloch.PointShape, 3);
tc.verifyEqual(fieldnames(r.Axes), {'amp'});
tc.verifyEqual(r.Values.bloch.Elements, {["x" "y" "z"]});
tc.verifyEqual(r.Values.cov.Axes, "amp");
tc.verifyEqual(r.Values.cov.PointShape, [2 2]);
tc.verifyEqual(r.Values.cov.Shape, [4 2 2]);
tc.verifyEqual(r.Values.cov.Elements{1}, ["I" "Q"]);
tc.verifyEmpty(r.Values.cov.Elements{2});
% the file (format 3.0): on the value, only swept axes are axes
tc.verifyEqual(string(h5readatt(p, '/', 'lbd_version')), "3.0");
tc.verifyEqual(string(h5readatt(p, '/values/bloch', 'axes')), "amp");
tc.verifyEqual(double(h5readatt(p, '/values/bloch', 'point_shape')), 3);
tc.verifyEqual(jsondecode(char(h5readatt(p, '/values/bloch', 'point_elements'))), {{'x'; 'y'; 'z'}});
tc.verifyEqual(r.Values.cov.PointLabels, ["row" "column"]);
tc.verifyEqual(r.Values.bloch.PointLabels, "");
tc.verifyError(@() d.addValue("c2", zeros(4, 2, 2), "amp", Shape=[2 2], PointLabels="row"), 'lbd:invalid');
% the shape must be said; the value's axes come first
tc.verifyError(@() d.addValue("r", zeros(4, 3), "amp"), 'lbd:invalid');
tc.verifyError(@() d.addValue("r", zeros(3, 4), "amp", Shape=3), 'lbd:invalid');
tc.verifyError(@() d.addValue("r", zeros(4, 3), "amp", Shape=3, Elements=["u" "v"]), 'lbd:invalid');
end

function testCategoriesNameAValuesNumbers(tc)
% plan 19 (19.6): number k is Categories(k+1); the file gets the minor version with them (1.4)
p = fullfile(tc.TestData.dir, "categories.lbd");
d = lbd.Dataset("cat");
d.addAxis("shot", 0:4);
d.addValue("state", [0 1 1 NaN 0], "shot", Categories=["ground" "excited"]);
d.save(p);
r = lbd.load(p);
tc.verifyEqual(r.Values.state.Categories, ["ground" "excited"]);
tc.verifyEqual(r.LbdVersion, "1.4");
tc.verifyError(@() d.addValue("bad", [0 2 1 0 0], "shot", Categories=["ground" "excited"]), 'lbd:invalid');
tc.verifyError(@() d.addValue("half", [0 0.5 1 0 0], "shot", Categories=["ground" "excited"]), 'lbd:invalid');
end

function testFilesOfTheOldFormReadAsTheSameDataPoint(tc)
% LBD 1.2 - 2.1 stored a data point's dimensions as axes with role "point" (plan 19, 19.16)
p = fullfile(tc.TestData.dir, "old_form.lbd");
d = lbd.Dataset("old");
d.addAxis("amp", linspace(0, 0.5, 4));
d.addValue("bloch", reshape(1:12, 4, 3), "amp", Shape=3, Elements=["x" "y" "z"]);
d.save(p);
fid = H5F.open(p, 'H5F_ACC_RDWR', 'H5P_DEFAULT');
did = H5D.open(fid, '/values/bloch');
H5A.delete(did, 'point_shape'); H5A.delete(did, 'point_elements'); H5A.delete(did, 'axes');
H5D.close(did); H5A.delete(fid, 'lbd_version'); H5F.close(fid);
h5writeatt(p, '/', 'lbd_version', '2.1');
h5writeatt(p, '/values/bloch', 'axes', 'amp,bloch_dim1');
h5create(p, '/axes/bloch_dim1', 3, 'Datatype', 'int64');
h5write(p, '/axes/bloch_dim1', int64([0 1 2]));
h5writeatt(p, '/axes/bloch_dim1', 'unit', ''); h5writeatt(p, '/axes/bloch_dim1', 'label', 'bloch');
h5writeatt(p, '/axes/bloch_dim1', 'role', 'point');
r = lbd.load(p);
tc.verifyEqual(fieldnames(r.Axes), {'amp'});
tc.verifyEqual(r.Values.bloch.Axes, "amp");
tc.verifyEqual(r.Values.bloch.PointShape, 3);
tc.verifyEqual(r.Values.bloch.Data, reshape(1:12, 4, 3));
r.save(p);                                          % written again: the new form
tc.verifyEqual(string(h5readatt(p, '/', 'lbd_version')), "3.0");
tc.verifyEqual(string(h5readatt(p, '/values/bloch', 'axes')), "amp");
end

function testBadElementsInAFileWarn(tc)
p = fullfile(tc.TestData.dir, "badelements.lbd");
d = lbd.Dataset("bad");
d.addAxis("state", [], Elements=["ground" "excited"]);
d.save(p);
fid = H5F.open(p, 'H5F_ACC_RDWR', 'H5P_DEFAULT');
did = H5D.open(fid, '/axes/state');
H5A.delete(did, 'elements');
H5D.close(did); H5F.close(fid);
h5writeatt(p, '/axes/state', 'elements', 'one');
r = tc.verifyWarning(@() lbd.load(p), 'lbd:badElements');
tc.verifyEmpty(r.Axes.state.Elements);
end

function d = makePlanned()
d = lbd.Dataset("planned");
d.addAxis("power", linspace(-60, 0, 4), Unit="dBm");
d.addAxis("freq", linspace(6e9, 7e9, 5), Unit="Hz");
d.addAxis("state", [], Elements=["ground" "excited"]);
d.addValue("S21", [], ["power" "freq"], Dtype="complex128");
d.addValue("T", [], "power");
d.addValue("n", [], ["state" "power"], Dtype="int32");
end

function testWriteFillsValues(tc)
d = makePlanned();
tc.verifyTrue(all(isnan(d.Values.S21.Data(:))));
tc.verifySize(d.Values.S21.Data, [4 5]);
tc.verifyEqual(d.Values.n.Measured, false(2, 4));
d.write(power=2, S21=(1:5) * 1i, T=4.2);                 % a trace and a point
d.write(power=3, freq=4, S21=1 + 2i);
d.write(state="excited", power=4, n=7);
d.write("state", 1, "power", 1, "n", 3);                 % any name as text
tc.verifyEqual(d.Values.S21.Data(2, :), (1:5) * 1i);
tc.verifyEqual(d.Values.S21.Data(3, 4), 1 + 2i);
tc.verifyTrue(isnan(d.Values.S21.Data(3, 1)));
tc.verifyEqual(d.Values.T.Data(2), 4.2);
tc.verifyEqual(d.Values.n.Data(2, 4), int32(7));
tc.verifyEqual(nnz(d.Values.n.Measured), 2);
d.write(S21=ones(4, 5));                                 % the whole map
tc.verifyEqual(d.Values.S21.Data, complex(ones(4, 5)));
p = fullfile(tc.TestData.dir, "filled.lbd");
d.save(p);
r = lbd.load(p);
tc.verifyEqual(r.Values.n.Measured, d.Values.n.Measured);
tc.verifyEmpty(r.Values.T.Measured);
tc.verifyEqual(string(h5info(p, '/measured').Datasets.Name), "n");
full = ones(2, 4);                                       % now everything is measured: the points
full(2, 4) = 7;                                          % measured before keep their numbers
full(1, 1) = 3;                                          % (measured data is write-once, plan 31)
d.write(n=full);
d.save(p);
tc.verifyEmpty(lbd.load(p).Values.n.Measured);
end

function testWriteErrors(tc)
d = makePlanned();
tc.verifyError(@() d.write(power=2, S21=ones(1, 4)), 'lbd:invalid');   % 5 frequencies
tc.verifyError(@() d.write(power=9, T=1), 'lbd:invalid');              % out of range
tc.verifyError(@() d.write(power=0, T=1), 'lbd:invalid');              % 1-based
tc.verifyError(@() d.write(freq=1, T=1), 'lbd:invalid');               % T isn't on freq
tc.verifyError(@() d.write(S21=1), 'lbd:invalid');                     % needs the whole map
tc.verifyError(@() d.write(state="mid", power=1, n=1), 'lbd:invalid');
tc.verifyError(@() d.write(state=1, power=1, n=1.5), 'lbd:invalid');
tc.verifyError(@() d.write(power=1, T=1i), 'lbd:invalid');
tc.verifyError(@() d.write(power=1), 'lbd:invalid');                   % no value
tc.verifyError(@() d.write(nope=1, T=1), 'lbd:invalid');
tc.verifyError(@() d.write("power", 1, "power", 2, "T", 1), 'lbd:invalid');
tc.verifyTrue(all(isnan(d.Values.T.Data)));                            % nothing half written
end

function testGrowingAxis(tc)
d = lbd.Dataset("log");
d.addAxis("time", [], Unit="s", Grows=true);
d.addAxis("ch", [1 2]);
d.addValue("T", [], "time");
d.addValue("V", [], ["time" "ch"]);
d.addValue("ok", [], "time", Dtype="bool");
tc.verifyError(@() d.addValue("bad", [], ["ch" "time"]), 'lbd:invalid');
tc.verifyError(@() d.save(fullfile(tc.TestData.dir, "empty.lbd")), 'lbd:invalid');
d.write(time=0.5, T=1, V=[1 2], ok=true);
d.write(time=[1 1.5], T=[2 3]);
tc.verifyEqual(d.Axes.time.Data, [0.5; 1; 1.5]);
tc.verifyEqual(d.Values.T.Data, [1; 2; 3]);
tc.verifyTrue(all(isnan(d.Values.V.Data(2:3, :)), 'all'));
tc.verifyEqual(d.Values.ok.Measured, [true; false; false]);
tc.verifyError(@() d.write(T=1), 'lbd:invalid');
p = fullfile(tc.TestData.dir, "log.lbd");
d.save(p);
r = lbd.load(p);
tc.verifyEqual(r.Axes.time.Data, [0.5; 1; 1.5]);
tc.verifyEqual(r.Values.ok.Measured, [true; false; false]);
end

function w = makeWriter(path)
w = lbd.Writer(path, Title="live", FlushEvery=60);
w.addAxis("power", 1:3);
w.addAxis("freq", linspace(0, 1, 4));
w.addValue("S21", [], ["power" "freq"], Dtype="complex128");
w.addValue("n", [], "power", Dtype="int64");
w.addAxis("time", [], Grows=true);
w.addValue("T", [], "time");
end

function testWriterLive(tc)
p = fullfile(tc.TestData.dir, "live.lbd");
w = makeWriter(p);
w.Meta.sample = "R7";
w.write(power=1, S21=(1:4) + 1i, n=5);
w.write(time=[0 1], T=[10 11]);
w.write(time=2, T=12);
tc.verifyTrue(isfile(p + ".writing"));
tc.verifyEqual(lbd.writingStatus(p + ".writing"), "measuring");
w.flush();
r = tc.verifyWarning(@() lbd.load(p + ".writing"), 'lbd:writing');
tc.verifyEqual(r.Values.S21.Data(1, :), (1:4) + 1i);
tc.verifyEqual(r.Axes.time.Data, [0; 1; 2]);
tc.verifyEqual(r.Values.T.Data, [10; 11; 12]);
tc.verifyError(@() w.addAxis("late", 1), 'lbd:invalid');
tc.verifyError(@() lbd.Writer(p), 'lbd:exists');
tc.verifyError(@() lbd.recover(p + ".writing"), 'lbd:held');
w.write(power=2, S21=ones(1, 4), n=6);
w.Description = "changed while measuring";
out = tc.verifyWarning(@() w.close(), 'lbd:notMeasured');       % n at power 3
tc.verifyEqual(out, p);
tc.verifyFalse(isfile(p + ".writing"));
r = lbd.load(p);
tc.verifyEqual(r.Description, "changed while measuring");
tc.verifyEqual(r.Meta.sample, "R7");
tc.verifyEqual(real(r.Values.S21.Data(2, :)), ones(1, 4));
tc.verifyFalse(isreal(r.Values.S21.Data));
tc.verifyTrue(all(isnan(r.Values.S21.Data(3, :))));
tc.verifyEqual(r.Values.n.Measured, [true; true; false]);
tc.verifyEqual(r.Values.T.Data, [10; 11; 12]);
tc.verifyEqual(r.Id, w.id());
tc.verifyError(@() w.write(power=3, n=1), 'lbd:closed');
end

function testWriterAbortAndRecover(tc)
p = fullfile(tc.TestData.dir, "stopped.lbd");
w = makeWriter(p);
w.write(power=1, S21=(1:4) * 1i, n=1);
w.write(time=0, T=5);
w.abort();
tc.verifyEqual(lbd.writingStatus(p), "stopped");
r = tc.verifyWarning(@() lbd.load(p + ".writing"), 'lbd:writing');
tc.verifyEqual(r.Values.T.Data, 5);
out = lbd.recover(p + ".writing");
tc.verifyEqual(out, p);
tc.verifyFalse(isfile(p + ".writing"));
r = lbd.load(p);
tc.verifyEqual(r.Id, w.id());
tc.verifyEqual(r.Values.S21.Data(1, :), (1:4) * 1i);
tc.verifyEqual(r.Values.n.Measured, [true; false; false]);
end

function testWriterHeartbeat(tc)
% name.lbd.live (spec section 7): how far the measurement is, left by a stop, removed by recover
p = fullfile(tc.TestData.dir, "beat.lbd");
w = makeWriter(p);
w.write(power=1, S21=(1:4) * 1i, n=1);
beat = jsondecode(fileread(p + ".live"));
tc.verifyEqual(beat.lbd_live, 1);
tc.verifyTrue(startsWith(beat.program, "matlab lbd"));
tc.verifyEqual([beat.values.S21.points beat.values.S21.total beat.values.S21.per_write], [4 12 4]);
tc.verifyEqual(beat.values.S21.axes.name, 'power');
tc.verifyEqual(beat.values.S21.axes.index, 0);
w.abort();
tc.verifyTrue(isfile(p + ".live"));               % a stopped measurement keeps it
lbd.recover(p + ".writing");
tc.verifyFalse(isfile(p + ".live"));
w2 = makeWriter(fullfile(tc.TestData.dir, "beat2.lbd"));
w2.write(power=1, S21=(1:4) * 1i, n=1);
w2.close(Stopped=true);                 % only one row: stopped on purpose
tc.verifyFalse(isfile(fullfile(tc.TestData.dir, "beat2.lbd.live")));
end

function testWriterStoppedAndNameTaken(tc)
p = fullfile(tc.TestData.dir, "taken.lbd");
w = makeWriter(p);
w.write(power=1, n=1);
fid = fopen(p, 'w'); fwrite(fid, 'x'); fclose(fid);
out = tc.verifyWarning(@() w.close(Stopped=true), 'lbd:exists');
tc.verifyEqual(out, fullfile(tc.TestData.dir, "taken (2).lbd"));
tc.verifyEqual(lbd.load(out).Values.n.Measured, [true; false; false]);
end

function testWriterRefusals(tc)
tc.verifyError(@() lbd.Writer(fullfile(tc.TestData.dir, "a.h5")), 'lbd:invalid');
d = lbd.Dataset();
d.addAxis("x", 1);
d.addValue("y", 1, "x");
tc.verifyError(@() d.save(fullfile(tc.TestData.dir, "a.lbd.writing")), 'lbd:invalid');
tc.verifyError(@() lbd.writingStatus(fullfile(tc.TestData.dir, "none.lbd")), 'lbd:notFound');
w = lbd.Writer(fullfile(tc.TestData.dir, "meta.lbd"));
w.addAxis("x", 1:2);
w.addValue("y", [], "x");
w.write(x=1, y=1);
tc.verifyError(@() setMetaBad(w, {1}), 'lbd:invalid');           % at once, still measuring
tc.verifyEqual(lbd.writingStatus(fullfile(tc.TestData.dir, "meta.lbd")), "measuring");
w.write(x=2, y=2);
tc.verifyEqual(lbd.load(w.close()).Values.y.Data, [1; 2]);
end

function testRecoverKeepsTheProgramThatMeasured(tc)
% F-1224: Writer stays the program that measured; the recovering one is named in recovered_by
me = "matlab lbd " + lbd.version().package;
for keep = [false true]
    p = string(fullfile(tc.TestData.dir, sprintf("elsewhere%d.lbd", keep)));
    stoppedWriter(p);
    fid = H5F.open(char(p + ".writing"), 'H5F_ACC_RDWR', 'H5P_DEFAULT');   % measured by another language
    H5A.delete(fid, 'writer');
    H5F.close(fid);
    h5writeatt(char(p + ".writing"), '/', 'writer', 'python lbd 2.1.0');
    out = lbd.recover(p + ".writing", Keep=keep);
    r = lbd.load(out);
    tc.verifyEqual(r.Writer, "python lbd 2.1.0");
    tc.verifyEqual(string(h5readatt(char(out), '/', 'recovered_by')), me);
    r.Title = "edited";                              % saved again later: written by this program
    r.save(out);
    tc.verifyEqual(lbd.load(out).Writer, me);
    tc.verifyEqual(string(h5readatt(char(out), '/', 'recovered_by')), me);   % kept, as unknown attributes are
end
end

function w = stoppedWriter(path)
w = lbd.Writer(path, FlushEvery=60);
w.addAxis("x", 1:3);
w.addValue("y", [], "x");
w.write(x=1, y=1.5);
w.abort();
end

function fakeHeartbeat(path, computer)
fid = fopen(path + ".live", 'w');
fprintf(fid, '{"lbd_live": 1, "computer": "%s", "beat_every": 30, "longest_gap": 1.0}', computer);
fclose(fid);
end

function w = stoppedWhileFinishing(tc, path)
% a writer stopped while finishing: the file is left flagged "open for writing" outside SWMR
[~, n, e] = fileparts(path);
w = stoppedWriter(fullfile(tc.TestData.dir, "src-" + n + e));
fid = H5F.open(w.WritingPath, 'H5F_ACC_RDWR', 'H5P_DEFAULT');
copyfile(w.WritingPath, path + ".writing");          % the file as a crash right now leaves it
H5F.close(fid);
delete(w.WritingPath);
end

function testRecoverKeepAndAnotherComputer(tc)
% Keep=true leaves the .writing file and its heartbeat; a heartbeat of another computer,
% changed lately, keeps them too, and says why (plan 23, F-108)
p = fullfile(tc.TestData.dir, "kept.lbd");
w = stoppedWriter(p);
tc.verifyTrue(isfile(p + ".live"));
out = lbd.recover(p + ".writing", Keep=true);
tc.verifyEqual(out, fullfile(tc.TestData.dir, "kept (recovered).lbd"));
tc.verifyTrue(isfile(p + ".writing") && isfile(p + ".live") && ~isfile(p));
r = lbd.load(out);
tc.verifyEqual(r.Values.y.Data(1), 1.5);
tc.verifyEqual(r.Id, w.id());
p = fullfile(tc.TestData.dir, "elsewhere.lbd");
stoppedWriter(p);
fakeHeartbeat(p, "OTHER-PC");
out = tc.verifyWarning(@() lbd.recover(p + ".writing"), 'lbd:elsewhere');
tc.verifyEqual(out, fullfile(tc.TestData.dir, "elsewhere (recovered).lbd"));
tc.verifyTrue(isfile(p + ".writing") && isfile(p + ".live"));
fakeHeartbeat(p, string(java.net.InetAddress.getLocalHost().getHostName()));   % this computer's: a crash here
tc.verifyEqual(lbd.recover(p + ".writing"), p);
tc.verifyFalse(isfile(p + ".writing") || isfile(p + ".live"));
end

function testRecoverAFileStoppedWhileFinished(tc)
% F-100: readers say what happened; recover clears the "open for writing" mark and recovers it
p = fullfile(tc.TestData.dir, "finishing.lbd");
w = stoppedWhileFinishing(tc, p);
here = fullfile(fileparts(mfilename('fullpath')), '..', '+lbd', 'private');
old = cd(here);
back = onCleanup(@() cd(old));
tc.verifyTrue(lbd_superblock("finishing", p + ".writing"));
tc.verifyEqual(lbd_superblock("hash", uint8([])), uint32(hex2dec('deadbeef')));   % lookup3's known values
tc.verifyEqual(lbd_superblock("hash", uint8('Four score and seven years ago')), uint32(hex2dec('17770551')));
clear back
state = warning('off', 'lbd:writing');
restore = onCleanup(@() warning(state));
try
    lbd.load(p + ".writing");
    tc.verifyFail('a file stopped while finished must be refused with what to do');
catch err
    tc.verifyEqual(string(err.identifier), "lbd:stoppedWhileFinished");
    tc.verifyTrue(contains(err.message, "was being finished when its program stopped") && contains(err.message, "lbd.recover"));
end
clear restore
kept = tc.verifyWarning(@() lbd.recover(p + ".writing", Keep=true), 'lbd:repaired');
old = cd(here);
tc.verifyTrue(lbd_superblock("finishing", p + ".writing"));     % kept as it was: a copy was repaired
cd(old);
tc.verifyEqual(lbd.load(kept).Values.y.Data(1), 1.5);
out = tc.verifyWarning(@() lbd.recover(p + ".writing"), 'lbd:repaired');
tc.verifyEqual(out, p);
tc.verifyFalse(isfile(p + ".writing"));
r = lbd.load(p);
tc.verifyEqual(r.Values.y.Data(1), 1.5);
tc.verifyTrue(isnan(r.Values.y.Data(3)));
tc.verifyEqual(r.Id, w.id());
end

function testWriterMode(tc)
% R-1: Mode "x" (the default) refuses an existing file and names the way out; "w" replaces a
% finished file, or a stopped .writing file with its heartbeat; never one being measured
p = fullfile(tc.TestData.dir, "again.lbd");
stoppedWriter(p);
lbd.recover(p + ".writing");
try
    lbd.Writer(p);
    tc.verifyFail('Mode "x" must refuse an existing file');
catch err
    tc.verifyEqual(string(err.identifier), "lbd:exists");
    tc.verifyTrue(contains(err.message, 'exists; use Mode="w" to replace it'));
end
tc.verifyError(@() lbd.Writer(p, "Mode", "a"), 'lbd:invalid');
w = lbd.Writer(p, "Mode", "w", "FlushEvery", 60);
w.addAxis("x", 1:2);
w.addValue("z", [], "x");
tc.verifyTrue(isfile(p));
w.write(x=1, z=7);
tc.verifyTrue(isfile(p) && isfile(p + ".writing"));   % replaced only at the finish (plan 24, B5)
tc.verifyEqual(lbd.load(p).Values.y.Data(1), 1.5);
w.write(x=2, z=8);
tc.verifyEqual(w.close(), p);
r = lbd.load(p);
tc.verifyEqual(r.Values.z.Data, [7; 8]);
tc.verifyFalse(isfield(r.Values, "y"));
q = fullfile(tc.TestData.dir, "stoppedmode.lbd");
stoppedWriter(q);
tc.verifyTrue(isfile(q + ".writing") && isfile(q + ".live"));
w = lbd.Writer(q, Mode="w", FlushEvery=60);
w.addAxis("x", 1);
w.addValue("z", [], "x");
w.write(x=1, z=3);
tc.verifyEqual(w.close(), q);
tc.verifyEqual(lbd.load(q).Values.z.Data, 3);
tc.verifyFalse(isfile(q + ".writing") || isfile(q + ".live"));
m = fullfile(tc.TestData.dir, "measuring.lbd");
running = lbd.Writer(m, FlushEvery=60);
running.addAxis("x", 1:2);
running.addValue("y", [], "x");
running.write(x=1, y=1);
try
    lbd.Writer(m, Mode="w");
    tc.verifyFail('Mode "w" must refuse a file being measured');
catch err
    tc.verifyTrue(contains(err.message, "being measured now") && contains(err.message, 'Mode="w"'));
end
running.close(Stopped=true);
o = fullfile(tc.TestData.dir, "othermode.lbd");
stoppedWriter(o);
fakeHeartbeat(o, "OTHER-PC");
try
    lbd.Writer(o, Mode="w");
    tc.verifyFail('Mode "w" must refuse a file another computer measures');
catch err
    tc.verifyTrue(contains(err.message, "may be measured now on OTHER-PC") && contains(err.message, "never replaced from here"));
end
tc.verifyTrue(isfile(o + ".writing") && isfile(o + ".live"));
end

function testMetaKeysKeptAsInTheFile(tc)
% F-103: keys that aren't MATLAB names are read under a field name of their own and saved back
% under their own key; two keys that would give one field name both stay
p = fullfile(tc.TestData.dir, "oddkeys.lbd");
d = makeSweep();
d.save(p);
fid = H5F.open(p, 'H5F_ACC_RDWR', 'H5P_DEFAULT');
gid = H5G.open(fid, '/meta');
keys = ["with space" "ünï" "a.b" "1st" "aB" "a b"];
for k = 1:numel(keys)
    sid = H5S.create('H5S_SCALAR');
    aid = H5A.create(gid, char(keys(k)), 'H5T_NATIVE_DOUBLE', sid, 'H5P_DEFAULT');
    H5A.write(aid, 'H5ML_DEFAULT', k);
    H5A.close(aid); H5S.close(sid);
end
sub = H5G.create(gid, 'my group', 'H5P_DEFAULT', 'H5P_DEFAULT', 'H5P_DEFAULT');
sid = H5S.create('H5S_SCALAR');
aid = H5A.create(sub, 'x y', 'H5T_NATIVE_DOUBLE', sid, 'H5P_DEFAULT');
H5A.write(aid, 'H5ML_DEFAULT', 9);
H5A.close(aid); H5S.close(sid); H5G.close(sub);
H5G.close(gid); H5F.close(fid);
state = warning('off', 'lbd:metaKey');
r = lbd.load(p);
warning(state);
f = string(fieldnames(r.Meta));
f = f(~cellfun(@(x) isstruct(r.Meta.(x)), cellstr(f)));
values = cellfun(@(x) r.Meta.(x), cellstr(f));
tc.verifyEqual(sort(values(:))', 1:6);                          % none lost
r.Meta.T_new = 5;
q = fullfile(tc.TestData.dir, "oddkeys2.lbd");
r.save(q);
info = h5info(q, '/meta');
tc.verifyEqual(numel(info.Attributes), numel(keys) + 1);        % each key once, none renamed
tc.verifyEqual(h5readatt(q, '/meta', 'T_new'), 5);
for k = 1:numel(keys)
    tc.verifyEqual(h5readatt(q, '/meta', char(keys(k))), k);
end
tc.verifyEqual(string({info.Groups.Name}), "/meta/my group");
tc.verifyEqual(h5readatt(q, '/meta/my group', 'x y'), 9);
% a field added under another field's key is refused, naming both
f = string(fieldnames(r.Meta));
odd = f(cellfun(@(x) isequal(r.Meta.(x), 2), cellstr(f)));        % the field read from "ünï"
r.Meta = setfield(r.Meta, 'renamed', 0); %#ok<SFLD>
r.MetaFromFile.renamed = r.MetaFromFile.(odd);
tc.verifyError(@() r.save(fullfile(tc.TestData.dir, "oddkeys3.lbd")), 'lbd:metaCollision');
end

function testUnreadableLabelSkipped(tc)
% F-106: a label that isn't a JSON list is left out with a warning; the file opens
p = fullfile(tc.TestData.dir, "badlabel.lbd");
d = makeSweep();
d.Labels.Tags = "a";
d.save(p);
fid = H5F.open(p, 'H5F_ACC_RDWR', 'H5P_DEFAULT');
gid = H5G.open(fid, '/labels');
try, H5A.delete(gid, 'users'); catch, end
H5G.close(gid); H5F.close(fid);
h5writeatt(p, '/labels', 'users', 'Ana, Bo');
r = tc.verifyWarning(@() lbd.load(p), 'lbd:badLabel');
tc.verifyEqual(r.Labels.Users, strings(1, 0));
tc.verifyEqual(r.Labels.Tags, "a");
end

function p = fileWithExtras(tc, name)
% A file with what LBD doesn't read (/extra, another group, unknown attributes), typed metadata
% and an axis group whose axis is stored as int32, as another program may write it.
p = fullfile(tc.TestData.dir, name);
d = lbd.Dataset("extras");
d.addGroup("scan");
d.addAxis("A", [], Group="scan");
d.addAxis("x", [1 2 3]);
d.addValue("y", [1 2 3], "x");
d.addValue("f", [], "A");
d.write(A=[1 2], f=[5 6]);
d.Meta.k = 1;
d.save(p);
here = fullfile(fileparts(mfilename('fullpath')), '..', '+lbd', 'private');
old = cd(here);
back = onCleanup(@() cd(old));
fid = H5F.open(p, 'H5F_ACC_RDWR', 'H5P_DEFAULT');
closer = onCleanup(@() H5F.close(fid));
ex = H5G.create(fid, 'extra', 'H5P_DEFAULT', 'H5P_DEFAULT', 'H5P_DEFAULT');
lbd_write_attr(ex, 'note', "tool data");
H5G.close(H5G.create(ex, 'deeper', 'H5P_DEFAULT', 'H5P_DEFAULT', 'H5P_DEFAULT'));
H5G.close(ex);
g = H5G.create(fid, 'zz_unknown_group', 'H5P_DEFAULT', 'H5P_DEFAULT', 'H5P_DEFAULT');
lbd_write_attr(g, 'k', int64(1));
H5G.close(g);
lbd_write_attr(fid, 'zz_root', 1.5);
did = H5D.open(fid, '/axes/x');  lbd_write_attr(did, 'zz_axis', int32(7));  H5D.close(did);
did = H5D.open(fid, '/values/y'); lbd_write_attr(did, 'zz_value', "kept?"); H5D.close(did);
gid = H5G.open(fid, '/axes/scan'); lbd_write_attr(gid, 'zz_group', uint8(1)); H5G.close(gid);
gid = H5G.open(fid, '/meta');
lbd_write_attr(gid, 'i8', int8(-3));
lbd_write_attr(gid, 'f32', single(0.25));
lbd_write_attr(gid, 'serial', intmax('uint64'));
lbd_write_attr(gid, 'one', 5, false, 1);              % a list of one number
lbd_write_attr(gid, 'row', [0 1 2], false, 2);        % a 1-by-3 matrix
lbd_write_attr(gid, 'names', "a", true);              % a list of one text
H5G.close(gid);
H5L.delete(fid, '/axes/scan/A', 'H5P_DEFAULT');      % the group's axis as int32
gid = H5G.open(fid, '/axes/scan');
did = lbd_write_dataset(gid, "A", int32([1; 2]), 1, false);
lbd_write_attr(did, 'unit', ""); lbd_write_attr(did, 'label', "A"); lbd_write_attr(did, 'zz_group_axis', [1 2]);
H5D.close(did); H5G.close(gid);
clear closer back
h5create(p, '/extra/table', [2 2]);
h5write(p, '/extra/table', [1 2; 3 4]);
end

function checkExtras(tc, q)
tc.verifyEqual(h5read(q, '/extra/table'), [1 2; 3 4]);
tc.verifyEqual(string(h5readatt(q, '/extra', 'note')), "tool data");
tc.verifyEqual(h5readatt(q, '/zz_unknown_group', 'k'), int64(1));
tc.verifyEqual(h5readatt(q, '/', 'zz_root'), 1.5);
tc.verifyEqual(h5readatt(q, '/axes/x', 'zz_axis'), int32(7));
tc.verifyEqual(string(h5readatt(q, '/values/y', 'zz_value')), "kept?");
tc.verifyEqual(h5readatt(q, '/axes/scan', 'zz_group'), uint8(1));
tc.verifyEqual(h5readatt(q, '/axes/scan/A', 'zz_group_axis'), [1; 2]);
tc.verifyClass(h5read(q, '/axes/scan/A'), 'int32');
info = h5info(q, '/meta');
for a = info.Attributes'
    switch a.Name
        case 'i8', tc.verifyEqual(a.Value, int8(-3));
        case 'f32', tc.verifyEqual(a.Value, single(0.25));
        case 'serial', tc.verifyEqual(a.Value, intmax('uint64'));
        case 'one', tc.verifyEqual(a.Dataspace.Size, 1);              % still a list
        case 'row', tc.verifyEqual(a.Dataspace.Size, [3 1]);         % still 1-by-3 (MATLAB order)
        case 'names', tc.verifyEqual(a.Dataspace.Type, 'simple');    % still a list
    end
end
end

function testLoadSaveKeepsWhatLbdDoesntRead(tc)
% F-102 and F-104: /extra, other groups, unknown attributes and the stored types and shapes of
% metadata survive a load -> save, also when one entry is changed
p = fileWithExtras(tc, "extras.lbd");
r = lbd.load(p);
tc.verifyClass(r.Meta.i8, 'int8');
r.Meta.k = 2;
q = fullfile(tc.TestData.dir, "extras2.lbd");
r.save(q);
checkExtras(tc, q);
tc.verifyEqual(lbd.load(q).Meta.k, 2);
lbd.load(p).save(p);                                % saved in its own place
checkExtras(tc, p);
o = lbd.open(p, Mode="r+");                         % opened, saved as a copy
o.save(fullfile(tc.TestData.dir, "extras3.lbd"));
o.close();
checkExtras(tc, fullfile(tc.TestData.dir, "extras3.lbd"));
o = lbd.open(p, Mode="r+");                         % opened, saved in place
o.Meta.k = 3;
o.save();
o.close();
checkExtras(tc, p);
end

function testSaveRefusesAnAxisWithNaNKeepingARescueFile(tc)
% A fixed axis must be finite (spec 1.2, plan 23): a save refuses it and keeps everything in a
% rescue file, which lbd.recover reads back
d = lbd.Dataset("rescue me");
d.addAxis("x", [0 NaN 2]);
d.addValue("y", [1 2 3], "x", Unit="V");
d.Meta.k = 4;
p = fullfile(tc.TestData.dir, "nanaxis.lbd");
try
    d.save(p);
    tc.verifyFail('an axis with NaN must not be saved');
catch err
    tc.verifyTrue(contains(err.message, 'axis "x"') && contains(err.message, ".rescue"));
end
tc.verifyFalse(isfile(p));
s = lbd.recover(p + ".rescue");
tc.verifyEqual(s.title, "rescue me");
tc.verifyEqual(s.values.y.data, [1; 2; 3]);
tc.verifyEqual(s.values.y.unit, "V");
tc.verifyEqual(s.values.y.axes, "x");
tc.verifyEqual(s.meta.k, 4);
tc.verifyTrue(contains(s.error, "NaN"));
end

function testProgramHoldingAFileIsNamed(tc)
% The messages about a file another program keeps open name that program; a folder on a network
% share is noticed. The helpers are private: called from their folder.
p = fullfile(tc.TestData.dir, "held.txt");
fid = fopen(p, 'w'); fprintf(fid, 'x'); fclose(fid);
private = fullfile(fileparts(which('lbd.load')), 'private');
back = cd(private);
restore = onCleanup(@() cd(back));
tc.verifyEqual(lbd_who_has_open(fullfile(tc.TestData.dir, "nobody.txt")), "");
tc.verifyFalse(lbd_on_network_share(tc.TestData.dir));
if ispc
    tc.verifyTrue(lbd_on_network_share("\\server\share\data"));
end
if ispc || ~system('command -v lsof >/dev/null')
    holder = java.lang.ProcessBuilder({'powershell', '-NoProfile', '-Command', ...
        sprintf('$f = [IO.File]::Open(''%s'', ''Open''); Start-Sleep 30', p)});
    if ~ispc
        holder = java.lang.ProcessBuilder({'sh', '-c', sprintf('exec 3<"%s"; sleep 30', p)});
    end
    proc = holder.start();
    stop = onCleanup(@() proc.destroy());
    named = "";
    for k = 1:100
        named = lbd_who_has_open(p);
        if named ~= "", break; end
        pause(0.2);
    end
    tc.verifyNotEmpty(char(named));
end
end

% ---- axis groups (format 2.0): the data API's cases --------------------------------

function d = groupCase2()
% Case 2: group A -> B, B chosen per A (A=1: B=10; A=2: B=10, 20; A=3: B=15, 25, 35)
d = lbd.Dataset("case 2");
d.addGroup("AB");
d.addAxis("A", [], Group="AB");
d.addAxis("B", [], Group="AB");
d.addValue("f", [], ["A" "B"]);
d.addValue("q", [], "A");
bs = {10, [10 20], [15 25 35]};
for a = 1:3
    for b = bs{a}
        d.write(A=a, B=b, f=100 * a + b);
    end
    d.write(A=a, q=1.5 * a);
end
end

function d = groupCase4(byParent)
% Case 4: group A -> B -> C, B in 0:A-1, C in 0:B-1; f per (A, B), g per (A, B, C)
d = lbd.Dataset("case 4");
d.addGroup("ABC");
for a = ["A" "B" "C"], d.addAxis(a, [], Group="ABC"); end
d.addValue("f", [], ["A" "B"]);
d.addValue("g", [], "ABC");
for a = 1:3
    if byParent, i = d.write(A=a); end
    for b = 0:a - 1
        c = 0:b - 1;
        if byParent
            k = d.write(Parent=i, B=b, f=10 * a + b);
            d.write(Parent=k, C=c, g=100 * a + 10 * b + c);
        else
            d.write(A=a, B=b, f=10 * a + b);
            d.write(A=a, B=b, C=c, g=100 * a + 10 * b + c);
        end
    end
end
end

function testGroupCase2(tc)
for loaded = [false true]
    d = groupCase2();
    if loaded
        p = fullfile(tc.TestData.dir, "case2.lbd");
        d.save(p);
        d = lbd.load(p);
        tc.verifyEqual(d.LbdVersion, "2.0");
    end
    tc.verifyEqual(d.Groups.AB.Order, ["A" "B"]);
    tc.verifyEqual(d.Axes.A.Data', [1 2 3]);
    tc.verifyEqual(d.Axes.B.Data', [10 10 20 15 25 35]);
    tc.verifyEqual(d.Axes.B.Parent', int64([1 2 2 3 3 3]));         % from 1 in MATLAB
    tc.verifyEqual(d.Axes.B.Group, "AB");
    f = d.Values.f;
    tc.verifyEqual(f.Axes, ["A" "B"]);
    tc.verifyEqual(f.Dims, {["A" "B"]});
    tc.verifyEqual(f.Data', [110 210 220 315 325 335]);
    tc.verifyEqual(d.Values.q.Dims, {"A"});
    c = d.coords("f");
    tc.verifyEqual(c.A', [1 2 2 3 3 3]);
    tc.verifyEqual(c.B', [10 10 20 15 25 35]);
    m = d.toDense("f");
    tc.verifyEqual(m.Axes.B.Data', [10 15 20 25 35]);
    expected = nan(3, 5);
    expected(1, 1) = 110; expected(2, 1) = 210; expected(2, 3) = 220;
    expected(3, 2) = 315; expected(3, 4) = 325; expected(3, 5) = 335;
    tc.verifyEqual(m.Values.f.Data, expected);
    tc.verifyEqual(m.Values.f.Dims, {"A", "B"});
    r = d.rows("f", By="A");
    tc.verifyEqual([r{:, 1}], [1 2 3]);
    tc.verifyEqual(r{3, 2}.Axes.B.Data', [15 25 35]);
    tc.verifyEqual(r{3, 2}.Values.f.Data', [315 325 335]);
end
end

function testGroupCase4BothWays(tc)
a = groupCase4(false);
b = groupCase4(true);
for d = {a, b}
    d = d{1}; %#ok<FXSET>
    tc.verifyEqual(d.Axes.B.Data', [0 0 1 0 1 2]);
    tc.verifyEqual(d.Axes.C.Data', [0 0 0 1]);
    tc.verifyEqual(d.Axes.C.Parent', int64([3 5 6 6]));
    tc.verifyEqual(d.Values.f.Data', [10 20 21 30 31 32]);
    tc.verifyEqual(d.Values.g.Data', [210 310 320 321]);
end
p = fullfile(tc.TestData.dir, "case4.lbd");
a.save(p);
tc.verifyEqual(h5read(p, '/axes/ABC/C._parent')', int64([2 4 5 5]));   % from 0 in the file
tc.verifyEqual(string(h5readatt(p, '/values/g', 'axes')), "A,B,C");
r = lbd.load(p);
g = r.toDense("g");
tc.verifyEqual(size(g.Values.g.Data), [2 2 2]);
tc.verifyEqual(g.Axes.A.Data', [2 3]);
rows = r.rows("g", By="A");
tc.verifyEqual(rows{3, 2}.Groups.ABC.Order, ["B" "C"]);
tc.verifyEqual(rows{3, 2}.Axes.C.Parent', int64([2 3 3]));
tc.verifyEqual(rows{3, 2}.Values.g.Data', [310 320 321]);
byB = r.rows("g", By="B");
tc.verifyEqual(byB{6, 1}, [3 2]);
tc.verifyEqual(byB{6, 2}.Axes.C.Data', [0 1]);
end

function testGroupWithFixedAxisAndMatrix(tc)
d = lbd.Dataset("case 3 and 5b");
d.addGroup("AB");
d.addAxis("A", [], Group="AB");
d.addAxis("B", [], Group="AB");
d.addAxis("C", [0.1 0.2 0.3]);
d.addValue("h", [], ["A" "B" "C"]);
d.addValue("cov", [], ["A" "B"], Shape=[2 2]);
d.write(A=1, B=[10 20], h=[1 2 3; 4 5 6], cov=ones(2, 2, 2));
d.write(A=2, B=10, C=2, h=7);
tc.verifyEqual(d.Values.h.Dims, {["A" "B"], "C"});
tc.verifyEqual(d.Values.h.Data(3, :), [NaN 7 NaN]);
tc.verifyEqual(size(d.Values.cov.Data), [3 2 2]);
p = fullfile(tc.TestData.dir, "case3.lbd");
d.save(p);
r = lbd.load(p);
tc.verifyEqual(r.Values.h.Data, d.Values.h.Data);
tc.verifyEqual(r.Values.cov.PointShape, [2 2]);
m = r.toDense("h");
tc.verifyEqual(size(m.Values.h.Data), [2 2 3]);
tc.verifyEqual(squeeze(m.Values.h.Data(1, 2, :))', [4 5 6]);
end

function testGroupRefusalsAndNearEqual(tc)
d = groupCase2();
tc.verifyError(@() d.write(B=10, f=1), 'lbd:invalid');           % B only under A
tc.verifyError(@() d.write(A=3, f=1), 'lbd:invalid');            % f needs B too
tc.verifyError(@() d.write(A=NaN, B=1, f=1), 'lbd:invalid');
tc.verifyError(@() d.addValue("x", [], "B"), 'lbd:invalid');     % an inner axis alone
tc.verifyError(@() d.toDense("f", Limit=10), 'lbd:invalid');
tc.verifyEqual(numel(d.Axes.B.Data), 6);
e = lbd.Dataset();
e.addGroup("AB");
e.addAxis("A", [], Group="AB");
e.addAxis("B", [], Group="AB");
e.addValue("f", [], ["A" "B"]);
e.write(A=0.3, B=1, f=1);
tc.verifyWarning(@() e.write(A=0.1 + 0.2, B=2, f=2), 'lbd:nearEqual');
tc.verifyWarning(@() e.toDense("f"), 'lbd:nearEqual');
m = e.toDense("f", Round=9);
tc.verifyEqual(size(m.Values.f.Data), [1 2]);
m = e.toDense("f", RelTol=1e-9);
tc.verifyEqual(m.Values.f.Data, [1 2]);
m = e.toDense("f", AbsTol=1e-9);
tc.verifyEqual(m.Values.f.Data, [1 2]);
% the old names (before 2.1) say what they are called now
tc.verifyError(@() e.toDense("f", RTol=1e-9), 'lbd:invalid');
tc.verifyError(@() e.toDense("f", ATol=1e-9), 'lbd:invalid');
try
    e.toDense("f", RTol=1e-9);
catch err
    tc.verifySubstring(err.message, "RTol was renamed RelTol");
end
end

function testWriterGroupLive(tc)
p = fullfile(tc.TestData.dir, "live_group.lbd");
w = lbd.Writer(p, Title="variable");
w.addGroup("ABC");
for a = ["A" "B" "C"], w.addAxis(a, [], Group="ABC"); end
w.addValue("f", [], ["A" "B"]);
w.addValue("g", [], "ABC");
w.addValue("n", [], "A", Dtype="int16");
for a = 1:3
    i = w.write(A=a, n=a);
    tc.verifyEqual(i, a);
    for b = 0:a - 1
        k = w.write(Parent=i, B=b, f=10 * a + b);
        c = 0:b - 1;
        w.write(Parent=k, C=c, g=100 * a + 10 * b + c);
    end
end
w.flush();
live = tc.verifyWarning(@() lbd.load(w.WritingPath), 'lbd:writing');
w.close();
r = lbd.load(p);
tc.verifyEqual(r.LbdVersion, "2.0");
tc.verifyEqual(r.Axes.C.Parent', int64([3 5 6 6]));
tc.verifyEqual(r.Values.g.Data', [210 310 320 321]);
tc.verifyEqual(r.Values.f.Data', [10 20 21 30 31 32]);
tc.verifyEqual(r.Values.n.Data', int16([1 2 3]));
tc.verifyEmpty(r.Values.n.Measured);
end

% ---- lbd.open: read only what is needed (plan 6d) ---------------------------------------

function p = bigFile(tc)
p = fullfile(tc.TestData.dir, "big_" + string(randi(1e9)) + ".lbd");
d = lbd.Dataset("big");
d.addAxis("power", 1:6);
d.addAxis("freq", 1:50);
d.addValue("S", reshape(0:299, 50, 6)' + 1i, ["power" "freq"]);
d.addValue("ok", mod(0:5, 2) == 0, "power");
d.addValue("n", [], "power", Dtype="int16");
d.write(power=2, n=7);
d.addValue("q", 2.5);
d.Meta.T_mK = 12;
d.save(p, Compression=true);
end

function testOpenReadsParts(tc)
p = bigFile(tc);
whole = lbd.load(p);
d = lbd.open(p);
closer = onCleanup(@() d.close());
x = d.Values.S.Data;
tc.verifyClass(x, 'lbd.OnDisk');
tc.verifyEqual(size(x), [6 50]);
tc.verifyEqual(x(4, :), whole.Values.S.Data(4, :));
tc.verifyEqual(x(2:3, [10 3 3]), whole.Values.S.Data(2:3, [10 3 3]));
tc.verifyEqual(x(end, end), whole.Values.S.Data(end, end));
tc.verifyEqual(x(:, :), whole.Values.S.Data);
tc.verifyEqual(d.Values.ok.Data(:), whole.Values.ok.Data(:));
tc.verifyEqual(d.Values.n.Measured(:), whole.Values.n.Measured(:));
tc.verifyEqual(d.Values.q.Data(), 2.5);
tc.verifyEqual(d.Meta.T_mK, whole.Meta.T_mK);
tc.verifyError(@() x(7, 1), 'lbd:invalid');
d.close();
tc.verifyError(@() x(1, 1), 'lbd:closed');
end

function testOpenModes(tc)
p = bigFile(tc);
d = lbd.open(p);
tc.verifyError(@() d.write(power=1, n=1), 'lbd:readOnly');
tc.verifyError(@() d.save(fullfile(tc.TestData.dir, "nope.lbd")), 'lbd:readOnly');
d.close();
d = lbd.open(p, Mode="r+");
tc.verifyError(@() d.write(power=3, S=zeros(1, 50)), 'lbd:dataProtected');   % S is measured (plan 31)
d.write(power=5, n=9);                                  % n wasn't measured at power 5: free
d.close();
tc.verifyEqual(lbd.load(p).Values.S.Data(3, :), (100:149) + 1i);   % as it was (bigFile)
tc.verifyEmpty(lbd.load(p).Edited);
d = lbd.open(p, Mode="r+", Overwrite=true);             % on purpose
d.write(power=3, S=zeros(1, 50));
d.Meta.checked = 1;
d.save();
copy = d.save(fullfile(tc.TestData.dir, "copy_" + string(randi(1e9)) + ".lbd"));
tc.verifyEqual(d.Path, p);
d.close();
r = lbd.load(p);
tc.verifyEqual(r.Edited{1}.Changed, "values/S");
tc.verifyEqual(real(r.Values.S.Data(3, :)), zeros(1, 50));          % MATLAB drops an all-zero imaginary part
tc.verifyEqual(r.Values.n.Data(5), int16(9));
tc.verifyEqual(r.Meta.checked, 1);
c = lbd.load(copy);
tc.verifyEqual(c.Values.S.Data, r.Values.S.Data);
tc.verifyEqual(c.ParentId, r.Id);
end

function testOpenGroupsAndRows(tc)
p = fullfile(tc.TestData.dir, "open_groups.lbd");
groupCase4(true).save(p);
d = lbd.open(p);
closer = onCleanup(@() d.close());
r = d.rows("g", By="A");
tc.verifyEqual(r{3, 2}.Values.g.Data', [310 320 321]);
tc.verifyEqual(d.toDense("f").Values.f.Data(3, :), [30 31 32]);
tc.verifyEqual(d.coords("g").C', [0 0 0 1]);
end

% ---- labels (plan 17, spec section 1.9) ---------------------------------------------------------

function testLabelsRoundTrip(tc)
d = makeSweep();
tc.verifyEqual(d.Labels.Written, "");
d.Labels.Star = true;
d.Labels.Project = " Chip 3 / Cooldown 7 ";
d.Labels.Users = "Ana";
d.addTags(["calibration" "b"]);
d.Labels.Comment = "first try";
p = d.save(fullfile(tc.TestData.dir, "labels.lbd"));
r = lbd.load(p);
tc.verifyEqual(r.LbdVersion, "1.3");
tc.verifyTrue(r.Labels.Star);
tc.verifyEqual(r.Labels.Project, "Chip 3/Cooldown 7");
tc.verifyEqual(r.Labels.Users, "Ana");
tc.verifyEqual(r.Labels.Tags, ["b" "calibration"]);
tc.verifyEqual(r.Labels.Comment, "first try");
tc.verifyEqual(r.Labels.Written, d.Labels.Written);
tc.verifyTrue(endsWith(r.Labels.Written, "Z"));
r.Title = "again";
r.save(p);                                         % kept by a save
tc.verifyEqual(lbd.labels(p).Tags, ["b" "calibration"]);
c = r.save(fullfile(tc.TestData.dir, "labels_copy.lbd"));   % and by a copy
tc.verifyEqual(lbd.labels(c).Written, d.Labels.Written);
o = lbd.open(p, Mode="r+");
L = o.Labels; L.Users(end+1) = "Bo"; o.Labels = L;
o.save();
o.close();
tc.verifyEqual(lbd.labels(p).Users, ["Ana" "Bo"]);
end

function testLabelsAreCheckedWhenSet(tc)
d = makeSweep();
tc.verifyError(@() setLabel(d, 'Star', "yes"), 'lbd:labels');
tc.verifyError(@() setLabel(d, 'Tags', "a//b"), 'lbd:labels');
tc.verifyError(@() setLabel(d, 'Comment', 3), 'lbd:labels');
tc.verifyError(@() setAll(d, struct('Stars', true)), 'lbd:labels');
tc.verifyFalse(d.Labels.Star);
tc.verifyEqual(d.Labels.Written, "");
end

function setLabel(d, key, value)
L = d.Labels;
L.(key) = value;
d.Labels = L;
end

function setAll(d, value)
d.Labels = value;
end

function testSetLabelsOnAFile(tc)
p = makeSweep().save(fullfile(tc.TestData.dir, "set_labels.lbd"));
tc.verifyEqual(lbd.labels(p).Written, "");
L = lbd.setLabels(p, Tags="a", Users="Ana", Star=true);
tc.verifyEqual(L.Tags, "a");
tc.verifyEqual(lbd.info(p).LbdVersion, "1.3");
lbd.setLabels(p, Tags="b");
tc.verifyEqual(lbd.labels(p).Tags, ["a" "b"]);
lbd.setLabels(p, Tags="c", Replace=true);
tc.verifyEqual(lbd.labels(p).Tags, "c");
L = lbd.removeLabels(p, Tags=["c" "not there"], Users="Ana");
tc.verifyEmpty(L.Tags);
tc.verifyEmpty(L.Users);
tc.verifyTrue(L.Star);
tc.verifyError(@() lbd.setLabels(p), 'lbd:labels');
tc.verifyError(@() lbd.setLabels(p, Tags="/"), 'lbd:labels');
tc.verifyError(@() lbd.setLabels(p + ".writing", Star=true), 'lbd:writing');
g = groupCase2().save(fullfile(tc.TestData.dir, "set_labels_group.lbd"));
lbd.setLabels(g, Star=true);
tc.verifyEqual(lbd.info(g).LbdVersion, "2.1");
end


function testARelativePathIsFromTheCurrentFolder(tc)
% Java writes a relative path out from the folder MATLAB started in: after a CD the labels went to another file, or failed.
folder = tempname();
mkdir(folder);
before = cd(folder);
back = onCleanup(@() cd(before));
d = lbd.Dataset("t");
d.addAxis("x", 1:3);
d.addValue("y", 1:3, "x");
d.save("here.lbd");
lbd.setLabels("here.lbd", Tags="new");
L = lbd.labels("here.lbd");
verifyEqual(tc, L.Tags, "new");
d = lbd.load("here.lbd");
d.Title = "again";
d.save(fullfile(folder, "here.lbd"));        % the same file: not a new measurement beside it
verifyEqual(tc, lbd.info("here.lbd").Title, "again");
clear back
end

function testWriterLabels(tc)
p = fullfile(tc.TestData.dir, "live_labels.lbd");
w = makeWriter(p);
w.Labels.Star = true;
w.write(power=1, S21=(1:4) + 1i, n=5);
pause(0.01);
w.addTags("while measuring");
at = w.Labels.Written;
tc.verifyWarning(@() w.close(), 'lbd:notMeasured');
r = lbd.load(p);
tc.verifyEqual(r.LbdVersion, "1.3");
tc.verifyTrue(r.Labels.Star);
tc.verifyEqual(r.Labels.Tags, "while measuring");
tc.verifyEqual(r.Labels.Written, at);              % the time they were set, not the finish
end

% ---- a save never loses the data (plan 17) ------------------------------------------------------

function testSettingsAreCheckedWhenSet(tc)
d = makeSweep();
tc.verifyError(@() setProp(d, 'Meta', struct('x', {{1, "a"}})), 'lbd:invalid');
tc.verifyError(@() setProp(d, 'Plot', 5), 'lbd:invalid');
tc.verifyError(@() setProp(d, 'Created', "yesterday"), 'lbd:invalid');
tc.verifyError(@() setProp(d, 'StyleName', ""), 'lbd:invalid');
tc.verifyEmpty(fieldnames(d.Meta));
tc.verifyEmpty(d.check());
p = fullfile(tc.TestData.dir, "nowhere", "a.lbd");
[~, report] = d.save(p, DryRun=true);
tc.verifyEqual([report.Problems.Where], "path");
tc.verifyFalse(isfolder(fullfile(tc.TestData.dir, "nowhere")));
end

function setProp(d, name, value)
d.(name) = value;
end

function setMetaBad(d, value)
d.Meta.bad = value;
end

% ---- file safety on one computer (plan 24, spec 7 and 7.1) ---------------------------------------

function out = forcedLog()
% What lbd_force_to_disk forced since the last call (a private helper: called from its folder).
back = cd(fullfile(fileparts(which('lbd.load')), 'private'));
restore = onCleanup(@() cd(back));
out = lbd_force_to_disk("log");
end

function testEveryRenameIsForcedFirst(tc)
% B1: a new file is on the disk before it replaces the old one; a file changed in place is
% forced after it is closed. A forced temporary file can only have been forced before its rename.
forcedLog();
p = fullfile(tc.TestData.dir, "durable.lbd");
d = makeSweep();
d.save(p);
d.Title = "again";
d.save(p);                                         % over the old one
forced = forcedLog();
tc.verifyEqual(sum(forced == "file: " + fullfile(tc.TestData.dir, "~durable.lbd." + string(feature('getpid')) + ".tmp")), 2);
if ~ispc
    tc.verifyEqual(sum(startsWith(forced, "folder: ")), 2);
end
lbd.setLabels(p, Star=true);
forced = forcedLog();                              % made on a copy, which then takes the file's place
tc.verifyEqual(forced(1), "file: " + fullfile(tc.TestData.dir, "~durable.lbd." + string(feature('getpid')) + ".tmp"));
o = lbd.open(p, Mode="r+");
o.Title = "in place";
o.save();
o.close();
tc.verifyEqual(unique(forcedLog()), "file: " + p);
q = fullfile(tc.TestData.dir, "durable_live.lbd");
w = makeWriter(q);
w.write(power=1, n=1);
forcedLog();
w.Description = "set after the start";
tc.verifyEqual(w.close(Stopped=true), q);
forced = forcedLog();
tc.verifyEqual(forced(1), "file: " + q + ".writing");
tc.verifyEqual(lbd.load(q).Description, "set after the start");
end

function fakeOldHeartbeat(path, text)
% a heartbeat file holding TEXT, last changed a day ago (as this computer's clock sees it)
fid = fopen(path + ".live", 'w');
fprintf(fid, '%s', text);
fclose(fid);
java.io.File(char(path + ".live")).setLastModified(java.lang.System.currentTimeMillis() - 86400e3);
end

function testHeartbeatOfAnotherComputerIsNeverJudgedByItsTime(tc)
% B4 (spec 7): a heartbeat naming another computer, or none, or that can't be read, means the
% measurement may still run there, however old the file's time: recover makes a copy and keeps
% it, Mode="w" refuses. This computer's own stopped heartbeat: removed as before.
cases = { ...
    '{"lbd_live": 1, "computer": "OTHER-PC", "beat_every": 30, "longest_gap": 1.0}', "OTHER-PC"; ...
    '{"lbd_live": 1, "beat_every": 30}', "another computer"; ...
    '{"lbd_live": 1, "computer": "", "beat_every": 30}', "another computer"; ...
    'not json', "another computer"};
for k = 1:size(cases, 1)
    p = fullfile(tc.TestData.dir, "oldbeat" + k + ".lbd");
    stoppedWriter(p);
    fakeOldHeartbeat(p, cases{k, 1});
    try
        lbd.Writer(p, Mode="w");
        tc.verifyFail('Mode "w" must refuse a file that may be measured elsewhere');
    catch err
        tc.verifyEqual(string(err.identifier), "lbd:held");
        tc.verifyTrue(contains(err.message, "oldbeat" + k + ".lbd.writing may be measured now on " + cases{k, 2} + ...
            "; it is never replaced from here. Remove it on " + cases{k, 2} + ", or by hand once you know it stopped."), err.message);
    end
    out = tc.verifyWarning(@() lbd.recover(p + ".writing"), 'lbd:elsewhere');
    tc.verifyEqual(out, fullfile(tc.TestData.dir, "oldbeat" + k + " (recovered).lbd"));
    tc.verifyTrue(isfile(p + ".writing") && isfile(p + ".live"));
end
p = fullfile(tc.TestData.dir, "oldbeat_here.lbd");
stoppedWriter(p);                                       % this computer's own heartbeat, a day old
java.io.File(char(p + ".live")).setLastModified(java.lang.System.currentTimeMillis() - 86400e3);
tc.verifyEqual(lbd.recover(p + ".writing"), p);
tc.verifyFalse(isfile(p + ".writing") || isfile(p + ".live"));
q = fullfile(tc.TestData.dir, "oldbeat_here_w.lbd");
stoppedWriter(q);
w = lbd.Writer(q, Mode="w", FlushEvery=60);
w.addAxis("x", 1);
w.addValue("z", [], "x");
w.write(x=1, z=3);
tc.verifyEqual(w.close(), q);
end

function testModeWKilledBeforeTheFinishKeepsTheOldFile(tc)
% B5 (plan 24, decision 9): Mode="w" keeps the old name.lbd until the finish replaces it. A
% MATLAB stopped dead while measuring (its process halted, as by a kill) leaves it as it was,
% beside the new .writing file.
p = fullfile(tc.TestData.dir, "killed.lbd");
d = makeSweep();
d.save(p);
before = fileBytes(p);
child = ['addpath(getenv(''LBD_TEST_LANG'')); ' ...
    'w = lbd.Writer(getenv(''LBD_TEST_FILE''), Mode=''w'', FlushEvery=60); ' ...
    'w.addAxis(''x'', 1:3); w.addValue(''y'', [], ''x''); w.write(x=1, y=4.5); w.flush(); ' ...
    'java.lang.Runtime.getRuntime().halt(3);'];
exitCode = runMatlab(tc, child, struct('LBD_TEST_LANG', fullfile(fileparts(mfilename('fullpath')), '..'), ...
    'LBD_TEST_FILE', p));
tc.verifyNotEqual(exitCode, 0);                     % halted, not finished
tc.verifyTrue(isfile(p + ".writing"));
tc.verifyEqual(fileBytes(p), before);                % the old file, unchanged
tc.verifyEqual(lbd.load(p).Values.S21.Data, d.Values.S21.Data);
tc.verifyEqual(lbd.writingStatus(p), "stopped");
r = tc.verifyWarning(@() lbd.load(p + ".writing"), 'lbd:writing');
tc.verifyEqual(r.Values.y.Data(1), 4.5);
end

function b = fileBytes(path)
fid = fopen(path, 'r');
b = fread(fid, Inf, '*uint8');
fclose(fid);
end

function exitCode = runMatlab(tc, code, env)
% Run CODE in another MATLAB (matlab -batch) with the environment variables ENV; its exit code.
% Its output goes to a log in the test folder, shown when it fails to end. Where no other MATLAB can
% start (GitHub's MATLAB action licenses only its own), the test is not run, saying why.
childMatlabRuns(tc);
pb = java.lang.ProcessBuilder({fullfile(matlabroot, 'bin', 'matlab'), '-batch', code});
for name = string(fieldnames(env))'
    pb.environment().put(char(name), char(env.(name)));
end
log = fullfile(tc.TestData.dir, "child-" + string(feature('getpid')) + ".log");
pb.redirectErrorStream(true);
pb.redirectOutput(java.io.File(char(log)));
proc = pb.start();
stop = onCleanup(@() proc.destroy());
if ~proc.waitFor(600, java.util.concurrent.TimeUnit.SECONDS)
    tc.assertFail("the other MATLAB didn't end in 10 minutes: " + fileread(log));
end
exitCode = proc.exitValue();
end

function childMatlabRuns(tc)
% Whether another MATLAB starts here (asked once): if not, the calling test is not run, with the
% other MATLAB's own words.
persistent said
if isempty(said)
    pb = java.lang.ProcessBuilder({fullfile(matlabroot, 'bin', 'matlab'), '-batch', 'exit(0)'});
    log = string(tempname) + ".log";
    pb.redirectErrorStream(true);
    pb.redirectOutput(java.io.File(char(log)));
    proc = pb.start();
    if ~proc.waitFor(600, java.util.concurrent.TimeUnit.SECONDS)
        proc.destroy();
        said = "another MATLAB didn't start in 10 minutes";
    elseif proc.exitValue() ~= 0
        said = "another MATLAB can't start here (exit code " + proc.exitValue() + "): " ...
            + strtrim(string(fileread(log)));
    else
        said = "";
    end
    if isfile(log), delete(log); end
end
tc.assumeEqual(said, "", "this test runs another MATLAB, and " + said);
end

function out = callPrivate(fn, varargin)
% A private helper of lbd, called from its folder.
back = cd(fullfile(fileparts(which('lbd.load')), 'private'));
restore = onCleanup(@() cd(back));
out = feval(fn, varargin{:});
end

function testWordsForAFullDiskAReadOnlyAndAHeldFile(tc)
% B7 (plan 24, decision 13): the real reason, in the words of every LBD (crosslang README)
p = fullfile(tc.TestData.dir, "ro.lbd");
d = makeSweep();
d.save(p);
before = fileBytes(p);
fileattrib(char(p), '-w');
cleanup = onCleanup(@() fileattrib(char(p), '+w'));
d.Title = "changed";
try
    d.save(p);
    tc.verifyFail('a read-only file must be refused');
catch err
    tc.verifyEqual(string(err.identifier), "lbd:readOnly");
    tc.verifyEqual(string(err.message), "couldn't write ro.lbd: it is read-only. Nothing was replaced.");
end
tc.verifyEqual(fileBytes(p), before);
tc.verifyEmpty(dir(fullfile(tc.TestData.dir, "~ro.lbd*")));
clear cleanup
full = callPrivate('lbd_cant_write', fullfile(tc.TestData.dir, "full.lbd"), 1e18, MException('x:y', 'HDF5 said no'));
tc.verifyEqual(string(full.identifier), "lbd:diskFull");
tc.verifyTrue(startsWith(full.message, "couldn't write full.lbd: the disk is full (") && ...
    endsWith(full.message, " free; 1000000 TB needed). Nothing was replaced."), full.message);
tc.verifyEmpty(callPrivate('lbd_cant_write', fullfile(tc.TestData.dir, "fine.lbd"), 10, MException('x:y', 'other')));
tc.verifyEqual(string(callPrivate('lbd_cant_write', "bytes", 1.234e9)), "1.2 GB");
tc.verifyEqual(string(callPrivate('lbd_cant_write', "bytes", 512)), "512 bytes");
missingFolder = string(fullfile(tc.TestData.dir, "cooldown7", "2026-10-10"));   % F-1006: the folder, not a temporary file
try
    d.save(fullfile(missingFolder, "power sweep 000.lbd"));
    tc.verifyFail('a missing folder must be said');
catch err
    tc.verifyEqual(string(err.identifier), "lbd:noFolder");
    tc.verifyEqual(string(err.message), "couldn't write power sweep 000.lbd: the folder " + missingFolder + ...
        " doesn't exist; make it first, or save elsewhere.");
end
tc.verifyFalse(isfolder(fullfile(tc.TestData.dir, "cooldown7")));
if ~ispc                                             % a read-only folder (Windows doesn't keep folders read-only)
    ro = fullfile(tc.TestData.dir, "rofolder");
    mkdir(ro);
    fileattrib(char(ro), '-w');
    back = onCleanup(@() fileattrib(char(ro), '+w'));
    try
        d.save(fullfile(ro, "a.lbd"));
        tc.verifyFail('a read-only folder must be refused');
    catch err
        tc.verifyEqual(string(err.identifier), "lbd:readOnly");
        tc.verifyEqual(string(err.message), "couldn't write a.lbd: the folder " + ro + " is read-only. Nothing was replaced.");
    end
end
if ispc                                              % held: Windows refuses to replace a file another program has open
    h = fullfile(tc.TestData.dir, "held.lbd");
    d.save(h);
    holder = java.lang.ProcessBuilder({'powershell', '-NoProfile', '-Command', ...
        sprintf('$f = [IO.File]::Open(''%s'', ''Open'', ''Read'', ''None''); [Console]::Out.WriteLine(''held''); Start-Sleep 60', h)});
    proc = holder.start();
    stop = onCleanup(@() proc.destroy());
    reader = java.io.BufferedReader(java.io.InputStreamReader(proc.getInputStream()));
    tc.assertEqual(string(reader.readLine()), "held");
    % reading a held file: the version a load takes never makes it fail (it reads, or HDF5
    % refuses it with the same words as a load without the version)
    tc.verifyEqual(said(@() lbd.load(h)), said(@() lbd.load(h, Values=string.empty)));
    try
        d.save(h);
        tc.verifyFail('a file held open must be refused');
    catch err
        tc.verifyEqual(string(err.identifier), "lbd:held");
        tc.verifyTrue(startsWith(err.message, "couldn't write held.lbd: it is open in ") && ...
            endsWith(err.message, "; close it there and save again."), err.message);
    end
    tc.verifyEmpty(dir(fullfile(tc.TestData.dir, "~held.lbd*")));
end
end

function testNetworkShareOnEverySystem(tc)
% B7 (plan 24, decision 12): a mount of a network file system is a network share on Linux and
% macOS too (the mount table given here; the file systems LBD Viewer knows)
mounts = ["/" "ext4"; "/mnt/nas" "nfs4"; "/Volumes/share" "smbfs"; "/home" "ext4"];
tc.verifyTrue(callPrivate('lbd_on_network_share', "/mnt/nas/data/x.lbd", mounts));
tc.verifyTrue(callPrivate('lbd_on_network_share', "/Volumes/share/x.lbd", mounts));
tc.verifyFalse(callPrivate('lbd_on_network_share', "/home/me/x.lbd", mounts));
tc.verifyFalse(callPrivate('lbd_on_network_share', "/mnt/nasty/x.lbd", mounts));
tc.verifyFalse(callPrivate('lbd_on_network_share', tc.TestData.dir));
end

function testSaveOverAFileChangedSinceItWasLoaded(tc)
% B6 (plan 24, decision 8): a save back to the file a dataset was loaded from, when another
% program (or LBD Viewer) changed it since, keeps both: "name (2).lbd", with a warning, and the
% returned path says so. Its own repeated saves, and a file whose time alone was touched, are no
% change; saving over an unrelated file replaces it, as before.
p = fullfile(tc.TestData.dir, "changed.lbd");
makeSweep().save(p);
d = lbd.load(p);
d.Title = "mine";
tc.verifyEqual(tc.verifyWarningFree(@() d.save(p)), p);
tc.verifyEqual(tc.verifyWarningFree(@() d.save(p)), p);       % its own saves: no change
other = lbd.load(p);
other.Title = "theirs, a longer title";
other.save(p);                                                  % another program's change
lastwarn('');
out = tc.verifyWarning(@() d.save(p), 'lbd:changed');
tc.verifyEqual(out, fullfile(tc.TestData.dir, "changed (2).lbd"));
tc.verifyEqual(string(lastwarn()), "changed.lbd changed since it was loaded (by another program, or LBD Viewer), " + ...
    "so this was saved as changed (2).lbd. Both are kept; compare them, then delete the one you don't need.");
tc.verifyEqual(lbd.load(p).Title, "theirs, a longer title");
tc.verifyEqual(lbd.load(out).Title, "mine");
tc.verifyEqual(lbd.load(out).Id, lbd.load(p).Id);              % the same measurement, both kept
d.Title = "mine again";
tc.verifyEqual(tc.verifyWarningFree(@() d.save(p)), out);      % later saves go to its own file
tc.verifyEqual(lbd.load(p).Title, "theirs, a longer title");
q = fullfile(tc.TestData.dir, "touched.lbd");
makeSweep().save(q);
e = lbd.load(q);
java.io.File(char(q)).setLastModified(java.lang.System.currentTimeMillis() + 5000);   % only its time
tc.verifyEqual(tc.verifyWarningFree(@() e.save(q)), q);
tc.verifyEqual(tc.verifyWarningFree(@() makeSweep().save(q)), q);   % an unrelated dataset replaces it
end

function p = writerFile(path)
% A finished file as the Writer makes it (HDF5 1.10's format: its superblock holds HDF5's mark)
% with y = [1.5 2.5 3.5].
w = lbd.Writer(path, FlushEvery=60);
w.addAxis("x", 1:3);
w.addValue("y", [], "x");
for i = 1:3
    w.write(x=i, y=i + 0.5);
end
p = w.close();
end

function markedCopy(src, dst)
% DST: SRC as a kill leaves it while a program has it open to write (HDF5's mark set).
fid = H5F.open(src, 'H5F_ACC_RDWR', 'H5P_DEFAULT');
copyfile(src, dst, 'f');
H5F.close(fid);
end

function testRepairAFinishedFileWithTheMark(tc)
% B2 (plan 24, decision 5): readers name the repair; recover repairs a copy and puts it in
% place; refused while held, and when there is no mark; Keep=true makes "(repaired)"
src = writerFile(fullfile(tc.TestData.dir, "repair-src.lbd"));
p = fullfile(tc.TestData.dir, "marked.lbd");
markedCopy(src, p);
id = lbd.info(src).Id;
words = "marked.lbd was being changed when its program stopped, so HDF5 still marks it as open for writing. " + ...
    "Its data is most likely intact: lbd.recover(""" + p + """) (or Repair in LBD Viewer) repairs it.";
for f = {@() lbd.load(p), @() lbd.info(p), @() lbd.labels(p), @() lbd.setLabels(p, Star=true), @() lbd.open(p)}
    try
        f{1}();
        tc.verifyFail('a marked file must be refused, naming the repair');
    catch err
        tc.verifyEqual(string(err.identifier), "lbd:marked");
        tc.verifyEqual(string(err.message), words);
    end
end
kept = lbd.recover(p, Keep=true);
tc.verifyEqual(kept, fullfile(tc.TestData.dir, "marked (repaired).lbd"));
tc.verifyTrue(callPrivate('lbd_superblock', "marked", p));       % kept as it was
tc.verifyEqual(lbd.load(kept).Values.y.Data, [1.5; 2.5; 3.5]);
tc.verifyEqual(lbd.recover(p), p);
tc.verifyFalse(callPrivate('lbd_superblock', "marked", p));
r = lbd.load(p);
tc.verifyEqual(r.Values.y.Data, [1.5; 2.5; 3.5]);
tc.verifyEqual(r.Id, id);
tc.verifyEmpty(dir(fullfile(tc.TestData.dir, "~marked.lbd*")));
try
    lbd.recover(p);
    tc.verifyFail('a file without the mark has nothing to repair');
catch err
    tc.verifyEqual(string(err.identifier), "lbd:invalid");
    tc.verifyTrue(contains(err.message, "nothing to repair"), err.message);
end
h = fullfile(tc.TestData.dir, "held-marked.lbd");
copyfile(src, h);
fid = H5F.open(h, 'H5F_ACC_RDWR', 'H5P_DEFAULT');            % this MATLAB has it open to write
closer = onCleanup(@() H5F.close(fid));
try
    lbd.recover(h);
    tc.verifyFail('a file held open must not be repaired');
catch err
    tc.verifyEqual(string(err.identifier), "lbd:held");
    tc.verifyTrue(startsWith(err.message, "held-marked.lbd is open in ") && ...
        endsWith(err.message, "; close it there, then repair it."), err.message);
end
end

function testRecoverPutsTheMarkBackWhenReadingFails(tc)
% B2, G20: a .writing file stopped while finished whose data can't be read after all: the mark
% goes back (readers refuse it at once, saying why) and recover says what happened
p = fullfile(tc.TestData.dir, "cut.lbd");
stoppedWhileFinishing(tc, p);
fakeHeartbeat(p, string(java.net.InetAddress.getLocalHost().getHostName()));   % it measured something
b = fileBytes(p + ".writing");
fid = fopen(p + ".writing", 'w');
fwrite(fid, b(1:floor(numel(b) / 2)), 'uint8');                 % cut short as well
fclose(fid);
tc.verifyTrue(callPrivate('lbd_superblock', "finishing", p + ".writing"));
tc.verifyError(@() lbd.recover(p + ".writing"), 'lbd:damaged');
tc.verifyTrue(callPrivate('lbd_superblock', "finishing", p + ".writing"));   % the mark is back
tc.verifyTrue(isfile(p + ".writing"));
end

function testFinishWithNothingChangedAndOnACopy(tc)
% B3 (plan 24, decision 4): everything given at the start is in the file from the start; the
% finish then only renames it (complete masks stay, read as no mask). FinishOnCopy finishes a
% copy and leaves nothing behind.
p = fullfile(tc.TestData.dir, "atstart.lbd");
w = lbd.Writer(p, Title="all at the start", FlushEvery=60);
w.Meta.sample = "R7";
w.Plot = struct('kind', 'curve');
w.Labels.Star = true;
w.addAxis("x", 1:3);
w.addValue("n", [], "x", Dtype="int64");
for i = 1:3
    w.write(x=i, n=i);
end
tc.verifyEqual(tc.verifyWarningFree(@() w.close()), p);
info = h5info(p, '/measured');
tc.verifyEqual(string({info.Datasets.Name}), "n");              % the complete mask stayed
r = lbd.load(p);
tc.verifyEmpty(r.Values.n.Measured);                            % ... and reads as no mask
tc.verifyEqual(r.Values.n.Data, int64([1; 2; 3]));
tc.verifyEqual(string(r.Plot.kind), "curve");
tc.verifyEqual(r.Meta.sample, "R7");
tc.verifyTrue(r.Labels.Star);
q = fullfile(tc.TestData.dir, "oncopy.lbd");
w = lbd.Writer(q, FlushEvery=60, FinishOnCopy=true);
w.addAxis("x", 1:2);
w.addValue("y", [], "x");
w.write(x=1, y=1);
w.Description = "set after the start";
tc.verifyEqual(w.close(), q);
tc.verifyFalse(isfile(q + ".writing") || isfile(q + ".finishing") || isfile(q + ".live"));
tc.verifyEqual(lbd.load(q).Description, "set after the start");
end

function testKilledAtEveryCrashPoint(tc)
% B3 (plan 24, E3 for MATLAB): a child MATLAB killed at each named step (LBD_CRASH_AT) leaves
% every file readable, or repairable by lbd.recover, with its data; nothing changed since the
% start means the finish never opens the file outside SWMR (not killed at the reopen).
cases = {
    % kind       point                       copy change  killed
    "writer",    "writer.started",           "0", "1",    true
    "writer",    "writer.finish.reopened",   "0", "1",    true
    "writer",    "writer.finish.rewritten",  "0", "1",    true
    "writer",    "writer.finish.renamed",    "0", "1",    true
    "writer",    "writer.finish.copied",     "1", "1",    true
    "writer",    "writer.finish.rewritten",  "1", "1",    true
    "writer",    "writer.finish.renamed",    "1", "1",    true
    "writer",    "writer.finish.reopened",   "0", "0",    false
    "save",      "save.tmp_written",         "0", "0",    true
    "save",      "save.renamed",             "0", "0",    true
    "edit",      "edit.opened",              "0", "0",    true
    "edit",      "edit.changed",             "0", "0",    true
    "edit_open", "edit.changed",             "0", "0",    true
    "edit_data", "edit.opened",              "0", "0",    true
    "edit_data", "edit.noted",               "0", "0",    true
    "edit_data", "edit.changed",             "0", "0",    true
    "recover",   "recover.copied",           "0", "0",    true
    "recover",   "recover.saved",            "0", "0",    true
    "repair",    "repair.copied",            "0", "0",    true
    "repair",    "repair.cleared",           "0", "0",    true};
here = fileparts(mfilename('fullpath'));
for k = 1:size(cases, 1)
    [kind, point, copy, change, killed] = cases{k, :};
    folder = fullfile(tc.TestData.dir, "crash" + k);
    mkdir(folder);
    p = fullfile(folder, "f.lbd");
    switch kind
        case "save"
            d = lbd.Dataset();
            d.addAxis("x", 1:3);
            d.addValue("y", [1.5; 2.5; 3.5], "x");
            d.save(p);
        case "edit_data"                         % measured n changed in place (plan 31)
            d = lbd.Dataset();
            d.addAxis("x", 1:3);
            d.addValue("y", [1.5; 2.5; 3.5], "x");
            d.addValue("n", int64([1; 2; 3]), "x");
            d.save(p);
        case {"edit", "edit_open"}
            writerFile(p);
        case "recover"
            w = lbd.Writer(p, FlushEvery=60);
            w.addAxis("x", 1:3);
            w.addValue("y", [], "x");
            for i = 1:3, w.write(x=i, y=i + 0.5); end
            w.abort();
        case "repair"
            markedCopy(writerFile(fullfile(folder, "src.lbd")), p);
            delete(fullfile(folder, "src.lbd"));
    end
    code = ['addpath(getenv(''LBD_TEST_LANG'')); addpath(getenv(''LBD_TEST_HERE'')); ' ...
        'lbd_crash_scenario(getenv(''LBD_TEST_KIND''), getenv(''LBD_TEST_DIR''));'];
    exitCode = runMatlab(tc, code, struct('LBD_TEST_LANG', fullfile(here, '..'), 'LBD_TEST_HERE', here, ...
        'LBD_TEST_KIND', kind, 'LBD_TEST_DIR', folder, 'LBD_CRASH_AT', point, 'LBD_TEST_COPY', copy, ...
        'LBD_TEST_CHANGE', change));
    what = kind + " at " + point + " (FinishOnCopy " + copy + ")";
    tc.verifyEqual(exitCode ~= 0, killed, what + ": exit code " + exitCode);
    checkAfterCrash(tc, folder, what, point == "writer.started");
    if kind == "edit_data" && point ~= "edit.opened"     % the note is written before the data
        state = warning('off', 'all');
        r = lbd.load(p);
        warning(state);
        tc.verifyNumElements(r.Edited, 1, what);
        tc.verifyEqual(r.Values.n.Data(2), int64(20 * (point == "edit.changed") + 2 * (point ~= "edit.changed")), what);
    end
end
end

function checkAfterCrash(tc, folder, what, maybeEmpty)
% Every file is readable, or repairable by lbd.recover, and holds y = [1.5 2.5 3.5] (a Writer
% killed as it started may hold nothing yet: recover then says so).
state = warning('off', 'all');
restore = onCleanup(@() warning(state));
found = 0;
for f = dir(fullfile(folder, "*.lbd*"))'
    path = string(fullfile(f.folder, f.name));
    if ~(endsWith(path, ".lbd") || endsWith(path, ".lbd.writing")) || contains(f.name, "(repaired)") ...
            || contains(f.name, "(recovered)")
        continue                                     % a heartbeat, a temporary file: shown, not data
    end
    try
        if endsWith(path, ".writing")
            path = lbd.recover(path);
        else
            try
                lbd.info(path);
            catch err
                tc.verifyEqual(string(err.identifier), "lbd:marked", what + ": " + f.name + ": " + err.message);
                lbd.recover(path);
            end
        end
        d = lbd.load(path);
    catch err
        if maybeEmpty && contains(err.message, "nothing to recover"), continue; end
        tc.verifyFail(what + ": " + f.name + " is neither readable nor repairable: " + err.message);
        continue
    end
    y = d.Values.y.Data;
    if maybeEmpty && all(isnan(y)), continue; end
    tc.verifyEqual(y(:), [1.5; 2.5; 3.5], what + ": " + f.name);
    found = found + 1;
end
if ~maybeEmpty
    tc.verifyGreaterThan(found, 0, what + ": no file holds the data");
end
end

function t = said(f)
% "read", or the error F met (identifier: message).
try
    f();
    t = "read";
catch err
    t = string(err.identifier) + ": " + err.message;
end
end

% ---- a plugin's results (plan 30, spec section 1.10) -----------------------------------------------

function testPluginData(tc)
% read whole in the cross-language tests; here: none, a wrong id, a group that isn't one, a bad from
p = makeSweep().save(fullfile(tc.TestData.dir, "plugins.lbd"));
tc.verifyEmpty(lbd.pluginData(p, "lbd-demo"));                  % no /plugins at all
tc.verifyError(@() lbd.pluginData(p, "a/b"), 'lbd:invalid');
tc.verifyError(@() lbd.pluginData(p, ""), 'lbd:invalid');
h5create(p, '/plugins/lbd-flat', 2);                             % a dataset, not a group
h5create(p, '/plugins/lbd-demo/x', 2);
h5writeatt(p, '/plugins/lbd-demo', 'from', '{not json');
tc.verifyEmpty(lbd.pluginData(p, "lbd-other"));                 % another plugin's only
tc.verifyError(@() lbd.pluginData(p, "lbd-flat"), 'lbd:invalid');
r = tc.verifyWarning(@() lbd.pluginData(p, "lbd-demo"), 'lbd:pluginFrom');
tc.verifyEqual(r.from, "{not json");
tc.verifyEqual(r.x, [0; 0]);
end
