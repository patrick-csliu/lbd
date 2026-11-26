# Uses: LBD.info
using LBD, Printf

# Four files to sum up, as a measurement script would leave them.
folder = mkpath("runs")
for (k, (sample, gain)) in enumerate([("A", 10), ("A", 20), ("B", 10), ("B", 20)])
    d = LBD.Dataset("Run $k")
    add_axis!(d, "freq", collect(range(1e6, 2e6, 50k)); unit="Hz")
    add_value!(d, "signal", ones(50k), "freq"; unit="V")
    d.meta["sample"] = sample
    d.meta["gain_dB"] = gain
    LBD.save(joinpath(folder, "run_$k.lbd"), d)
end

@printf("%-10s %-6s %-6s %7s %6s\n", "file", "title", "sample", "gain_dB", "points")
for path in filter(endswith(".lbd"), readdir(folder; join=true))
    h = LBD.info(path)                                # the header only: fast, even for many files
    points = h["signal"].shape[1]                     # shapes are known without reading the data
    @printf("%-10s %-6s %-6s %7d %6d\n", basename(path), h.title, h.meta["sample"], h.meta["gain_dB"], points)
end
