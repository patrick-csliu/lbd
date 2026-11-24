function tests = test_broken
% The shared broken-file cases (tests/crosslang/broken.py, plan 23): every language's reader
% reads, warns or refuses alike, with words that say what happened. The files and the table are
% made by Python (h5py): run through `uv run`, or set LBD_PYTHON to a Python with h5py.
tests = functiontests(localfunctions);
end

function setupOnce(tc)
here = fileparts(mfilename('fullpath'));
addpath(fullfile(here, '..'));
tc.TestData.dir = string(tempname);
mkdir(tc.TestData.dir);
script = fullfile(here, '..', '..', '..', 'tests', 'crosslang', 'broken.py');
py = getenv('LBD_PYTHON');
if isempty(py), py = 'python'; end
[status, out] = system(sprintf('"%s" "%s" "%s"', py, script, tc.TestData.dir));
tc.TestData.made = status == 0;
tc.TestData.why = string(out);
end

function teardownOnce(tc)
rmdir(tc.TestData.dir, 's');
end

function testTheSharedCases(tc)
tc.assumeTrue(tc.TestData.made, "the broken-file cases need Python with h5py (run through uv run, " + ...
    "or set LBD_PYTHON): " + tc.TestData.why);
table = jsondecode(fileread(fullfile(tc.TestData.dir, "cases.json")));
files = fieldnames(table);
% jsondecode makes the file names into field names: the real ones are in the folder
names = string({dir(fullfile(tc.TestData.dir, "*.lbd")).name, dir(fullfile(tc.TestData.dir, "*.writing")).name});
problems = strings(0, 1);
state = warning('off', 'backtrace');
restore = onCleanup(@() warning(state));
for k = 1:numel(names)
    file = names(k);
    entry = table.(files{strcmp(files, matlab.lang.makeValidName(char(file)))});
    path = fullfile(tc.TestData.dir, file);
    [d, err, warns] = outcome(@() lbd.load(path));
    wrong = judge(file, entry, err, warns, false);
    if strlength(wrong) > 0 && isfield(entry, 'instead') && isfield(entry.instead, 'matlab')
        if strlength(judge(file, entry, err, warns, true)) == 0, wrong = ""; end   % what this HDF5 may do instead
    end
    if strlength(wrong) > 0, problems(end+1) = file + ": " + wrong; end %#ok<AGROW>
    if isfield(entry, 'save') && ~isempty(d)
        target = fullfile(tc.TestData.dir, "saved-" + erase(file, ".writing"));
        [~, serr] = outcome(@() d.save(target));
        if entry.save == "refuse"
            if strlength(serr) == 0
                problems(end+1) = file + ": saved; the save must be refused naming " + strjoin(string(entry.save_words), ", "); %#ok<AGROW>
            else
                lost = string(entry.save_words(~cellfun(@(w) contains(lower(serr), lower(w)), cellstr(string(entry.save_words)))));
                if ~isempty(lost), problems(end+1) = file + ": the save's refusal doesn't name " + strjoin(lost, ", ") + ": " + serr; end %#ok<AGROW>
                if ~isfile(target + ".rescue"), problems(end+1) = file + ": refused to save, but kept nothing in a rescue file"; end %#ok<AGROW>
            end
        elseif entry.save == "keep-created"
            if strlength(serr) > 0
                problems(end+1) = file + ": the save was refused (" + serr + "); it must keep created unchanged"; %#ok<AGROW>
            elseif string(h5readatt(path, '/', 'created')) ~= string(h5readatt(target, '/', 'created'))
                problems(end+1) = file + ": created was not kept"; %#ok<AGROW>
            end
        end
    end
    % recover_values: a file being written, recovered; repair_values: a finished file with HDF5's
    % mark, repaired in place by recover; then the values it holds
    values = [];
    if isfield(entry, 'recover_values'), values = entry.recover_values; end
    if isfield(entry, 'repair_values'), values = entry.repair_values; end
    if ~isempty(values)
        [out, rerr] = outcome(@() lbd.recover(path));
        if strlength(rerr) > 0
            problems(end+1) = file + ": recover failed: " + rerr; %#ok<AGROW>
        else
            r = lbd.load(out);
            for name = string(fieldnames(values))'
                want = double(values.(name));
                got = double(r.Values.(name).Data);
                if isvector(got), got = got(:); want = want(:); end
                if ~isequal(got, want)
                    problems(end+1) = file + ": recovered " + name + " is " + mat2str(got) + ", not " + mat2str(want); %#ok<AGROW>
                end
            end
        end
    end
end
tc.verifyEmpty(problems, "broken-file cases:" + newline + "  " + strjoin(problems, newline + "  "));
end

function [value, err, warns] = outcome(f)
% Run f and return its value ([] if it failed), the error text ("" if none) and the warnings' texts.
value = [];
err = "";
lastwarn('');
try
    text = evalc('value = f();');
catch e
    err = string(e.message);
    text = "";
end
warns = strings(0, 1);
if contains(string(text), "Warning:")          % the warnings as printed (one may take several lines)
    warns = strtrim(extractAfter(string(text), "Warning:"));
end
end

function wrong = judge(file, entry, err, warns, instead)
% What is wrong with an outcome ("": right), as broken.py's judge(); INSTEAD: judged by what the
% case allows MATLAB to do instead (an HDF5 that can't do better).
if instead
    for key = string(fieldnames(entry.instead.matlab))'
        entry.(key) = entry.instead.matlab.(key);
    end
end
words = string(entry.words);
stem = extractBefore(file + ".", ".");
    function lost = missing(text)
        text = lower(replace(replace(text, file, "<file>"), stem, "<file>"));
        lost = words(~arrayfun(@(w) contains(text, lower(w)), words));
    end
wrong = "";
switch entry.expect
    case "refuse"
        if strlength(err) == 0
            wrong = "read it; it must be refused naming " + strjoin(words, ", ");
        elseif ~isempty(missing(err))
            wrong = "refused, but the message doesn't name " + strjoin(missing(err), ", ") + ": " + err;
        end
    otherwise
        if strlength(err) > 0
            wrong = "refused it (" + err + "); it must be read";
        elseif entry.expect == "read" && ~isempty(warns)
            wrong = "warned " + strjoin(warns, " | ") + "; it must read without a warning";
        elseif entry.expect == "warn" && isempty(warns)
            wrong = "read without a warning; it must warn naming " + strjoin(words, ", ");
        elseif entry.expect == "warn" && ~isempty(missing(strjoin(warns, " ")))
            wrong = "warned without naming " + strjoin(missing(strjoin(warns, " ")), ", ") + ": " + strjoin(warns, " | ");
        end
end
end
