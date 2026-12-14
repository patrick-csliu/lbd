function tests = test_write_once
% Measured data is write-once (plan 31): a save over an existing file, or a write into a file
% opened with Mode="r+", that would change measured data is refused unless Overwrite=true, which
% notes the edit in the file ("edited", d.Edited). Filling points never measured, adding values
% and points, and every description stay free.
% Run with:  results = runtests("matlab/tests/test_write_once.m")
tests = functiontests(localfunctions);
end

function setupOnce(tc)
here = fileparts(mfilename('fullpath'));
addpath(fullfile(here, '..'));
tc.TestData.dir = tempname;
mkdir(tc.TestData.dir);
end

function teardownOnce(tc)
rmdir(tc.TestData.dir, 's');
end

% ---- helpers ------------------------------------------------------------------------------------

function p = newPath(tc, name)
p = string(fullfile(tc.TestData.dir, name + "_" + string(randi(1e9)) + ".lbd"));
end

function d = sweep()
% power x freq: S21 complex, mag float, n int16 (no mask: all measured), ok logical
d = lbd.Dataset("sweep", "test");
d.addAxis("power", -40:10:0, Unit="dBm", Label="Power");
d.addAxis("freq", [4 5 6] * 1e9, Unit="Hz", Label="Frequency");
d.addValue("S21", reshape(1:15, 5, 3) + 1i, ["power" "freq"]);
d.addValue("mag", reshape(1:15, 5, 3) / 2, ["power" "freq"], Unit="V");
d.addValue("n", int16(1:5), "power");
d.addValue("ok", [true false true true false], "power");
end

function b = fileBytes(p)
f = fopen(p, 'r');
b = fread(f, Inf, '*uint8');
fclose(f);
end

function [id, msg] = refused(fn)
% The error a refused call gives ("" if none).
id = "";
msg = "";
try
    fn();
catch err
    id = string(err.identifier);
    msg = string(err.message);
end
end

function verifyRefused(tc, p, fn, changed)
% FN (a save over P) is refused with lbd:dataProtected naming CHANGED; P stays byte for byte as
% it was; no temporary file is left.
before = fileBytes(p);
[id, msg] = refused(fn);
tc.verifyEqual(id, "lbd:dataProtected", msg);
[folder, n, e] = fileparts(p);
words = n + e + " already holds measured data, and this save would change it (" + strjoin(changed, "; ") + ...
    "). Save to a new name, e.g. d.save(""" + string(fullfile(folder, n + " fixed" + e)) + """), or if you mean " + ...
    "to replace the measured data: d.save(""" + p + """, Overwrite=true)";
tc.verifyEqual(msg, words);
tc.verifyEqual(fileBytes(p), before, "a refused save leaves the file as it was");
tc.verifyEmpty(dir(fullfile(folder, "~" + n + e + "*")));
end

function out = callPrivate(fn, varargin)
back = cd(fullfile(fileparts(which('lbd.load')), 'private'));
restore = onCleanup(@() cd(back));
out = feval(fn, varargin{:});
end

% ---- saving over a file -----------------------------------------------------------------------

function testDescriptionsAreFree(tc)
p = newPath(tc, "free");
sweep().save(p);
d = lbd.load(p);
d.Title = "new title";
d.Description = "new description";
d.Meta.T_mK = 12;
d.Labels.Star = true;
d.Plot = struct('kind', "curve");
d.save(p);                                         % title, description, metadata, labels, view
r = lbd.load(p);
tc.verifyEqual(r.Title, "new title");
tc.verifyEmpty(r.Edited);
tc.verifyFalse(any(string({h5info(p).Attributes.Name}) == "edited"), "no note without an edit");
pv = newPath(tc, "label");                         % display names (labels) are free too
sweep().save(pv);
d = lbd.load(pv);
x = lbd.Dataset("relabelled");
x.addAxis("power", -40:10:0, Unit="dBm", Label="P");
x.addAxis("freq", [4 5 6] * 1e9, Unit="Hz", Label="f");
x.addValue("S21", d.Values.S21.Data, ["power" "freq"], Label="transmission");
x.addValue("mag", d.Values.mag.Data, ["power" "freq"], Unit="V", Label="|S21|");
x.addValue("n", d.Values.n.Data, "power");
x.addValue("ok", d.Values.ok.Data, "power");
x.save(pv);
tc.verifyEqual(lbd.load(pv).Values.S21.Label, "transmission");
end

function testAChangedPointIsRefused(tc)
p = newPath(tc, "changed");
sweep().save(p);
d = lbd.load(p);
d.write(power=2, freq=3, mag=99);
verifyRefused(tc, p, @() d.save(p), "values/mag");
d.save(p, Overwrite=true);                          % on purpose
r = lbd.load(p);
tc.verifyEqual(r.Values.mag.Data(2, 3), 99);
tc.verifyNumElements(r.Edited, 1);
tc.verifyEqual(r.Edited{1}.Changed, "values/mag");
tc.verifyEqual(r.Edited{1}.By, "matlab lbd " + lbd.version().package);
tc.verifyTrue(~isempty(regexp(r.Edited{1}.When, '^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d$', 'once')), r.Edited{1}.When);
tc.verifyEqual(d.Edited, r.Edited, "the dataset holds the file's note");
end

function testEveryKindOfChangeIsNamed(tc)
p = newPath(tc, "kinds");
sweep().save(p);
d = lbd.load(p);
d.write(power=1, freq=1, S21=0);
d.write(power=1, n=7);
d.write(power=1, ok=false);
d.write(power=2, freq=1, mag=0);
verifyRefused(tc, p, @() d.save(p), ["values/S21" "values/mag" "values/n" "values/ok"]);
x = lbd.Dataset("six");                            % more than 5: the rest is "…"
x.addAxis("power", 1:5);
for k = 1:6, x.addValue("v" + k, rand(1, 5), "power"); end
q = newPath(tc, "six");
x.save(q);
for k = 1:6, x.write("power", 1, "v" + k, -1); end
[id, msg] = refused(@() x.save(q));
tc.verifyEqual(id, "lbd:dataProtected");
tc.verifyTrue(contains(msg, "(values/v1; values/v2; values/v3; values/v4; values/v5; …)"), msg);
end

function testNaNEqualsNaNAndFillingIsFree(tc)
p = newPath(tc, "nan");
d = lbd.Dataset("nan");
d.addAxis("x", 1:4);
d.addValue("y", [1 NaN 3 NaN], "x");
d.addValue("z", [1 + 1i, complex(NaN, NaN), complex(NaN, 2), 4i], "x");
d.save(p);
r = lbd.load(p);
r.save(p);                                         % NaN equals NaN, complex part by part
tc.verifyEmpty(lbd.load(p).Edited);
r.write(x=2, y=5);                                 % a point never measured
r.write(x=2, z=7 + 1i);
r.save(p);
tc.verifyEqual(lbd.load(p).Values.y.Data(:)', [1 5 3 NaN]);
tc.verifyEmpty(lbd.load(p).Edited);
r.write(x=1, y=NaN);                               % measured -> not measured
verifyRefused(tc, p, @() r.save(p), "values/y");
r.write(x=1, y=1);
r.write(x=1, z=complex(1, NaN));                   % one part made NaN
verifyRefused(tc, p, @() r.save(p), "values/z");
end

function testMasks(tc)
% An integer value with a measured mask: points it marks unmeasured are free; a measured point
% made unmeasured (mask 1 -> 0) is refused. A complete mask means the same as none.
p = newPath(tc, "mask");
d = lbd.Dataset("mask");
d.addAxis("x", 1:4);
d.addValue("n", [], "x", Dtype="int32");
d.write(x=1, n=10);
d.write(x=2, n=20);
d.save(p);
r = lbd.load(p);
r.write(x=3, n=30);                                % never measured
r.save(p);
tc.verifyEqual(lbd.load(p).Values.n.Measured(:)', [true true true false]);
less = lbd.Dataset("mask");                        % the same numbers, x=2 not measured
less.addAxis("x", 1:4);
less.addValue("n", [], "x", Dtype="int32");
less.write(x=1, n=10);
less.write(x=3, n=30);
verifyRefused(tc, p, @() less.save(p), "values/n");
q = newPath(tc, "complete");                       % a complete mask (the Writer keeps it) ...
w = lbd.Writer(q, FlushEvery=60);
w.addAxis("x", 1:3);
w.addValue("n", [], "x", Dtype="int64");
for i = 1:3, w.write(x=i, n=i); end
w.close();
tc.verifyTrue(any(string({h5info(q, '/measured').Datasets.Name}) == "n"));
c = lbd.load(q);
c.Title = "again";
c.save(q);                                         % ... and none: the same
tc.verifyEmpty(lbd.load(q).Edited);
end

function testRemovedAndReshaped(tc)
p = newPath(tc, "removed");
sweep().save(p);
x = lbd.Dataset("sweep");                          % without mag
x.addAxis("power", -40:10:0, Unit="dBm");
x.addAxis("freq", [4 5 6] * 1e9, Unit="Hz");
x.addValue("S21", reshape(1:15, 5, 3) + 1i, ["power" "freq"]);
x.addValue("n", int16(1:5), "power");
x.addValue("ok", [true false true true false], "power");
verifyRefused(tc, p, @() x.save(p), "values/mag");
y = lbd.Dataset("sweep");                          % fewer points
y.addAxis("power", -40:10:-10, Unit="dBm");
y.addAxis("freq", [4 5 6] * 1e9, Unit="Hz");
y.addValue("S21", reshape(1:12, 4, 3) + 1i, ["power" "freq"]);
y.addValue("mag", reshape(1:12, 4, 3) / 2, ["power" "freq"], Unit="V");
y.addValue("n", int16(1:4), "power");
y.addValue("ok", [true false true true], "power");
verifyRefused(tc, p, @() y.save(p), ["values/S21" "values/mag" "values/n" "values/ok" "axes/power"]);
z = sweep();                                       % other coordinates
z.Title = "z";
zz = lbd.Dataset("sweep");
zz.addAxis("power", -40:10:0, Unit="dBm");
zz.addAxis("freq", [4 5 7] * 1e9, Unit="Hz");
zz.addValue("S21", z.Values.S21.Data, ["power" "freq"]);
zz.addValue("mag", z.Values.mag.Data, ["power" "freq"], Unit="V");
zz.addValue("n", z.Values.n.Data, "power");
zz.addValue("ok", z.Values.ok.Data, "power");
verifyRefused(tc, p, @() zz.save(p), "axes/freq");
end

function testATransposedSquareValueDiffers(tc)
p = newPath(tc, "square");
d = lbd.Dataset("square");
d.addAxis("a", 1:3);
d.addAxis("b", 1:3);
m = magic(3);
d.addValue("v", m, ["a" "b"]);
d.save(p);
t = lbd.Dataset("square");
t.addAxis("a", 1:3);
t.addAxis("b", 1:3);
t.addValue("v", m', ["b" "a"]);                    % the same numbers, as a reader sees them, transposed
verifyRefused(tc, p, @() t.save(p), "values/v");
end

function testUnitsElementsAndCategoriesAreProtected(tc)
p = newPath(tc, "meaning");
d = lbd.Dataset("meaning");
d.addAxis("state", [], Elements=["ground" "excited"]);
d.addAxis("shot", 1:3);
d.addValue("v", [1 2 3; 4 5 6], ["state" "shot"], Unit="V");
d.addValue("c", [0 1 0], "shot", Categories=["off" "on"]);
d.save(p);
u = lbd.load(p);
u2 = lbd.Dataset("meaning");
u2.addAxis("state", [], Elements=["ground" "excited"]);
u2.addAxis("shot", 1:3);
u2.addValue("v", u.Values.v.Data, ["state" "shot"], Unit="mV");
u2.addValue("c", u.Values.c.Data, "shot", Categories=["off" "on"]);
verifyRefused(tc, p, @() u2.save(p), "values/v");
e = lbd.Dataset("meaning");
e.addAxis("state", [], Elements=["g" "e"]);
e.addAxis("shot", 1:3);
e.addValue("v", u.Values.v.Data, ["state" "shot"], Unit="V");
e.addValue("c", u.Values.c.Data, "shot", Categories=["off" "on"]);
verifyRefused(tc, p, @() e.save(p), "axes/state");
c = lbd.Dataset("meaning");
c.addAxis("state", [], Elements=["ground" "excited"]);
c.addAxis("shot", 1:3);
c.addValue("v", u.Values.v.Data, ["state" "shot"], Unit="V");
c.addValue("c", u.Values.c.Data, "shot", Categories=["low" "high"]);
verifyRefused(tc, p, @() c.save(p), "values/c");
end

function testGroupsOrderAndParents(tc)
p = newPath(tc, "groups");
g = groupFile();
g.save(p);
other = lbd.Dataset("groups");                     % the same points, the other parent for one
other.addGroup("scan");
other.addAxis("A", [], Group="scan");
other.addAxis("B", [], Group="scan");
other.addValue("f", [], ["A" "B"]);
i = other.write(A=[1; 2]);
other.write(Parent=i(1), B=10, f=1);
other.write(Parent=i(2), B=[10 20], f=[2 3]);
verifyRefused(tc, p, @() other.save(p), "axes/B");   % f stored the same: its points moved
r = lbd.load(p);                                   % growth of a group's level is free
r.write(A=3, B=30, f=4);
r.save(p);
tc.verifyEmpty(lbd.load(p).Edited);
end

function g = groupFile()
g = lbd.Dataset("groups");
g.addGroup("scan");
g.addAxis("A", [], Group="scan");
g.addAxis("B", [], Group="scan");
g.addValue("f", [], ["A" "B"]);
i = g.write(A=[1; 2]);
g.write(Parent=i(1), B=[10 20], f=[1 2]);
g.write(Parent=i(2), B=10, f=3);
end

function testGrowthAndNewValuesAreFree(tc)
p = newPath(tc, "grow");
d = lbd.Dataset("grow");
d.addAxis("t", [], Grows=true);
d.addValue("y", [], "t");
d.write(t=1, y=1);
d.write(t=2, y=2);
d.save(p);
d.write(t=3, y=3);                                 % more points on a growing axis
d.addValue("z", [5 6 7], "t");                     % a new value
d.save(p);
r = lbd.load(p);
tc.verifyEqual(r.Values.y.Data(:)', [1 2 3]);
tc.verifyEmpty(r.Edited);
end

function testAnOldFormFileResavedWithItsTitle(tc)
% LBD 1.2 - 2.1 stored a data point's dimensions as axes (role "point"): read as the same data
% point, so a save with only the title changed is no change.
p = newPath(tc, "old_form");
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
h5writeatt(p, '/axes/bloch_dim1', 'elements', {'x', 'y', 'z'});
r = lbd.load(p);
r.Title = "new title";
r.save(p);
tc.verifyEqual(string(h5readatt(p, '/', 'lbd_version')), "3.0");
tc.verifyEqual(lbd.load(p).Title, "new title");
tc.verifyEmpty(lbd.load(p).Edited);
end

function testAnotherFileUnderTheName(tc)
p = newPath(tc, "other");
sweep().save(p);
x = lbd.Dataset("unrelated");
x.addAxis("t", 1:3);
x.addValue("v", [1 2 3], "t");
verifyRefused(tc, p, @() x.save(p), ["values/S21" "values/mag" "values/n" "values/ok" "axes/freq" "…"]);
x.save(p, Overwrite=true);                         % the note lists every change
r = lbd.load(p);
tc.verifyEqual(r.Title, "unrelated");
tc.verifyEqual(r.Edited{1}.Changed, ["values/S21" "values/mag" "values/n" "values/ok" "axes/freq" "axes/power"]);
end

function testATargetThatCantBeRead(tc)
x = lbd.Dataset("x");
x.addAxis("t", 1:3);
x.addValue("v", [1 2 3], "t");
p = newPath(tc, "text");                           % not an LBD file
f = fopen(p, 'w'); fwrite(f, 'just some text'); fclose(f);
before = fileBytes(p);
[id, msg] = refused(@() x.save(p));
[~, n, e] = fileparts(p);
tc.verifyEqual(id, "lbd:dataProtected");
tc.verifyEqual(msg, n + e + " exists and can't be read as an LBD file; Overwrite=true replaces it: d.save(""" + ...
    p + """, Overwrite=true)");
tc.verifyEqual(fileBytes(p), before);
x.save(p, Overwrite=true);
tc.verifyEqual(lbd.load(p).Title, "x");
tc.verifyEmpty(lbd.load(p).Edited, "nothing known was changed");
m = newPath(tc, "marked");                         % HDF5's "open for writing" mark (a Writer's file:
src = newPath(tc, "marked_src");                   % HDF5 1.10's format, whose superblock holds it)
w = lbd.Writer(src, FlushEvery=60);
w.addAxis("t", 1:3);
w.addValue("v", [], "t");
for i = 1:3, w.write(t=i, v=i); end
w.close();
fid = H5F.open(src, 'H5F_ACC_RDWR', 'H5P_DEFAULT');
copyfile(src, m, 'f');
H5F.close(fid);
[id, msg] = refused(@() x.save(m));
[~, n, e] = fileparts(m);
tc.verifyEqual(id, "lbd:marked");
tc.verifyEqual(msg, n + e + " was being changed when its program stopped, so HDF5 still marks it as open for " + ...
    "writing, and this save can't tell whether it would change its measured data. lbd.recover(""" + m + ...
    """) repairs it (then save again), or d.save(""" + m + """, Overwrite=true) replaces it");
x.save(m, Overwrite=true);
tc.verifyEqual(lbd.load(m).Title, "x");
if ispc                                            % held by another program (Windows)
    h = newPath(tc, "held");
    x.save(h);
    holder = java.lang.ProcessBuilder({'powershell', '-NoProfile', '-Command', ...
        sprintf('$f = [IO.File]::Open(''%s'', ''Open'', ''Read'', ''None''); [Console]::Out.WriteLine(''held''); Start-Sleep 60', h)});
    proc = holder.start();
    stop = onCleanup(@() proc.destroy());
    reader = java.io.BufferedReader(java.io.InputStreamReader(proc.getInputStream()));
    tc.assertEqual(string(reader.readLine()), "held");
    x.Title = "changed";
    [id, msg] = refused(@() x.save(h));
    [~, n, e] = fileparts(h);
    tc.verifyEqual(id, "lbd:held");
    tc.verifyTrue(startsWith(msg, "couldn't write " + n + e + ": it is open in ") && ...
        endsWith(msg, "; close it there and save again."), msg);
    clear stop
end
end

function testTheNoteIsKeptCopiedAndCapped(tc)
p = newPath(tc, "note");
sweep().save(p);
d = lbd.load(p);
d.write(power=1, freq=1, mag=-1);
d.save(p, Overwrite=true);
d.Title = "kept";
d.save(p);                                         % a save without an edit keeps the note
tc.verifyNumElements(lbd.load(p).Edited, 1);
q = newPath(tc, "copy");
d.save(q);                                         % a copy holds the note as it is now
tc.verifyEqual(lbd.load(q).Edited, lbd.load(p).Edited);
o = lbd.open(p, Mode="r+", Overwrite=true);        % an opened file's note, as this session left it ...
x = o.Values.n.Data;
x(2) = -5;
c = newPath(tc, "opencopy");
o.save(c);                                         % ... copied by a save to another file
o.close();
tc.verifyNumElements(lbd.load(c).Edited, 2);
tc.verifyEqual(lbd.load(c).Edited{2}.Changed, "values/n");
list = {};                                         % the cap: the first 10 and the last 40
for k = 1:60
    list = callPrivate('lbd_edited', "add", list, "values/v" + k);
end
tc.verifyNumElements(list, 51);
tc.verifyEqual(list{10}.Changed, "values/v10");
tc.verifyEqual(list{11}, struct('More', 10));
tc.verifyEqual(list{12}.Changed, "values/v21");
tc.verifyEqual(list{51}.Changed, "values/v60");
list = callPrivate('lbd_edited', "add", list, "values/w");
tc.verifyEqual(list{11}, struct('More', 11));
tc.verifyEqual(list{51}.Changed, "values/w");
json = callPrivate('lbd_edited', "json", list(1:2));
tc.verifyTrue(startsWith(json, "[{""when"":"), json);
tc.verifyTrue(contains(json, """changed"":[""values/v1""]"), json);
e = sweep();                                       % 51 edits by saves: capped in the file
pe = newPath(tc, "many");
e.save(pe);
for k = 1:51
    e.write(power=1, freq=1, mag=k);
    e.save(pe, Overwrite=true);
end
r = lbd.load(pe);
tc.verifyNumElements(r.Edited, 51);
tc.verifyEqual(r.Edited{11}, struct('More', 1));
end

function testDryRunSaysARefusal(tc)
p = newPath(tc, "dry");
sweep().save(p);
x = lbd.Dataset("unrelated");
x.addAxis("t", 1:3);
x.addValue("v", [1 2 3], "t");
[~, report] = x.save(p, DryRun=true);
tc.verifyNumElements(report.Problems, 1);
tc.verifyEqual(report.Problems(1).Where, "path");
tc.verifyTrue(contains(report.Problems(1).What, "already holds measured data"), report.Problems(1).What);
[~, report] = x.save(p, DryRun=true, Overwrite=true);
tc.verifyEmpty(report.Problems);
d = lbd.load(p);
d.Title = "t";
[~, report] = d.save(p, DryRun=true);
tc.verifyEmpty(report.Problems);
end

% ---- writing into an opened file (Mode="r+") ---------------------------------------------------

function testRplusFillsFreely(tc)
p = newPath(tc, "fill");
d = lbd.Dataset("fill");
d.addAxis("x", 1:4);
d.addValue("y", [1 NaN NaN 4], "x");
d.addValue("n", [], "x", Dtype="int16");
d.write(x=1, n=1);
d.save(p);
o = lbd.open(p, Mode="r+");
o.write(x=2, y=2);                                 % NaN: never measured
o.write(x=3, n=3);                                 % mask 0: never measured
y = o.Values.y.Data;
y(3) = 3;                                          % indexed assignment: the same rule
o.close();
r = lbd.load(p);
tc.verifyEqual(r.Values.y.Data(:)', [1 2 3 4]);
tc.verifyEqual(r.Values.n.Measured(:)', [true false true false]);
tc.verifyEqual(r.Values.n.Data(3), int16(3));
tc.verifyEmpty(r.Edited);
end

function testRplusOverwriteRefusedThenAllowed(tc)
p = newPath(tc, "rplus");
d = lbd.Dataset("rplus");
d.addAxis("x", 1:4);
d.addValue("y", [1 2 3 4], "x");
d.addValue("z", [1 2 3 4] * 1i, "x");
d.addValue("n", [], "x", Dtype="int16");
d.write(x=1, n=1);
d.write(x=2, n=2);
d.save(p);
before = lbd.load(p);
tc.verifyError(@() lbd.open(p, Overwrite=true), 'lbd:invalid');   % Mode="r" can't overwrite
o = lbd.open(p, Mode="r+");
[id, msg] = refused(@() o.write(x=2, y=20));
[~, n, e] = fileparts(p);
tc.verifyEqual(id, "lbd:dataProtected");
tc.verifyEqual(msg, n + e + ": this write would change measured points of values/y. Open it with lbd.open(""" + ...
    p + """, Mode=""r+"", Overwrite=true) to change measured data, or write only into points not measured yet");
y = o.Values.y.Data;
tc.verifyError(@() assignInto(y, 1, 9), 'lbd:dataProtected');
m = o.Values.n.Measured;                           % measured -> not measured
tc.verifyError(@() assignInto(m, 2, false), 'lbd:dataProtected');
o.write(x=3, y=3);                                 % the same number: no change
o.close();
after = lbd.load(p);
tc.verifyEqual(after.Values.y.Data, before.Values.y.Data);
tc.verifyEqual(after.Values.n.Measured, before.Values.n.Measured);
tc.verifyEmpty(after.Edited);
o = lbd.open(p, Mode="r+", Overwrite=true);
o.write(x=2, y=20);
tc.verifyNumElements(o.Edited, 1);
tc.verifyEqual(o.Edited{1}.Changed, "values/y");
z = o.Values.z.Data;
z(1) = 5;                                          % a later change: the same entry
o.write(x=1, y=1);                                 % no change: nothing added
tc.verifyNumElements(o.Edited, 1);
tc.verifyEqual(o.Edited{1}.Changed, ["values/y" "values/z"]);
clear o z y m                                      % not closed: the note was written with the change
r = lbd.load(p);
tc.verifyEqual(r.Values.y.Data(:)', [1 20 3 4]);
tc.verifyEqual(r.Values.z.Data(1:2), [5; 2i]);
tc.verifyNumElements(r.Edited, 1);
tc.verifyEqual(r.Edited{1}.Changed, ["values/y" "values/z"]);
o = lbd.open(p, Mode="r+", Overwrite=true);        % a new session: a new entry
o.write(x=4, y=40);
o.close();
r = lbd.load(p);
tc.verifyNumElements(r.Edited, 2);
tc.verifyEqual(r.Edited{2}.Changed, "values/y");
end

function x = assignInto(x, i, v)
x(i) = v;
end
