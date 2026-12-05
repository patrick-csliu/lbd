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
requires_lbd = ">=3.2"

[declares]
network = { uses = true, why = "reads the weather service's forecast", hosts = ["weather.example.org"] }
files = { reads = "given" }
extra = { writes = false }

[[contributions.commands]]
name = "today"
title = "Today's weather"
function = "lbd_weather.commands:today"
```

The plugin's card in Settings → **Plugins** and the Add dialog say it under What it declares,
with the `hosts` it names. The hosts are what the plugin says, for the user to read: LBD doesn't
check them. A connection to a host the list doesn't name isn't stopped, and isn't noticed either;
only use without `uses = true` is (below).

A plugin that uses the internet without declaring it is let through (LBD can't stop a
connection reliably), but its process notices it (Python's audit hooks) and writes a Warning in
the plugin's [log](../log-and-debugging.md), once per address and call:

- a connection (`socket.connect`, and asyncio's, also on Windows): `… connected to 192.0.2.7:443
  without declaring internet use (the manifest's [declares] network)`;
- data sent without a connection (UDP's `socket.sendto`, `sendmsg`, asyncio's datagrams): `… sent
  data to …`;
- a name looked up (`socket.getaddrinfo`, `gethostbyname`, `gethostbyname_ex`; a lookup can carry
  data too): `… looked up the address of …`; an address looked up (`gethostbyaddr`,
  `getnameinfo`): `… looked up the name of …`.

This computer isn't the internet: connections, data and lookups to it (`localhost`, `127.0.0.1`
and the rest of 127.0.0.0/8, `::1`) are never said, nor asyncio's own pair of sockets, nor a local
pipe. A program the plugin starts (`subprocess`, `os.system`, `os.startfile`, `os.spawn*`,
`os.exec*`) is written in its log as Info, by name.

## What is enforced, and what is an agreement

LBD is honest about what it can and can't stop:

| | |
|---|---|
| Enforced | A plugin's own screen can't fetch or connect (`fetch`, `XMLHttpRequest`, WebSocket), read LBD's page or token, or load another site in its place (the browser refuses it: the screen's and LBD's page's security headers). |
| Refused for mistakes (a tripwire) | A plugin's process can't change measurement files or anything in your data folders, nor the files a call is given (writing, renaming, deleting are refused, by any spelling of the path), nor read or change LBD's own files (its settings, its database, the running viewer's token) or connect to LBD Viewer itself. This guards against mistakes; it isn't a lock against a plugin that sets out to get around it (compiled code, `ctypes`, changing LBD's watcher in its own process), as any program on your computer can. |
| Noticed and logged | Undeclared connections, UDP, name lookups to other computers (Warning); programs started (Info). |
| An agreement only | The hosts a plugin names (`hosts`): shown, never checked. What a program the plugin starts, or a native library it loads, does (they are beyond Python's audit hooks). That a plugin's own screen sends nothing through WebRTC (the browser lets that through: no security header can refuse it). |

Declaring internet use, and saying why, is how a plugin tells you what it does; LBD can't prove it.
