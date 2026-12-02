function together(kind, folder)
%TOGETHER  One step of LBD in a child MATLAB, for the tests that run every language together
%   (plan 24). The same KINDs, with the same files and words, as together.py and together.jl:
%   see together_helpers.py. LBD_CRASH_AT names a step where the child is killed.
%   Run as: matlab -batch "addpath(...); together(getenv('LBD_KIND'), getenv('LBD_FOLDER'))"
folder = string(folder);
p = fullfile(folder, "f.lbd");
switch string(kind)
    case "writer"
        mode = string(getenv('LBD_TEST_MODE'));
        if mode == "", mode = "x"; end
        w = lbd.Writer(p, FinishOnCopy=getenv('LBD_TEST_COPY') == "1", Mode=mode);
        w.addAxis("x", [1 2 3]);
        w.addValue("y", [], "x");
        L = w.Labels;
        L.Tags = "together";
        w.Labels = L;
        for i = 1:3
            w.write(x=i, y=i + 0.5);          % x: the index of the position
        end
        if getenv('LBD_TEST_CHANGE') == "1"
            w.Description = "set after the start";
        end
        w.close();
    case "save"
        d = lbd.load(p);
        d.Title = "saved again";
        d.save(p);
    case "edit"
        lbd.setLabels(p, Star=true);
    case "tag"
        lbd.setLabels(p, Tags=string(getenv('LBD_TEST_TAG')));
    case "save_after"
        d = lbd.load(p);
        fclose(fopen(fullfile(folder, "loaded"), 'w'));
        t = tic;
        while ~isfile(fullfile(folder, "go")) && toc(t) < 300
            pause(0.05);
        end
        d.Title = "saved by the script";
        [~, n, e] = fileparts(d.save(p));
        disp("saved as " + n + e);
    case "edit_open"
        o = lbd.open(p, Mode="r+");
        o.Title = "in place";
        o.save();
        o.close();
    case "overwrite"
        d = lbd.load(p);
        d.write(x=2, y=9.5);                  % x: the index of the position
        d.save(p, Overwrite=true);
    case "edit_data"
        o = lbd.open(p, Mode="r+", Overwrite=true);
        o.write(x=2, y=9.5);                  % x: the index of the position
        o.close();
    case "recover"
        lbd.recover(p + ".writing");
    case "repair"
        lbd.recover(p);
    case "check"
        check(folder);
    otherwise
        error('together:kind', 'unknown kind %s', kind);
end
disp("done");
end

function check(root)
% Every case folder in ROOT: each .lbd and .lbd.writing file read or recovered; the answers in
% <case>/matlab.json.
state = warning('off', 'all');
restore = onCleanup(@() warning(state));
for c = dir(root)'
    if ~c.isdir || startsWith(c.name, "."), continue, end
    folder = fullfile(root, c.name);
    files = dir(folder);
    names = sort(string({files(~[files.isdir]).name}));
    names = names(endsWith(names, ".lbd") | endsWith(names, ".lbd.writing"));
    out = containers.Map();
    for name = names
        out(char(name)) = checkOne(fullfile(folder, name));
    end
    text = '{}';
    if out.Count > 0
        text = jsonencode(out);
    end
    fid = fopen(fullfile(folder, "matlab.json"), 'w', 'n', 'UTF-8');
    fwrite(fid, unicode2native(text, 'UTF-8'));
    fclose(fid);
end
end

function r = checkOne(path)
% Load the file; a .writing file, or a finished one with HDF5's mark, recovered first.
how = "loaded";
try
    if endsWith(path, ".writing")
        how = "recovered";
        evalc('path = lbd.recover(path);');
    else
        try
            lbd.load(path);
        catch err
            if err.identifier ~= "lbd:marked", rethrow(err); end
            how = "repaired";
            evalc('path = lbd.recover(path);');
        end
    end
    d = lbd.load(path);
catch err
    r = struct('how', "error", 'error', string(err.message));
    return
end
[~, n, e] = fileparts(path);
y = double(d.Values.y.Data(:)');                % jsonencode writes NaN as null, as the others do
tags = sort(string(d.Labels.Tags));
edited = cellfun(@(x) changedOf(x), d.Edited, 'UniformOutput', false);   % each edit's Changed
r = struct('how', how, 'file', n + e, 'y', {y}, 'id', string(d.Id), 'tags', {cellstr(tags)}, ...
    'star', logical(d.Labels.Star), 'title', string(d.Title), 'edited', {edited});
end

function c = changedOf(entry)
% An edit's Changed as a list (a cell, so jsonencode writes a list even for one name).
c = {};
if isfield(entry, 'Changed'), c = cellstr(string(entry.Changed)); end
end
