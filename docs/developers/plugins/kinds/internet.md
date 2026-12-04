---
search:
  boost: 0.3
---
# Internet

A plugin that uses the internet says so in its manifest, with the reason:

```toml
lbd_plugin_api = 1
id = "lbd-weather"
name = "Weather notes"
requires_lbd = ">=3.1"

[declares]
network = { uses = true, why = "reads the lab's weather station" }
files = { reads = "given" }
extra = { writes = false }

[[contributions.commands]]
name = "today"
title = "Today's weather"
function = "lbd_weather.commands:today"
```

The plugin's card in Settings → **Plugins** and the Add dialog say it under What it declares.

A plugin that connects without declaring it is let through (LBD can't stop a connection
reliably), but its process notices each connection (Python's audit hook on `socket.connect`) and
writes a Warning in the plugin's [log](../log-and-debugging.md), once per address and call:
`… connected to 192.0.2.7:443 without declaring internet use (the manifest's [declares] network)`.
Connections that aren't to an internet address (a local pipe) are not said.
