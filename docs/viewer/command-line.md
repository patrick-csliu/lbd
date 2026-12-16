# Command line

How to start and stop LBD Viewer from a terminal, and how it runs.

```
lbd-view [paths...] [--open-in WAY] [--port N] [--no-browser] [--idle-exit SECONDS] [--new] [--stop] [--dev]
         [--no-plugins] [--plugin-dev FOLDER] [--version]
```

| Argument | Meaning |
|---|---|
| `paths` | `.lbd` files to open, and/or folders to add to the Library's folders. If a viewer is already running, files open as tabs in the viewer page you used last (or in new pages, as set in [Settings](settings.md#general)); without files, LBD's window comes to the front (a new browser tab opens when the viewer opens in tabs). Several started at once (several files opened together from Explorer or Finder) give one viewer: the others hand it their files. A file being moved between viewer pages at that moment opens once the move has ended. |
| `--open-in WAY` | How the pages open this time: `window` (LBD's own window), `browser-window` (a Chrome or Edge window) or `tab` (a browser tab). Without it: the setting **Open LBD Viewer in** ([Settings](settings.md#general)); with `--dev` or `--no-browser`, a browser tab. |
| `--port N` | Use this port instead of a free one. |
| `--no-browser` | Print the address instead of opening a browser. |
| `--idle-exit SECONDS` | Stop this long after the last viewer window or tab closes (default 90). `0` keeps it running. |
| `--new` | Start a separate viewer even if one is running. Files you double-click keep going to the one that was running. |
| `--stop` | Stops the running viewer and exits; labels waiting are written first. The installers use it. |
| `--dev` | For development: port 8765, session code `dev`, never stops by itself. |
| `--no-plugins` | Start a separate viewer with plugins turned off: none is looked for, listed or run, also in the processes it starts. For checking whether a problem comes from a plugin. Not started while another viewer runs on the same settings (it would share your Library): stop that one first (`--stop`), or set `LBD_CONFIG_DIR` to a scratch folder. |
| `--plugin-dev FOLDER` | For writing a plugin: start a separate viewer that loads the plugin project in `FOLDER` from its source, on for this run and marked as a development plugin. Give it again for more folders. Like `--no-plugins`, not started while another viewer runs on the same settings. See [Your first plugin](../developers/plugins/first-plugin.md). |
| `--version` | Print the version. |

On Windows, the installed program is `lbd-view.exe` in the install folder. On Linux,
`install.sh` puts `lbd-view` in `~/.local/bin`. On macOS, it is
`"/Applications/LBD Viewer.app/Contents/MacOS/lbd-view"`, or `lbd-view` after a uv install.
Where the viewer keeps its settings, database and logs: [Settings → Where things are
stored](settings.md#where-things-are-stored).

## How it runs

- The viewer is a small web server on your computer. It only accepts connections from this
  computer (`127.0.0.1`).
- Each start creates a random *session code*. It is part of the address the viewer opens and is
  required for every request, so other web pages in your browser can't read your files through
  the viewer. A bookmarked address only works while that viewer is running.
- *One viewer at a time:* a second start (for example double-clicking another file) hands the
  file to the running viewer instead of starting a second server.
- *Automatic shutdown:* open tabs tell the viewer every 10 seconds that they are still there.
  About 90 seconds after the last tab closes, the viewer stops by itself. If no tab connects at
  all after a start, it waits at least 60 seconds first. While a tab is open the viewer keeps
  running, also after the computer slept: on waking, the tabs get 15 seconds to say they are
  still there.
- *Stopping it yourself:* `lbd-view --stop`, or Ctrl+C in the terminal where it runs (it
  prints "LBD Viewer stopped"), stops it within a second or two. A save in progress finishes first, and
  labels not yet written go into their files. The drawing processes of the Library's previews
  stop with it, and also stop by themselves if the viewer was ended another way (killed,
  crashed).

## lbd convert

`lbd convert FILE...` converts other programs' data files into new `.lbd` files with an installed
plugin's converter, as the viewer's **Convert to .lbd…** does: it comes with the Python `lbd`
package (`pip install "lbd[plugins]"`), not with the installed viewer. Its options and what it
prints: [Converters](../developers/plugins/kinds/converters.md#lbd-convert).

Next: [Troubleshooting](../getting-started/troubleshooting.md), when something doesn't work.
