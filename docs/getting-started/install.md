# Install

Install LBD Viewer, the app that finds, explores and plots your data files, in about ten minutes.
It brings its own Python and needs no other software. The modules that let your own programs
write `.lbd` files are installed separately, next: [Language modules](language-modules.md).

There are two ways to the same result: the [one command](#lbd-viewer-one-command) (quickest, for
most people), or the installer for your system from the release page (where scripts aren't
allowed, or to choose in its windows), below the command. Either installs for your user only;
an install for all users of a computer isn't offered ([LBD for a lab](lab.md)).

## LBD Viewer: one command

The quickest way to install or upgrade the viewer gets the latest release from GitHub:

=== "Windows"

    In PowerShell (no administrator rights needed):

    ```powershell
    irm https://github.com/patrick-csliu/lbd/releases/latest/download/install.ps1 | iex
    ```

    It downloads the setup program, checks it, and runs it silently with the installer's
    shortcuts (or your earlier choice). To choose, run it with options:

    ```powershell
    & ([scriptblock]::Create((irm https://github.com/patrick-csliu/lbd/releases/latest/download/install.ps1))) -DesktopShortcut
    ```

    `-DesktopShortcut` adds a desktop shortcut, `-NoStartMenu` leaves out the Start menu one.

=== "Linux"

    ```bash
    curl -fsSL https://github.com/patrick-csliu/lbd/releases/latest/download/install.sh | sh
    ```

    It downloads the package for this computer, checks it, unpacks it and runs its `install.sh`
    (below), which takes the default answers. To choose, add options after `sh -s --`:
    `--desktop` (a desktop shortcut), `--no-menu` (not in the applications menu), `--no-fonts`
    (skip the Arial check). For example `curl -fsSL … | sh -s -- --desktop`.

=== "macOS"

    In Terminal:

    ```bash
    curl -fsSL https://github.com/patrick-csliu/lbd/releases/latest/download/install-macos.sh | sh
    ```

    It downloads the disk image for this Mac (Apple Silicon or Intel), checks it, and copies
    LBD Viewer to Applications, replacing an older one (never a newer one). macOS usually doesn't
    block it then (step 3 below), but it may.

Each script checks the download before it installs ([What the scripts check](#what-the-scripts-check)).
To build the viewer yourself from the source, see [Build LBD yourself](../developers/build-yourself.md).

## LBD Viewer on Windows

1. Run `LBD-Viewer-<version>-windows-x64-setup.exe`. No administrator rights are needed; it
   installs for your user only.
2. Choose the shortcuts: *Add LBD Viewer to the Start menu* (ticked by default) and *Create a
   desktop shortcut* (not ticked). An upgrade remembers your choice.
3. Optionally tick *Open LBD Viewer now* at the end.

The installer puts the viewer in `%LOCALAPPDATA%\Programs\LBDViewer`, adds the shortcuts you
chose, makes double-clicking `.lbd` files open the viewer, and puts the language modules in
`%LOCALAPPDATA%\Programs\LBDViewer\sdk`.

| Task | How |
|---|---|
| Upgrade | Run the installer of the new version; it replaces the old one. A running viewer is first asked to stop (labels still waiting are written into their files), and stopped by force only if it hasn't ended after 10 seconds. An older installer refuses ([Going back](updates.md#going-back-to-an-older-version)). |
| Uninstall | Windows Settings → Apps → *LBD Viewer* → Uninstall. It removes the program and the `.lbd` file association, and asks whether to keep your presets and settings (including the list of folders) in `%APPDATA%\lbd`: *Yes* (the default) keeps them, *No* moves them to the Recycle Bin. |

LBD Viewer opens in a window of its own, made by Windows' own web engine (WebView2, part of
Windows 11 and of Edge's updates on Windows 10); without it, LBD uses an Edge window and says why.
Settings → General → **Open LBD Viewer in** chooses a browser tab instead.

Requirements: 64-bit Windows 10 or 11.

## LBD Viewer on Linux

1. Unpack the archive:
   ```bash
   tar xzf lbd-viewer-<version>-linux-x86_64.tar.gz
   ```
2. Run the installer for your user. No root is needed:
   ```bash
   cd lbd-viewer-<version>-linux-x86_64 && ./install.sh
   ```

`install.sh` asks two questions: *Show LBD Viewer in the applications menu? [Y/n]* and *Add a
shortcut to the desktop? [y/N]* (Enter takes the capital letter). Run without a terminal (in a
script), it takes the defaults. Then it:

- puts the viewer in `~/.local/share/lbd-viewer`, and the language modules in its `sdk` folder;
- links the `lbd-view` command into `~/.local/bin` (if that isn't on your `PATH`, it says so; the
  menu entry still works);
- adds the shortcuts you chose. Without the menu entry, double-clicking `.lbd` files still works:
  the entry is installed but hidden;
- registers the file type `application/x-lbd` for `*.lbd` files, with the viewer as its default app.

### Fonts

LBD's default style uses Arial, and figures can only be drawn with fonts that are installed. Most
Linux systems don't have Arial, so `install.sh` checks and, if it's missing, offers to install it
with the system's core fonts package (this needs `sudo`, and you accept Microsoft's licence for
the fonts). To do it yourself:

```bash
sudo apt-get install ttf-mscorefonts-installer      # Debian, Ubuntu
```

openSUSE: `sudo zypper install fetchmsttfonts`; Arch: `ttf-ms-fonts` from the AUR; Fedora: the
`msttcore-fonts-installer` package from mscorefonts2.sourceforge.net. Or choose another font for
the default style on the Styles page, such as DejaVu Sans, which is always available.
`./install.sh --no-fonts` skips the check.

| Task | How |
|---|---|
| Upgrade | Run `install.sh` of the new version. It stops a running viewer first (gently, as on Windows) and refuses a version older than the installed one. |
| Uninstall | `./uninstall.sh` in the unpacked folder, or `~/.local/share/lbd-viewer/uninstall.sh`. It asks whether to keep your presets and settings in `~/.config/lbd`; the default keeps them, otherwise they go to the desktop's trash when there is one. |

The Linux app opens in a Chrome, Edge, Chromium or Brave window when one is installed, else in a
tab of your default browser: LBD's own window needs GTK's Python part, which this package doesn't
bring yet. (Run from source with PyGObject and WebKitGTK installed, it opens in its own window.)

Requirements: a 64-bit Linux desktop with a web browser. The file association and menu entry use
the standard freedesktop tools (`xdg-mime`, `update-mime-database`), which desktop distributions
include.

## LBD Viewer on macOS

1. Download the disk image for your Mac from the release on GitHub. Apple menu → *About This
   Mac*: "Chip: Apple M…" needs `LBD-Viewer-<version>-macos-arm64.dmg`, "Processor: Intel" needs
   `LBD-Viewer-<version>-macos-x86_64.dmg`.
2. Open the disk image and drag *LBD Viewer* onto *Applications*.
3. Approve the first start once. LBD Viewer isn't signed by an Apple-registered developer (that
   costs a yearly fee), so macOS first blocks it: *"Apple could not verify 'LBD Viewer' is free
   of malware…"*. Click *Done*, then open *System Settings → Privacy & Security*, scroll down
   to *"LBD Viewer was blocked…"*, click *Open Anyway* and enter your password. In Terminal,
   this does the same:
   ```bash
   xattr -dr com.apple.quarantine "/Applications/LBD Viewer.app"
   ```
   After each update, approve the new version the same way.

Then double-clicking a `.lbd` file opens it in LBD Viewer, in its own window (made by macOS's
web engine). LBD Viewer is in Launchpad and Spotlight; for a Dock icon, drag it from Applications
onto the Dock. It quits with ⌘Q; closing its last window leaves it in the Dock, as other Mac apps
do. (Opened in a browser tab instead, Settings → General, it also quits by itself 90 seconds after
the last viewer tab is closed.)

| Task | How |
|---|---|
| Upgrade | Drag the new *LBD Viewer* onto *Applications* and replace the old one, then approve it once (step 3). |
| Uninstall | Drag *LBD Viewer* from Applications to the Trash. Your presets and settings in `~/Library/Application Support/lbd` are kept; delete that folder to remove them too. |

Requirements: macOS 14 (Sonoma) or newer, on an Apple Silicon or Intel Mac.

### Without the app: Python packages

The viewer also installs as a Python package with [uv](https://docs.astral.sh/uv/), in its own
environment with its own Python, adding the `lbd-view` command but no app icon and no
double-clicking. macOS doesn't ask for approval then. This works on Windows and Linux too.

Requirements: uv (`brew install uv`, or see its
[installation page](https://docs.astral.sh/uv/getting-started/installation/)). uv downloads the
Python the viewer is tested with.

1. From the release on GitHub, download both wheels into one folder:
   `lbd_viewer-<version>-py3-none-any.whl` and `lbd-<version>-py3-none-any.whl`.
2. In Terminal, in that folder:
   ```bash
   uv tool install --python 3.12 ./lbd_viewer-<version>-py3-none-any.whl --with ./lbd-<version>-py3-none-any.whl
   ```
   `--python 3.12` is the Python the viewer is tested with (the newest can lack ready-made h5py
   packages for a while); the second file gives it exactly its own `lbd` module.
3. Start it with `lbd-view`, or `lbd-view ~/Data/measurements` to add a folder. It opens in your
   browser. If the command isn't found, run `uv tool update-shell` once and open a new Terminal
   window.

| Task | Command |
|---|---|
| Upgrade | the same `uv tool install` command with the new files, plus `--force` |
| Uninstall | `uv tool uninstall lbd-viewer`. Your presets and settings in `~/Library/Application Support/lbd` are kept; delete that folder to remove them too. |

## What the scripts check

Each release has a file `SHA256SUMS` with the checksum of every file in it. The script installs
only if the installer's checksum matches; otherwise it stops, says so and deletes the download.
This catches a damaged or changed download; it doesn't prove more than the release page itself
does. When a script fails it says why (no network, a checksum that doesn't match, no
permission), and nothing is left half-installed.

## Next

- [Language modules](language-modules.md): the module for each language your programs use.
- [First start](first-start.md): the questions the viewer asks the first time (2 minutes).
- Installing for several people, or on every computer of a lab: [LBD for a lab](lab.md).
