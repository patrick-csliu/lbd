% Uses: lbd.info
% Four files to sum up, as a measurement script would leave them.
if ~isfolder("runs"), mkdir("runs"); end
samples = ["A" "A" "B" "B"];
gains = [10 20 10 20];
for k = 1:4
    d = lbd.Dataset(sprintf("Run %d", k));
    d.addAxis("freq", linspace(1e6, 2e6, 50 * k), Unit="Hz");
    d.addValue("signal", ones(1, 50 * k), "freq", Unit="V");
    d.Meta.sample = samples(k);
    d.Meta.gain_dB = gains(k);
    d.save(sprintf("runs/run_%d.lbd", k));
end

fprintf("%-10s %-6s %-6s %7s %6s\n", "file", "title", "sample", "gain_dB", "points");
files = dir("runs/*.lbd");
for k = 1:numel(files)
    h = lbd.info(fullfile(files(k).folder, files(k).name));   % the header only: fast, even for many files
    points = h.Values.signal.Shape(1);                % shapes are known without reading the data
    fprintf("%-10s %-6s %-6s %7d %6d\n", files(k).name, h.Title, h.Meta.sample, h.Meta.gain_dB, points);
end
