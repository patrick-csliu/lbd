% Called by scripts/check_doc_examples.py.
function run_matlab(jsonFile, langDir)
% Run every MATLAB doc block in its own workspace after a shared prelude.
addpath(langDir);
blocks = jsondecode(fileread(jsonFile));
work = tempname; mkdir(work); cd(work);
fid = fopen("thesis.lbd.json", "w"); fprintf(fid, '%s', '{"lbd_style": 4, "name": "thesis", "rcparams": {"figure.figsize": [4.72, 3.54]}}'); fclose(fid);
fails = 0;
for k = 1:numel(blocks)
    b = blocks(k);
    err = '';
    for withValues = [false true]
        if isfield(b, 'own_folder') && b.own_folder   % an example file: an empty folder of its own
            own = tempname(work); mkdir(own); cd(own);
        end
        err = runBlock(b.code, withValues);
        cd(work);
        if isempty(err), break; end
    end
    if isempty(err)
        fprintf('ok   %s\n', b.where);
    else
        fails = fails + 1;
        fprintf('FAIL %s  %s\n', b.where, err);
    end
end
fprintf('%d/%d ok\n', numel(blocks) - fails, numel(blocks));
end

function err = runBlock(code__, withValues__)
err = '';
try
    f = linspace(4e9, 8e9, 401); p = -40:4:0; s21 = exp(1i * (p' * f) * 1e-10);
    t = linspace(0, 1e-6, 201); v = sin(2e7 * t); counts = 1:201;
    d = lbd.Dataset("prelude");
    d.addAxis("power", p, Unit="dBm"); d.addAxis("freq", f, Unit="Hz"); d.addAxis("t", t, Unit="s");
    d.addValue("S21", s21, ["power" "freq"]); d.addValue("trace", v, "t");
    d.save("sweep.lbd", Overwrite=true); d.save("run.lbd", Overwrite=true);   % the prelude owns these files
    e = lbd.Dataset("Voltage sweep"); vv = linspace(-1, 1, 11);   % a file in general words (plan 25)
    e.addAxis("voltage", vv, Unit="V"); e.addAxis("freq", f, Unit="Hz");
    e.addValue("signal", exp(1i * (vv' * f) * 1e-9), ["voltage" "freq"]);
    e.save("signal.lbd", Overwrite=true); e.save("big.lbd", Overwrite=true); clear e vv
    if ~isfolder("data"), mkdir("data"); end
    d.save("data/a.lbd", Overwrite=true);
    if ~isfolder("out"), mkdir("out"); end
    T = [10 20]; measure = @(x) ones(1, 401); p = p; %#ok<ASGSL>
    if ~withValues__
        d = lbd.Dataset("fresh");
        d.addAxis("power", p, Unit="dBm"); d.addAxis("freq", f, Unit="Hz"); d.addAxis("t", t, Unit="s");
    end
    madeHere__(code__);
    evalc(code__);
catch e
    err = e.message;
end
end

function madeHere__(code)
% The prelude's files a block makes itself (the first call naming the file saves it): on a reader's
% computer they are new, so the block starts without the prelude's copy (a save over different
% measured data is refused: plan 31).
names = regexp(code, 'save\(\s*"([^"]+\.lbd)"', 'tokens');
for k = 1:numel(names)
    name = names{k}{1};
    first = regexp(code, '(\w+)\(\s*"' + regexptranslate("escape", string(name)) + '"', 'tokens', 'once');
    if ~isempty(first) && first{1} == "save" && isfile(name)
        delete(name);
    end
end
end
