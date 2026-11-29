# Recipes

Short answers to common tasks, in every language. Whole scripts with their figures are in the
[Examples](../examples/index.md).

## Write many files in a loop

=== "Python"

    ```python
    from pathlib import Path
    import numpy as np
    import lbd

    freq = np.linspace(4e9, 8e9, 401)
    out = Path("out")
    out.mkdir(exist_ok=True)

    for k, T in enumerate([10, 20, 50]):
        d = lbd.Dataset(title=f"Sweep at {T} K")
        d.add_axis("freq", freq, unit="Hz", label="Frequency")
        d.add_value("signal", np.ones(401), axes="freq")      # your measurement here
        d.meta["T_K"] = T
        d.save(out / f"sweep_{k:03d}.lbd", compression="gzip")
    ```

=== "MATLAB"

    ```matlab
    freq = linspace(4e9, 8e9, 401);
    T = [10 20 50];
    if ~isfolder("out"), mkdir("out"); end
    for k = 1:numel(T)
        d = lbd.Dataset(sprintf("Sweep at %g K", T(k)));
        d.addAxis("freq", freq, Unit="Hz", Label="Frequency");
        d.addValue("signal", ones(1, 401), "freq");          % your measurement here
        d.Meta.T_K = T(k);
        d.save(sprintf("out/sweep_%03d.lbd", k), Compression=true);
    end
    ```

=== "Julia"

    ```julia
    using LBD

    freq = collect(range(4e9, 8e9, 401))
    out = mkpath("out")
    for (k, T) in enumerate([10, 20, 50])
        d = Dataset("Sweep at $T K")
        add_axis!(d, "freq", freq; unit="Hz", label="Frequency")
        add_value!(d, "signal", ones(401), "freq")            # your measurement here
        d.meta["T_K"] = T
        LBD.save(joinpath(out, "sweep_$(lpad(k, 3, '0')).lbd"), d; compression=true)
    end
    ```

## A summary table of many files

=== "Python"

    ```python
    from pathlib import Path
    import lbd

    for p in sorted(Path("out").glob("*.lbd")):
        i = lbd.info(p)                                  # no value data: fast
        print(p.name, i.title, i.meta.get("T_K"), i.created)
    ```

=== "MATLAB"

    ```matlab
    files = dir("out/*.lbd");
    for k = 1:numel(files)
        i = lbd.info(fullfile(files(k).folder, files(k).name));   % no value data: fast
        fprintf("%s  %s  %s\n", files(k).name, i.Title, i.Created);
    end
    ```

=== "Julia"

    ```julia
    using LBD

    for p in filter(endswith(".lbd"), readdir("out"; join=true))
        i = LBD.info(p)                                  # no value data: fast
        println(basename(p), "  ", i.title, "  ", i.created)
    end
    ```

## Tell a file that needs a newer LBD from other errors

=== "Python"

    ```python
    import lbd

    try:
        d = lbd.load("signal.lbd")
    except lbd.LBDVersionError:
        print("This file needs a newer LBD module.")
    ```

=== "MATLAB"

    ```matlab
    try
        d = lbd.load("signal.lbd");
    catch err
        if err.identifier == "lbd:version"
            disp("This file needs a newer LBD module.");
        else
            rethrow(err);
        end
    end
    ```

=== "Julia"

    ```julia
    using LBD

    try
        d = LBD.load("signal.lbd")
    catch e
        e isa LBD.LBDVersionError || rethrow()
        println("This file needs a newer LBD module.")
    end
    ```

## Next

[Which function do I need?](which-function.md): every task with its function in each language.
