function big_meta(file, out)
%BIG_META  The large-metadata check (tests/crosslang/README.md, "Metadata over 64 KB"): a
%100 000-number metadata array refused when set, on a dataset and on the Writer (each message
%printed after "refused: "); FILE, an older writer's file holding one, loaded, changed and saved
%to OUT/bigmeta.lbd.
if ~isfolder(out), mkdir(out); end
big = 0:99999;
targets = {lbd.Dataset(), lbd.Writer(fullfile(out, "refused.lbd"))};
for k = 1:numel(targets)
    try
        targets{k}.Meta = struct('big_array', big);
    catch err
        fprintf('refused: %s\n', err.message);
    end
end
d = lbd.load(file);
d.Title = "edited by matlab";
d.save(fullfile(out, "bigmeta.lbd"));
end
