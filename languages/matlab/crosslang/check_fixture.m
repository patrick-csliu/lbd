function check_fixture(root)
% Called by tests/crosslang/run_all.py (see ../language.toml).
files = dir(fullfile(root, '*', 'fixture.lbd'));
failed = false;
for f = files'
    lang = string(regexp(f.folder, '[^\\/]+$', 'match', 'once'));
    try
        checkOne(fullfile(f.folder, f.name));
        fprintf('  matlab reads %-7s OK\n', lang);
    catch err
        failed = true;
        fprintf('  matlab reads %-7s FAILED: %s\n', lang, err.message);
    end
end
for f = dir(fullfile(root, '*', 'live.lbd'))'
    lang = string(regexp(f.folder, '[^\\/]+$', 'match', 'once'));
    try
        checkLive(fullfile(f.folder, f.name));
        fprintf('  matlab reads %-7s live.lbd OK\n', lang);
    catch err
        failed = true;
        fprintf('  matlab reads %-7s live.lbd FAILED: %s\n', lang, err.message);
    end
end
for f = dir(fullfile(root, '*', 'groups.lbd'))'
    lang = string(regexp(f.folder, '[^\\/]+$', 'match', 'once'));
    try
        checkGroups(fullfile(f.folder, f.name));
        fprintf('  matlab reads %-7s groups.lbd OK\n', lang);
    catch err
        failed = true;
        fprintf('  matlab reads %-7s groups.lbd FAILED: %s\n', lang, err.message);
    end
end
for f = dir(fullfile(root, '*', 'labels.lbd'))'
    lang = string(regexp(f.folder, '[^\\/]+$', 'match', 'once'));
    try
        checkLabels(fullfile(f.folder, f.name));
        fprintf('  matlab reads %-7s labels.lbd OK\n', lang);
    catch err
        failed = true;
        fprintf('  matlab reads %-7s labels.lbd FAILED: %s\n', lang, err.message);
    end
end
for f = dir(fullfile(root, '*', 'notsaved.lbd'))'
    lang = string(regexp(f.folder, '[^\\/]+$', 'match', 'once'));
    try
        d = lbd.load(fullfile(f.folder, f.name));
        expect(isequal(d.Values.y.Data(:)', [1 2]), "y");
        expect(isequal(fieldnames(d.Meta), {'ok'}) && d.Meta.ok == 1, "only the meta that could be stored");
        fprintf('  matlab reads %-7s notsaved.lbd OK\n', lang);
    catch err
        failed = true;
        fprintf('  matlab reads %-7s notsaved.lbd FAILED: %s\n', lang, err.message);
    end
end
for f = dir(fullfile(root, '*', 'derived.lbd'))'
    try
        checkDerived(fullfile(f.folder, f.name));
        fprintf('  matlab reads derived derived.lbd OK\n');
    catch err
        failed = true;
        fprintf('  matlab reads derived derived.lbd FAILED: %s\n', err.message);
    end
end
for f = dir(fullfile(root, '*', 'converted.lbd'))'
    lang = string(regexp(f.folder, '[^\\/]+$', 'match', 'once'));
    try
        checkConverted(fullfile(f.folder, f.name));
        fprintf('  matlab reads %-7s converted.lbd OK\n', lang);
    catch err
        failed = true;
        fprintf('  matlab reads %-7s converted.lbd FAILED: %s\n', lang, err.message);
    end
end
for name = ["fixture.lbd" "groups.lbd" "rplus.lbd" "rfill.lbd" "*.lbd"]
    for f = dir(fullfile(root, '*', name))'
        lang = string(regexp(f.folder, '[^\\/]+$', 'match', 'once'));
        if name == "*.lbd" && ~isfile(fullfile(f.folder, "fixture.lbd")), continue, end   % the fixtures' folders
        what = "(opened) ";
        try
            switch name
                case "rplus.lbd", what = ""; checkRplus(fullfile(f.folder, f.name));
                case "rfill.lbd", what = ""; checkRfill(fullfile(f.folder, f.name));
                case "*.lbd", what = "(resaved) "; checkResave(fullfile(f.folder, f.name));
                otherwise, checkOpen(fullfile(f.folder, f.name));
            end
            fprintf('  matlab reads %-7s %s %sOK\n', lang, f.name, what);
        catch err
            failed = true;
            fprintf('  matlab reads %-7s %s %sFAILED: %s\n', lang, f.name, what, err.message);
        end
    end
end
if failed
    error('crosslang:failed', 'MATLAB cross-language check failed');
end
end

function restore = quietIfOlder(p)
% plotolder/ holds an older LBD's view and styles, which every load says in words: said once
% here (checked), then quiet for the rest of this file's checks. So does plotkeep/: a view with
% names a view doesn't have, said in the same words as every module's.
restore = [];
[~, folder] = fileparts(fileparts(p));
if folder == "plotkeep"
    lastwarn('', '');
    lbd.load(p);
    [msg, id] = lastwarn;
    words = "fixture.lbd: the saved view has setting(s) this LBD doesn't know: 'annotations', 'title' " + ...
        "(did you mean 'axes.title'?), 'y_label' (did you mean 'axes.ylabel'?), 'zzz'. They are kept in the " + ...
        "file but not used. If a program wrote them, see Plot settings for the names LBD reads; if a newer " + ...
        "LBD wrote them, update LBD.";
    expect(string(id) == "lbd:unknownView" && string(msg) == words, "the reader's words: " + string(msg));
    state = warning('off', 'lbd:unknownView');
    restore = onCleanup(@() warning(state));
    return
end
if folder ~= "plotolder", return; end
lastwarn('', '');
lbd.load(p);
[~, id] = lastwarn;
expect(string(id) == "lbd:olderStyle", "an older style is said in words (" + string(id) + ")");
state = [warning('off', 'lbd:olderView') warning('off', 'lbd:olderStyle')];
restore = onCleanup(@() warning(state));
end

function checkOpen(p)
% lbd.open reads the same parts as lbd.load (plan 6d).
quiet = quietIfOlder(p); %#ok<NASGU>
whole = lbd.load(p);
d = lbd.open(p);
closer = onCleanup(@() d.close());
for name = string(fieldnames(whole.Values))'
    v = whole.Values.(name);
    o = d.Values.(name).Data;
    expect(isequal(size(o), size(v.Data)), name + " size");
    full = o.read();
    if startsWith(v.Dtype, "complex")
        expect(isequaln(real(full), real(v.Data)) && isequaln(imag(full), imag(v.Data)), name + " all");
    else
        expect(isequaln(full, v.Data), name + " all");
    end
    if numel(v.Shape) >= 2
        idx = repmat({':'}, 1, numel(v.Shape));
        idx{1} = v.Shape(1);
        part = o(idx{:});
        expect(isequaln(real(part), real(v.Data(idx{:}))), name + " last row");
    end
end
if ~isempty(fieldnames(d.Groups))
    expect(isequaln(d.toDense("f").Values.f.Data, whole.toDense("f").Values.f.Data), "toDense");
end
end

function checkRplus(p)
d = lbd.load(p);
expect(isequal(d.Values.y.Data(:)', [0 0 7 0 0]), "y written in place");
expect(d.Meta.edit_count == 1 && d.Title == "R plus", "meta saved in place");
expect(isequal(d.Labels.Tags, "kept"), "labels kept by the save in place");
expect(numel(d.Edited) == 1 && isequal(d.Edited{1}.Changed, "values/y") && ...
    strlength(d.Edited{1}.When) > 0 && strlength(d.Edited{1}.By) > 0, "the edit of measured y is noted (edited)");
end

function checkRfill(p)
d = lbd.load(p);
expect(isequal(d.Values.y.Data(:)', [1 2 3 4 5]), "the points never measured filled in r+");
expect(d.Title == "R fill", "title");
expect(isempty(d.Edited), "filling points never measured is not an edit (edited is empty)");
end

function checkResave(p)
% The file loaded and saved back over a copy of itself with only the title changed, without
% Overwrite: allowed, its data and Edited kept. Then a save over a fresh copy that changes one
% measured number, without Overwrite: refused (lbd:dataProtected), the copy byte-identical,
% nothing left beside it.
state = warning('off', 'all');                     % an older view, a setting not saved: said elsewhere
restore = onCleanup(@() warning(state));
original = lbd.load(p);
tmp = tempname;
mkdir(tmp);
removeTmp = onCleanup(@() rmdir(tmp, 's'));
[~, n, e] = fileparts(string(p));
copy = fullfile(tmp, n + e);
copyfile(p, copy);
d = lbd.load(copy);
d.Title = "resaved by matlab";
d.save(copy);
again = lbd.load(copy);
expect(again.Title == "resaved by matlab", "the title resaved");
for name = string(fieldnames(original.Values))'
    expect(isequaln(again.Values.(name).Data, original.Values.(name).Data), name + " kept by the resave");
end
expect(isequal(again.Edited, original.Edited), "edited kept by the resave");
copyfile(p, copy);
before = bytesOf(copy);
d = lbd.load(copy);
[name, args] = measuredChange(d);
d.write(args{:});
refused = false;
try
    d.save(copy);
catch err
    refused = true;
    expect(err.identifier == "lbd:dataProtected" && contains(err.message, "already holds measured data") ...
        && contains(err.message, "values/" + name), "refused with " + err.identifier + ": " + err.message);
end
expect(refused, "a save changing measured " + name + " without Overwrite was not refused");
expect(isequal(bytesOf(copy), before), "the refused save changed the file");
left = dir(tmp);
left = string({left(~[left.isdir]).name});
expect(isequal(left, n + e), "the refused save left " + strjoin(left, ", "));
end

function [name, args] = measuredChange(d)
% A write that changes D's first measured real floating-point point (by 1): the value's name and
% write's arguments. Only a value whose axes are fixed axes (given by index) or a group's first
% axis (by coordinate) is chosen.
for name = string(fieldnames(d.Values))'
    v = d.Values.(name);
    axes = string(v.Axes);
    if ~isfloat(v.Data) || ~isreal(v.Data) || isempty(v.Data) || isempty(axes) || ~isempty(v.PointShape)
        continue
    end
    m = ~isnan(v.Data);
    if ~isempty(v.Measured)
        if ~isequal(size(v.Measured), size(v.Data)), continue, end
        m = m & logical(v.Measured);
    end
    k = find(m, 1);
    if isempty(k), continue, end
    sub = cell(1, numel(axes));
    [sub{:}] = ind2sub(size(v.Data), k);
    args = {};
    for i = 1:numel(axes)
        a = d.Axes.(axes(i));
        if a.Group == ""
            args = [args {axes(i), sub{i}}];             % a fixed axis: the index
        elseif isempty(a.Parent)
            args = [args {axes(i), a.Data(sub{i})}];     % a group's first axis: the coordinate
        else
            args = {};
            break
        end
    end
    if isempty(args), continue, end
    args = [args {name, v.Data(k) + 1}];
    return
end
error('crosslang:mismatch', 'mismatch: no measured floating-point point to change');
end

function b = bytesOf(p)
fid = fopen(p, 'r');
b = fread(fid, Inf, '*uint8');
fclose(fid);
end

function checkConverted(p)
% A demo table converted by LBD's test plugin (README.md, "Converted file definition").
d = lbd.load(p);
expect(d.Title == "Demo table" && d.Created == "2026-01-02T03:04:05+00:00", "title, created");
expect(isequal(double(d.Axes.time.Data(:)'), [0 1 2]) && isequal(double(d.Values.signal.Data(:)'), [1.5 2.5 4]), "data");
expect(d.Axes.time.Unit == "s" && d.Axes.time.Label == "Time" && d.Values.signal.Unit == "V" && ...
    d.Values.signal.Label == "Signal", "units, labels");
expect(d.Meta.rows == 3 && ~isempty(d.Id) && isempty(d.ParentId), "rows, ids");
n = d.Meta.derived_from;
expect(isequal(sort(string(fieldnames(n)))', sort(["layout" "plugin" "plugin_version" "contribution" "parameters" ...
    "files" "ids" "sha256" "size" "modified" "made" "lbd"])), "the note's keys");
expect(n.layout == 1 && n.plugin == "lbd-demo" && n.plugin_version == "0.1.0" && ...
    n.contribution == "converters/demo_table" && n.parameters == "{}", "the note");
expect(numel(n.files) == 1 && n.files(1) == "converted.demo.txt" && n.ids(1) == "" && n.size(1) == 69, "the note's source");
expect(~isempty(regexp(n.sha256(1), '^[0-9a-f]{64}$', 'once')) && startsWith(n.lbd, "python lbd"), "sha256, lbd");
end

function checkLabels(p)
d = lbd.load(p);
L = d.Labels;
expect(d.LbdVersion == "1.3", "version 1.3: " + d.LbdVersion);
expect(L.Star && L.Project == "Chip – é/Run 1" && L.Comment == "ü – note", "star, project, comment");
expect(isequal(L.Users, ["Ana" "Bo"]) && isequal(L.Tags, "checked"), "users, tags");
expect(~isempty(regexp(L.Written, '^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$', 'once')), "written: " + L.Written);
copy = tempname + ".lbd";
cleanup = onCleanup(@() delete(copy));
d.save(copy);                                      % saved to another file: the same labels and time
expect(isequal(lbd.labels(copy), L), "labels of a copy");
end

function checkGroups(p)
d = lbd.load(p);
% a group, labels and a data point (cov): 3.0; as LBD 2.0 wrote it (oldform/): 2.1
[~, folder] = fileparts(fileparts(p));
want = "3.0";
if folder == "oldform", want = "2.1"; end
expect(d.LbdVersion == want, "version " + want + ": " + d.LbdVersion);
expect(isequal(d.Labels.Tags, "groups"), "labels");
expect(isequal(d.Groups.AB.Order, ["A" "B"]) && isequal(d.Groups.PQR.Order, ["P" "Q" "R"]), "group orders");
expect(isequal(double(d.Axes.A.Data(:)'), [1 2 3]), "A");
expect(isequal(double(d.Axes.B.Data(:)'), [10 10 20 15 25 35]), "B");
expect(isequal(d.Axes.B.Parent(:)', int64([1 2 2 3 3 3])), "B parents (from 1)");
expect(d.Axes.A.Unit == "V" && d.Axes.B.Group == "AB" && d.Axes.C.Group == "", "units and groups");
expect(isequal(d.Values.f.Dims, {["A" "B"]}) && isequal(d.Values.h.Dims, {["A" "B"], "C"}), "dims");
expect(isequal(d.Values.f.Data(:)', [110 210 220 315 325 335]), "f");
expect(isequal(d.Values.q.Data(:)', [1.5 3 4.5]), "q");
expect(isequal(size(d.Values.h.Data), [6 3]) && isequal(d.Values.h.Data(6, :), [3 35 38]), "h");
expect(isequal(d.Values.cov.PointShape, [2 2]) && isequal(squeeze(d.Values.cov.Data(5, :, :)), [3 25; 25 -3]), "cov");
expect(isa(d.Values.n.Data, 'int16') && isequal(d.Values.n.Data(:)', int16([1 0 0 0 2 0])), "n");
expect(isequal(d.Values.n.Measured(:)', [true false false false true false]), "n measured");
expect(isequal(double(d.Axes.Q.Data(:)'), [0 0 1 0 1 2]) && isequal(d.Axes.R.Parent(:)', int64([3 5 6 6])), "PQR");
expect(isequal(d.Values.u.Data(:)', [10 20 21 30 31 32]) && isequal(d.Values.w.Data(:)', [210 310 320 321]), "u, w");
m = d.toDense("f");
expect(isequal(m.Axes.B.Data(:)', [10 15 20 25 35]) && isnan(m.Values.f.Data(1, 2)) && m.Values.f.Data(3, 4) == 325, "toDense");
end

function checkLive(p)
expect(~isfile(p + ".writing"), "the .writing file is left");
d = lbd.load(p);
expect(d.Title == "Live – ü", "title: " + d.Title);
s = d.Values.S21.Data;
expect(~isreal(s) && isequal(size(s), [3 3]), "S21 size");
expect(isequal(s(1:2, :), complex([1; 2] * ones(1, 3), ones(2, 1) * (1:3))), "S21 rows 1-2");
expect(all(isnan(s(3, :))), "power 3 is not measured");
expect(isequal(d.Axes.time.Data, [0; 1; 2; 3]), "time");
expect(isequal(d.Values.T.Data, [0; 10; 20; 30]), "T");
expect(isempty(d.Values.T.Measured) && isempty(d.Values.S21.Measured), "no masks for T, S21");
expect(isa(d.Values.n.Data, 'int32') && isequal(d.Values.n.Data, int32([0 3 0; 7 0 0])), "n");
expect(isequal(d.Values.n.Measured, logical([0 1 0; 1 0 0])), "n measured");
expect(isequal(d.Axes.state.Elements, ["ground" "excited"]), "state elements");
expect(d.LbdVersion == "1.3" && isequal(d.Labels.Tags, "live") && d.Labels.Star, "labels");
end

function checkOne(p)
quiet = quietIfOlder(p); %#ok<NASGU>
d = lbd.load(p);
[I, J, K] = ndgrid(0:2, 0:3, 0:1);
expect(d.Title == "Fixture – ünïcode", "title: " + d.Title);
expect(d.Created == "2025-03-01T23:30:00+08:00", "created: " + string(d.Created));
again = fullfile(tempname, "again.lbd");                 % loaded and saved again: created kept
mkdir(fileparts(again));
lbd.load(p).save(again);
expect(lbd.load(again).Created == "2025-03-01T23:30:00+08:00", "created after saving again");
expect(isequal(plotAttrs(again), plotAttrs(p)), "/plot kept as written after saving again");
[~, folder] = fileparts(fileparts(p));
checkPluginData(p, folder == "plugins");
checkPluginData(again, folder == "plugins");             % kept by the save
% the identity: a UUID version 7; saved to another file: a new one, the fixture's as its parent
expect(~isempty(d.Id) && ~isempty(regexp(d.Id, '^[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$', 'once')), ...
    "id: " + strjoin(string(d.Id), ""));
other = lbd.load(again);
expect(other.Id ~= d.Id && other.ParentId == d.Id, "id after saving to another file");
% a copy of the file saved again to the same place: the same id
copy = fullfile(tempname, "copy.lbd");
mkdir(fileparts(copy));
copyfile(p, copy);
c = lbd.load(copy);
c.save(copy);
expect(lbd.load(copy).Id == d.Id, "id after saving a copy to the same place");
expect(isequal(d.Axes.x.Data, (0:9)'), "x");
expect(isequal([d.Axes.x.Unit d.Axes.a.Unit d.Axes.b.Unit d.Axes.c.Unit], ["s" "V" "A" "Hz"]), "units");
expect(isequal(d.Values.y.Data, ((0:9).^2)'), "y");
expect(d.Values.y.Unit == "s^2", "y unit");
expect(isa(d.Values.k.Data, 'int32') && isequal(d.Values.k.Data, int32((1:10) .* (-1).^(0:9))'), "k");
expect(islogical(d.Values.mask.Data) && isequal(d.Values.mask.Data, (mod(0:9, 2) == 0)'), "mask");
expect(isequal(d.Values.M.Axes, ["a" "b"]) && isequal(size(d.Values.M.Data), [3 4]), "M shape");
expect(isequal(d.Values.M.Data, 10*I(:,:,1) + J(:,:,1)), "M");
expect(~isreal(d.Values.Z.Data) && isequal(d.Values.Z.Data, complex(I(:,:,1) + 1, J(:,:,1) + 1)), "Z");
expect(isequal(d.Values.T.Data, 100*I + 10*J + K), "T");
expect(isempty(d.Values.q.Axes) && d.Values.q.Data == 42.5, "q");
expect(isequal(d.Axes.state.Elements, ["ground" "état 1" "量子"]), "state elements");
expect(isequal(double(d.Axes.state.Data'), [0 1 2]), "state data");
expect(isequal(d.Values.S.Data, [0.5 1.5 2.5]'), "S");
expect(isequal(d.Values.K.Categories, ["off" "on"]) && isequal(double(d.Values.K.Data(:))', [1 0 1]), "K categories");
[I2, R2, C2] = ndgrid(0:2, 0:1, 0:1);
expect(isequal(d.Values.C.Axes, "a") && isequal(d.Values.C.PointShape, [2 2]), "C axes");
expect(isequal(d.Values.C.Elements{1}, ["I" "Q"]) && isempty(d.Values.C.Elements{2}), "C elements");
expect(~isfield(d.Axes, "C_dim1") && isequal(d.Values.C.PointLabels, ["" ""]), "the data point isn't an axis");
expect(isequal(d.Values.C.Data, 100*I2 + 10*R2 + C2), "C");
m = d.Meta;
expect(m.sample == "chip – é", "meta sample");
expect(m.T_mK == 12, "meta T_mK");
expect(isequal(m.names, ["a" "b"]), "meta names");
expect(isequal(double(m.vec(:)'), [1 2 3]), "meta vec");
expect(isequal(double(m.mat), [0 1 2; 3 4 5]), "meta mat");
expect(m.vna.ifbw_Hz == 1000 && m.vna.averages == 4, "meta vna");
expect(d.StyleName == "thesis", "style_name");
expect(isscalar(d.Matplotlib) && strlength(d.Matplotlib) > 0, "matplotlib version");
if folder == "plotolder"                         % an older LBD's view and styles: not read (spec 1.5)
    expect(isempty(d.Plot) && isempty(d.Style) && isempty(d.StyleBase), "an older view and styles are not read");
    expect(d.PlotOlder && d.StyleOlder && d.StyleBaseOlder, "flagged as older");
    return
end
% the writer's view and style, with their versions (spec 1.5)
expect(d.Plot.lbd_view == 2 && string(d.Plot.kind) == "heatmap" && isequal(string(d.Plot.values), "M"), "plot");
expect(isequal(fieldnames(d.Plot.plugins), {'lbd_demo'}) && d.Plot.plugins.lbd_demo == "1.2.0", "plot plugins");
ops = d.Plot.steps;
if iscell(ops), ops = ops{1}; end
expect(isscalar(ops) && string(ops.op) == "subtract_mean" && string(ops.along) == "x", "plot steps");
expect(d.Style.lbd_style == 4 && d.Style.rcparams.font_size == 9, "style");
% the places added later (plan 30, 0f)
if folder == "plotkeep", return; end                 % (a view of its own: run_all.PLOT_KEEP)
drawings = d.Plot.drawings;
if iscell(drawings), drawings = drawings{1}; end
expect(numel(drawings) == 1 && string(drawings(1).type) == "crosslang_mark" && drawings(1).options.x == 1, ...
    "plot drawings");
expect(string(d.Plot.lbd.heatmap.axis_formats.x) == "number" && d.Plot.lbd.heatmap.plugins.crosslang.on == true, ...
    "plot lbd.heatmap axis_formats and plugins");
end

function checkDerived(p)
% A plugin's analysis saved from Explore (README.md, "Derived result fixture definition").
d = lbd.load(p);
expect(d.Title == "Sweep – Demo peak fit" && d.ParentId == "01936d2a-7e10-7000-8000-00000000c0de", "derived title, parent");
expect(isequal(d.Axes.f.Data(:)', [4e9 5e9 6e9]) && d.Axes.f.Unit == "Hz", "derived f");
expect(isequal(d.Axes.power.Data(:)', [-30 -20]) && d.Axes.power.Unit == "dBm", "derived power");
expect(isequal(d.Values.data.Data, [1 5 2; 11 15 12]) && d.Values.data.Unit == "dB", "derived data");
expect(isequaln(d.Values.centre.Data(:)', [5e9 NaN]) && d.Values.centre.Unit == "Hz", "derived centre");
expect(isequaln(d.Values.width.Data(:)', [2e8 NaN]), "derived width");
expect(isequaln(d.Values.centre_error.Data(:)', [1e8 NaN]) && isequaln(d.Values.width_error.Data(:)', [2e6 NaN]), "derived errors");
expect(isequaln(d.Values.curve.Data, [0.5 5 0.5; NaN NaN NaN]), "derived curve");
df = d.Meta.derived_from;
expect(df.layout == 1 && numel(df.files) == 1 && df.files(1) == "sweep.lbd" && df.ids(1) == d.ParentId, "derived_from files, ids");
expect(df.plugin == "lbd-demo" && df.plugin_version == "0.1.0" && df.contribution == "analyses/peak_fit", "derived_from plugin");
expect(string(jsondecode(char(df.parameters)).background) == "constant", "derived_from parameters");
expect(isinteger(df.seed) && df.seed == int64(2)^53 - 1, "derived_from seed");
expect(startsWith(df.lbd, "python lbd ") && ~isempty(regexp(df.made, '^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$', 'once')), "derived_from lbd, made");
expect(df.errors.centre == "centre_error" && df.errors.width == "width_error", "derived_from errors");
steps = jsondecode(char(df.steps));
expect(iscell(steps) && numel(steps) == 3 && string(steps{1}.value) == "S21" && isempty(steps{1}.form), "derived steps: the value");
expect(string(steps{2}.op) == "lbd-demo:add_offset" && steps{2}.params.offset == 2, "derived steps: the operation");
expect(string(steps{3}.analysis) == "lbd-demo:peak_fit" && string(steps{3}.version) == "0.1.0" && ...
    steps{3}.stopped == false, "derived steps: the analysis");
rows = steps{3}.rows;               % one entry per row, in order; a failed row has its error's text
if ~iscell(rows), rows = num2cell(rows); end
failed = cellfun(@(r) ~isempty(r.error), rows);
expect(numel(rows) == 2 && isequal(failed(:)', [false true]), "derived steps: the analysis's rows");
expect(d.Meta.source_meta.sample == "chip – é", "derived source_meta");
end

function checkPluginData(p, there)
% A plugin's results (spec 1.10), in plugins/ only (README.md, "Plugins fixture definition").
r = lbd.pluginData(p, "lbd-demo");
if ~there
    expect(isempty(r), "pluginData of a file without /plugins");
    return
end
expect(r.plugin == "lbd-demo" && r.version == "1.2.0" && r.written == "2026-12-04T09:30:00.125Z", "plugin attributes");
expect(isstruct(r.from) && string(r.from.contribution) == "find-peaks" && r.from.parameters.height == 0.5, "plugin from");
expect(r.count == 2, "plugin count");
expect(isequal(r.positions, [1; 3]), "plugin positions");
expect(isequal(r.table, [0 1 2; 10 11 12]), "plugin table");
expect(isequal(r.names(:)', ["first" "zweite – ü"]), "plugin names");
expect(r.details.method == "local maxima" && isequal(r.details.widths, [0.1; 0.2]), "plugin details");
end

function expect(cond, what)
if ~cond
    error('crosslang:mismatch', 'mismatch: %s', what);
end
end

function a = plotAttrs(p)
% The saved view's attributes as written (text, compared exactly; matplotlib left out: a writer
% records its own version).
a = struct();
info = h5info(p);
k = find(strcmp({info.Groups.Name}, "/plot"), 1);
if isempty(k), return; end
for at = info.Groups(k).Attributes'
    if at.Name == "matplotlib", continue; end
    v = at.Value;
    if iscell(v), v = string(v); end
    a.(matlab.lang.makeValidName(at.Name)) = string(v);
end
end
