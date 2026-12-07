# Linux deployment

Target: Cura 5.14.0 (AppImage), external Node 20+ and external Python 3.10+.
Cura supplies the plugin's Python/Qt libraries. No npm or pip package is needed.

Live-tested on Debian 13 with XFCE and GNOME Keyring: plugin load, connection
discovery, Cura reads, unpaired printer reads and printer pairing with the key
kept in the keyring.
Other distributions and keyring services follow the same interfaces but were not
exercised. See [tested versions](TESTED.md).

## Where Cura keeps things

Linux Cura follows the XDG base directories and, unlike Windows and macOS,
splits its files over two folders:

| Item | Default, relative to home | Override |
|---|---|---|
| Connection file `cura-mcp-bridge.json`, `cura.cfg` | `.config/cura/5.14` | `XDG_CONFIG_HOME` |
| Plugins, profiles, `cura.log` | `.local/share/cura/5.14` | `XDG_DATA_HOME` |

**Help > Show Configuration Folder** opens the first one; the plugin does not go
there. The helper scripts and the Node server apply both defaults.

## 1. Install the bridge plugin

Save your project and quit Cura. From the checkout:

```sh
python3 scripts/install_plugin.py
python3 scripts/install_plugin.py --apply
```

The first command shows the plan. The second refuses while a Cura process is
running and backs up an existing plugin. Start Cura once afterwards; the plugin
writes the connection file with mode 0600. `cura.log` then contains
`Loaded plugin CuraMcpBridge`.

```sh
python3 scripts/check_deployment.py --check-listener
```

## 2. Configure the MCP client

Create a staging folder, then register the server with absolute paths. Use
[the Linux client template](../examples/mcp-client-linux.json) and set the
printer origin locally. `CURA_MCP_PYTHON` is optional when `/usr/bin/python3`
exists. No launcher script is required: the server finds the connection file
itself.

## 3. Pairing storage

Printer Digest credentials are stored in the freedesktop Secret Service through
`libsecret-1.so.0` (Debian/Ubuntu package `libsecret-1-0`; Fedora `libsecret`).
GNOME Keyring, KWallet (with its Secret Service interface enabled) and KeePassXC
provide that service. The entry is labeled
`Cura MCP Bridge printer pairing (<printer host>)` in the default collection.

The MCP process needs the user's D-Bus session, which a client started from the
desktop session has. A locked keyring prompts for its password. On a headless
host without a Secret Service, pairing fails closed; unpaired reads still work.
There is no plaintext fallback.

## Limits

- The UltiTuner-derived tools need `CURA_ULTITUNER_CONFIG`; the Windows-only
  automatic discovery of that file does not apply.
- Project saves and STL/profile exports use hard links for atomic creation, so
  the destination file system must support them (not FAT/exFAT media).
