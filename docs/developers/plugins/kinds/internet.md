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

A plugin that uses the internet without declaring it is let through (LBD can't stop a
connection reliably), but its process notices it (Python's audit hooks) and writes a Warning in
the plugin's [log](../log-and-debugging.md), once per address and call:

- a connection (`socket.connect`): `… connected to 192.0.2.7:443 without declaring internet use
  (the manifest's [declares] network)`;
- data sent without a connection (UDP's `socket.sendto`, `sendmsg`): `… sent data to …`;
- a name looked up (`socket.getaddrinfo`; a lookup can carry data too): `… looked up the address
  of …`. Local names (`localhost`, `127.0.0.1`) are not said.

Connections that aren't to an internet address (a local pipe) are not said. A program the plugin
starts (`subprocess`) is written in its log as Info, by name.

## What is enforced, and what is an agreement

LBD is honest about what it can and can't stop:

| | |
|---|---|
| Enforced | A plugin's process can't change measurement files or anything in your data folders, nor the files a call is given (writing, renaming, deleting are refused). Its own screen can't fetch, connect, or read LBD's page or token. |
| Noticed and logged | Undeclared connections, UDP, name lookups (Warning); programs started (Info). |
| An agreement only | What a program the plugin starts, or a native library it loads, does (they are beyond Python's audit hooks). What a screen sends by leaving its page (LBD closes it when it notices) or through WebRTC (the screen's security header can't refuse it). |

Declaring internet use, and saying why, is how a plugin tells you what it does; LBD can't prove it.
