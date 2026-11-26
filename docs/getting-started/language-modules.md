# Install a language module

Install the module for each programming language you write files from, in every environment
that should read or write `.lbd` files. LBD has a module for each supported language, listed
below; more can be added ([Adding a language](../developers/adding-a-language.md)).

The easiest way is the viewer's **Language modules** page ([Language modules](../viewer/language-modules.md)):
it shows these commands with the paths of your computer filled in, plus a check command, an
example and the uninstall command. Install the modules from the same release as your viewer
([Versions](updates.md#versions)).

`<version>` below is the viewer's version as Python writes it: `2.0.0` for a release,
`2.1.0.dev0` for a development build (the viewer shows `2.1.0-dev`); the Language modules page
shows the real file name. `<sdk>` means the `sdk` folder of the installed viewer:

- Windows: `%LOCALAPPDATA%\Programs\LBDViewer\sdk`
- Linux: `~/.local/share/lbd-viewer/sdk`
- macOS: `/Applications/LBD Viewer.app/Contents/Resources/sdk` (installed with uv: inside the
  installed package; the Language modules page shows the path)

## Python

Requirements: Python 3.9 or newer. `numpy` and `h5py` are installed if missing.

Run the install in every environment (venv, conda env, Jupyter kernel) that should read or write
`.lbd` files. `[plot]` also installs [`lbd.plot`](../python/plotting.md), figures with the
viewer's styles from Python; it adds matplotlib, pydantic and platformdirs. On Linux, the default
style's font Arial may be missing: see [Fonts](install.md#fonts).

```bash
pip install "<sdk>/python/lbd-<version>-py3-none-any.whl[plot]"
```

Only reading and writing files, without plotting:

```bash
pip install "<sdk>/python/lbd-<version>-py3-none-any.whl"
```

In a Jupyter notebook cell, use `%pip install "...whl[plot]"` instead. The viewer's own packages
(web server, matplotlib) are not installed into your environment.

| Task | Command |
|---|---|
| Check | `python -c "import lbd; print(lbd.version())"`, and for plotting `python -c "import lbd.plot as lp; print(lp.list_styles())"` |
| Upgrade | `pip install --upgrade "<sdk>/python/lbd-<new version>-py3-none-any.whl[plot]"` |
| Uninstall | `pip uninstall lbd` |

## MATLAB

Requirements: MATLAB R2021b or newer. No toolboxes are needed.

Double-click `<sdk>/matlab/LBD.mltbx`, or run in MATLAB:

<!-- no-check -->
```matlab
matlab.addons.toolbox.installToolbox("<sdk>/matlab/LBD.mltbx")
```

| Task | Command |
|---|---|
| Check | `lbd.version()` |
| Upgrade | Install the `LBD.mltbx` of the new version; it replaces the old one. |
| Uninstall | Home → Add-Ons → Manage Add-Ons → LBD → Uninstall, or `t = matlab.addons.toolbox.installedToolboxes; matlab.addons.toolbox.uninstallToolbox(t(strcmp({t.Name}, "LBD")))` |

If the viewer was built without MATLAB, `<sdk>/matlab` contains the `+lbd` source folder instead
of `LBD.mltbx`. Add it to the path with `addpath("<sdk>/matlab"); savepath`.

## Julia

Requirements: Julia 1.9 or newer. HDF5.jl, JSON3.jl and OrderedCollections.jl are installed if
missing.

Run this in the Julia environment (project) where you want to use LBD:

<!-- no-check -->
```julia
using Pkg; Pkg.develop(path="<sdk>/julia")
```

| Task | Command |
|---|---|
| Check | `using LBD; LBD.version()` |
| Upgrade | `Pkg.develop` links to the folder, so installing a new viewer version updates the module. Restart Julia to load it. |
| Uninstall | `using Pkg; Pkg.rm("LBD")` |

## Without the viewer: from the source repository

On a computer that only records data, install the modules straight from a copy of the
repository:

| Language | Command |
|---|---|
| Python | `pip install "<repo>/languages/python[plot]"` or `pip install "lbd[plot] @ git+<repo URL>#subdirectory=languages/python"` |
| MATLAB | `addpath("<repo>/languages/matlab"); savepath` |
| Julia | `Pkg.develop(path="<repo>/languages/julia")` or `Pkg.add(url="<repo URL>", subdir="languages/julia")` |

## Next

[First start](first-start.md): the questions LBD Viewer asks the first time (2 minutes).
