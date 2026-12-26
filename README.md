# Häfele Connect Mesh — Home Assistant Integration

[![Tests](https://github.com/Harpik/haefele-connect-mesh-ha/actions/workflows/tests.yml/badge.svg)](https://github.com/Harpik/haefele-connect-mesh-ha/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Donate with PayPal](https://img.shields.io/badge/Donate-PayPal-00457C.svg?logo=paypal)](https://paypal.me/harpik3d) <!-- ha-marketplace:exclude-start -->[![HACS Default](https://img.shields.io/badge/HACS-Default-41BDF5.svg)](https://github.com/hacs/integration)<!-- ha-marketplace:exclude-end -->

Control your **Häfele Connect Mesh** Bluetooth Mesh lights directly from Home Assistant over BLE — **no cloud, no Häfele gateway hardware, no MQTT broker required**.

Home Assistant itself plays the role of a BT Mesh **GATT Proxy client**. It connects to a nearby mesh proxy node, encrypts messages with the keys from your `.connect` export, and drives the lights over the mesh.

## Features

- 🔵 Native BLE via Home Assistant's `bluetooth` integration
- 📡 **ESPHome Bluetooth Proxy compatible** — extend range without extra software
- 💡 On/Off, brightness, color temperature (Tunable White), hue/saturation (RGB)
- 🔀 One light per output on Mesh Boxes with several outputs
- 🔁 Automatic reconnection with `bleak-retry-connector` — immediate retry on disconnect, plus a 60 s heartbeat that also catches a link that stays open but no longer carries anything, and reconnects through another proxy
- 🎛️ **Physical remote changes are reflected in HA** — the coordinator polls every light every 15 s so wall-switch / Häfele-app presses show up in HA within seconds
- 💾 Persistent BT Mesh sequence numbers and IV Index (survives HA restarts — no replay risk)
- 🧩 HACS compatible, setup 100% via UI
- 🔐 No cloud. No phone. Keys stay on your HA install.

## Architecture

```
┌──────────────────────┐        BLE GATT         ┌──────────────────┐
│ Home Assistant       │ ──────(service 0x1828)──▶│  Mesh Proxy Node │
│ (bluetooth adapter   │                          │  (Häfele light)  │
│  or ESPHome proxy)   │                          └─────────┬────────┘
└──────────────────────┘                                    │ BT Mesh
                                                            ▼
                                              ┌───────────────────────────┐
                                              │ Other Häfele Mesh lights  │
                                              └───────────────────────────┘
```

HA opens **one** GATT connection to a single Häfele node that acts as a BT Mesh **proxy**. The integration locates that node by scanning live BLE advertisements for the Mesh Proxy service UUID (`0x1828`) carrying a Network ID derived from your `.connect` NetKey — it does not rely on stored MAC addresses, so reconnect still works when proxies move, get replaced, or the `.connect` export carries non-MAC identifiers. The connected node forwards every command and status update between HA and the rest of the mesh — so only one proxy-capable node needs to be reachable over BLE, regardless of how many lights are in the network.

> ⚠️ **Your network must contain at least one node that acts as a proxy.** Mains-powered Häfele lights do by default; the app has no setting for it. Nodes that only implement the GATT Proxy *service* without the Proxy feature (e.g. some battery-powered spots with it disabled for power reasons) will advertise UUID `0x1828`, accept a GATT connection, but never forward mesh traffic. The integration probes for a real Secure Network Beacon on connect and skips those automatically.

## Requirements

- Home Assistant **2024.11** or newer
- A Bluetooth adapter reachable by Home Assistant — either:
  - Local HCI adapter on the HA host (Pi built-in, USB dongle, …), **or**
  - An [ESPHome Bluetooth Proxy](https://esphome.io/components/bluetooth_proxy.html) on the same network
  - ⚠️ **Scanner-only BLE gateways do not work.** Shelly BLE gateways, BTHome-style bridges and ESPHome proxies without `active: true` forward advertisements to HA but never open outbound GATT connections. This integration needs a real GATT link to a mesh proxy node, so an advertisement-only gateway can't drive it — no matter how well it hears the lights.
- Häfele Connect Mesh lights provisioned via the Häfele Connect app
- A `.connect` export file from that app

<!-- ha-marketplace:exclude-start -->
## Installation

### HACS (recommended)

[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Harpik&repository=haefele-connect-mesh-ha&category=integration)

The integration is in the HACS default catalog, so there is no need to add a custom repository:

1. Open **HACS** (the **Marketplace** from Home Assistant 2026.11)
2. Search for **Häfele Connect Mesh Direct (Bluetooth)**
3. Download it
4. Restart Home Assistant

### Manual

```bash
# From your HA config directory
cd config/custom_components
git clone https://github.com/Harpik/haefele-connect-mesh-ha.git haefele_tmp
mv haefele_tmp/custom_components/haefele_mesh .
rm -rf haefele_tmp
```

Restart Home Assistant.
<!-- ha-marketplace:exclude-end -->

## Setup

1. **Settings → Devices & Services → + Add Integration** → search **Häfele Connect Mesh**
2. Provide your `.connect` export in either of these two ways:
   - **Upload `.connect` file** — recommended, just attach the file you exported from the Häfele Connect app
   - **…or paste file contents** — fallback for when the file picker isn't convenient (e.g. mobile browsers), open the export in a text editor and paste the full JSON
3. Confirm discovered devices — one HA device per light or Mesh Box is created, with one light per output

HA picks the Bluetooth adapter automatically via the core `bluetooth` integration (configure the preferred adapter there if you have more than one).

### Exporting the `.connect` file

1. Open the **Häfele Connect Mesh** app
2. **Settings → Share → Share network file**
3. Save the file somewhere your HA browser can reach
4. In the HA setup form, either upload it directly or open it in a text editor and paste the contents

> 🔑 **The `.connect` file contains the keys of your network.** Whoever has it can control your lights from Bluetooth range. Keep it private, and never attach it to an issue or a forum post: the integration's diagnostics have what is needed, without the keys.

### Updating after changes in the Häfele app

If you add / rename / remove lights in the Häfele app later, export a new `.connect` and use **Settings → Devices & Services → Häfele Connect Mesh → ⋮ → Reconfigure**. The integration preserves the persisted mesh SEQ counter and IV Index, so your keys stay valid; it will only show you an added / removed / kept diff before applying.

## Supported Devices

✅ verified on hardware · 🧪 should work, going by real exports or the vendor's documentation · ⚠️ partly · ❌ not supported

| Device | Article no. | Status |
|---|---|---|
| Mesh Box, 1 channel, tunable white | | ✅ |
| Mesh Box, mono | | ✅ |
| Mesh Box, RGB | e.g. 850.00.959 | ✅ reported by a user |
| Mesh Box with several outputs, of the same or different kinds | 850.00.042, .043, .910, .920, .921 | ✅ 2 channels, reported by a user · 🧪 the rest; one light per output |
| Nimbus Q Four, Q Classic, Modul Q, ZEN, OneCable | 833.67.760–764, .773, .996 | 🧪 |
| Nimbus Lighting Pad Lounge | 833.67.256 | 🧪 both lights, if the export lists them |
| 2-channel interface (230 V relay) | 850.00.046 | 🧪 on/off, shown as a light |
| LEDVANCE SMART+ and JUNG HOME sockets | | 🧪 on/off, shown as a light |
| Remote Control (6 channels) | 850.00.040 | ✅ [events and modes](#häfele-remotes) |
| Remote Control Eco | 850.00.950 | 🧪 events, except its fourth scene button |
| Wall and furniture switches, battery interface, kinetic switches, motion sensors, gateway | 850.00.041, .047, .951–.954 | ❌ no entities (they keep working with your lights) |
| Electric locks, lifts, motors | | ❌ on purpose, see below |

The `.connect` export says what each device is: its Bluetooth Mesh models give the kind of light (tunable white, RGB, dimmable, on/off), and its type tells lights, relays and sockets from the rest. **Locks, lifts and motors also obey on/off, but they are never added**: as a light, "turn on all the lights" would open a door. An on/off device of a type the integration does not know is left out too. This goes for every output of a Mesh Box. The integration's diagnostics list the devices and outputs left out under `skipped`, with the reason; if yours should work, please open an issue with them.

RGB uses the standard BT Mesh **Light HSL** messages, with the same meaning of brightness and colour as the Häfele app. A user has confirmed that it works on Mesh Boxes; if yours does not behave, please open an issue.

A **Mesh Box with several outputs** is one device with a light for each output that is a light. The first one goes by the name of the box, and the others add the name the output has in the Häfele app. If the integration was set up before 0.6.0, run a **Reconfigure** with a new export to get the other outputs; the light you already have keeps its entity, name and history. If you later remove an output in the app, its light stays as unavailable after the Reconfigure: delete that entity by hand.

### Häfele remotes

Each Häfele remote in the `.connect` export becomes a device with one **event entity per position** (1–6), named after the group the position controls in the Häfele app. Every press in the table below fires an event, and the remote also gets **device triggers**, so in the automation editor you can pick *Device → your remote → "Position 1: ring up pressed"*.

| Control (remote v2) | Event type |
|---|---|
| Centre button, short / long press | `turn_on` / `turn_off` |
| Ring up / down, short press | `brightness_max` / `brightness_min` |
| Ring right / left | `color_temp_cold` / `color_temp_warm` |
| Buttons A / B / C (only where the app assigned a scene) | `scene_a` / `scene_b` / `scene_c` (with the scene number) |

Unless you change a position's mode (below), the remote keeps doing what the Häfele app configured. Controls that do nothing on your lights (for example colour temperature on dimmable-only strips, or A/B/C without a scene) are free to use in automations. Positions disabled in the app send nothing: their entities exist but never fire until you enable the position in the app (assign a group), export again and run **Reconfigure**. Device triggers work even if you disable a position's entity. If a remote disappears from the export (for example after re-pairing it in the app, which gives it a new identity), delete its old device from the device page.

#### Setting what a position does

Each position also gets a **mode** select (in the remote's device page, under *Configuration*):

| Mode | What the position does |
|---|---|
| **Häfele app** | What the app configured (only offered where the app linked the position). |
| **Home Assistant only** | Every control publishes to an address no light listens to (`0xFEFF`). Nothing reacts by itself; the presses still reach Home Assistant, so you decide in automations what each button does. |
| **Disabled** | The position sends nothing. |

The remote runs on batteries and sleeps between presses, so a change is **pending** (attribute `pending: true`, hourglass icon) until you press a button on the remote, on any position that is not disabled (a disabled position sends nothing, so Home Assistant can't tell the remote is awake). The remote stays awake a few seconds after the last press; Home Assistant sends the change in that time and keeps it pending, control by control, until the remote confirms it. If it is still pending, press again: several presses in a row keep the remote awake, so a whole position usually takes 3 to 6 presses. The last position that is not disabled can't be disabled from Home Assistant, or no press could ever reach the remote again. The remote's device key is needed for this: entries created before this feature need one **Reconfigure** with the export, after which the selects appear.

The Häfele app does not know about these changes: it keeps showing a position set to *Home Assistant only* as disabled, and editing the remote in the app may overwrite them. Set the mode again from Home Assistant if that happens.

The ring's left and right sides send the same message whether the app sets them to colour temperature or to colour (only the target group changes), so the *ring left* / *ring right* triggers fire in both modes. The event type is reported as `color_temp_warm` / `color_temp_cold` in either case.

After a press, the integration reads the state of the lights in the pressed position's group right away (about a second, plus 0.2 s per light), instead of waiting for the 15 s poll. These reads never overlap the regular poll. Holding the ring to dim fires no event yet, and Home Assistant shows the new level at the next poll.

Tests for this part run against the real Home Assistant package in `tests_ha/` (CI job `test-ha`).

A press that was recorded over the air and is sent again later is ignored, because its sequence number is old. The last number is kept in memory, so for each control this protection starts with its first press after Home Assistant starts. If you reset a remote and Home Assistant ignores it afterwards (there is a warning in the log), reload the integration.

## How it works

- `.connect` is parsed as Bluetooth Mesh CDB JSON with Häfele extensions (`tos_node`, `tos_devices`).
- Each light becomes a `light` entity inside an HA device keyed on MAC. The outputs of a Mesh Box share its device; each has its own mesh address, taken from `tos_devices`.
- The coordinator keeps **one** GATT connection open to a functional mesh proxy node and maintains a per-source BT Mesh sequence counter (and last-seen IV Index) persisted per config entry in `.storage/haefele_mesh_seq_<entry_id>` (entries created before 0.4.5 also keep the shared `.storage/haefele_mesh_seq` up to date, so downgrading stays safe). The counter is written in blocks of 256 (the stored value is a ceiling, always ahead of the last SEQ sent), so an unclean shutdown never rewinds it. Removing the integration moves those counters to `.storage/haefele_mesh_retired_src` (per network, by Network ID), so adding the same network again resumes above them instead of being ignored by the lights as a replay.
- The 24-bit SEQ counter is never allowed to wrap. When the active source address gets close to the end of its SEQ space, the integration switches to a fresh, never-used source address (skipping every node, the provisioner and previously used addresses, and preferring addresses outside the provisioning app's allocated unicast range so a future light can never take it; new entries start outside that range too) and logs a warning. The switch is persisted and survives restarts.
- Commands are built as BT Mesh Network PDUs (encrypted with AES-CCM, obfuscated with AES-ECB) and sent over the Mesh Proxy PDU bearer (spec § 6.6.2).
- An immediate reconnect is attempted whenever the BLE link drops; a 60 s heartbeat also verifies connectivity as a safety net.
- An open link is not taken as a working one. Only a light's reply to one of the integration's own state requests proves the link works both ways. A state a light publishes on its own (wall switch, Häfele app) or a remote press only proves the mesh is heard. If no light has replied for 90 s, the heartbeat asks up to three lights for their state, each in a different box. If none answers, the lights go unavailable, the link is dropped and the integration reconnects, trying the other proxies first. The lights come back as soon as one replies. Forced reconnects that keep failing are spaced out up to 15 minutes, and three within 30 minutes raise a persistent notification.
- Every 15 s the coordinator asks each light for the one status that carries all of its state (CTL, HSL, Lightness or On/Off, depending on the light), so changes made with the physical remote or the Häfele app are reflected in HA, brightness and colour included.
- Commands are not acknowledged by the mesh. 1.5 s after a command the light is asked for its state, and until then older states are not applied: an answer that was already on its way would undo the command on screen. One reading is enough, except for an RGB light that is still fading: it does not report where it is going, so it is asked again until it stops, for about 10 s at most.
- Turning a light on without giving a brightness sends a plain "on", like the centre button of the remote: the light goes back to the level it had, or to its default level if it has one set. Entries created before 0.5.4 need one **Reconfigure** for this; until then the last brightness Home Assistant saw is sent.
- Secure Network Beacons from the mesh are parsed live; the IV Index is auto-updated if the mesh advances it.

See [`custom_components/haefele_mesh/gatt.py`](custom_components/haefele_mesh/gatt.py) and [`mesh_crypto.py`](custom_components/haefele_mesh/mesh_crypto.py) for the mesh implementation, and [`connect_parser.py`](custom_components/haefele_mesh/connect_parser.py) for the import format.

## Troubleshooting

**The integration setup says "No light nodes found"**
Your `.connect` file only contains remotes/sensors, or the export is from a non-Häfele mesh. Re-export from the Häfele Connect app after provisioning at least one light.

**Lights stay "unavailable"**
HA can't reach any mesh proxy over BLE. Check:
1. `Settings → System → Hardware → Bluetooth` shows an active adapter or ESPHome proxy.
2. Move the HA host / proxy closer to one light (≤ 10 m line of sight is a good test).
3. At least one mains-powered light must have power: those lights are the mesh proxies. The Häfele app has no setting for this.
4. Look for `haefele_mesh` entries in `Settings → System → Logs`. Three messages narrow this down:
   - `Home Assistant has no Bluetooth transport that can open connections` — every Bluetooth source HA knows about is advertisement-only (typically a Shelly BLE gateway or a passive ESPHome proxy). Nothing else will work until you add a local adapter or an ESPHome proxy with `active: true`; the lights being visible in the gateway's scan makes no difference.
   - `No Häfele node advertising our mesh proxy is currently visible` — nothing on your network is broadcasting the Mesh Proxy service (UUID `0x1828`) with a Network ID matching your `.connect`. Likely root cause: every proxy-capable node is out of range or powered off.
   - `No Häfele node reachable as a mesh proxy` after one or more discovery hits — a node was found but never emitted a Secure Network Beacon within 5 s of a fresh GATT link, so it's not acting as a functional proxy. Try moving closer to another mains-powered light.

   The integration **does not depend on stored MAC addresses** to find the proxy: it discovers it live via BLE advertisements keyed on your Network ID, so a stale or non-MAC-shaped address in the `.connect` file is no longer a blocker.

**Lights go "unavailable" for a few seconds, with `is open but silent` in the log**
The link to the proxy stayed open but stopped carrying messages, so the integration dropped it and reconnected through another proxy. The log then shows `restored via ...`. That is the expected recovery. If it keeps happening, the *Lights not answering* notification appears and `link_health` in the diagnostics counts the forced reconnects. Lights without power (switched off at the wall) look the same from Home Assistant.

**No node advertises the proxy at all, although the lights are powered**
Häfele lights have been seen to stop advertising the Mesh Proxy service (for example after a Home Assistant restart) until their power is cycled. Cutting their power for about 10 s brings them back, and the integration then reconnects on its own.

**Changes made outside Home Assistant take a while to show up**
After a press on a Häfele remote the lights are read in about a second. Changes made with the ring held, a Häfele wall switch or the Häfele app show up at the next poll, up to ~15 s later. If Home Assistant never catches up, check HA logs for `State poll for ... failed` entries.

**Need to see what's really going on**
Download the integration's diagnostics from **Settings → Devices & Services → Häfele Connect Mesh → ⋮ → Download diagnostics**. The JSON includes:
- Coordinator state (active proxy, candidate order, per-node availability, current IV Index, SEQ snapshot)
- `link_health`: seconds since a light last replied, whether the link is under suspicion, forced reconnects (total, last 30 min, last one) and the current backoff
- Latest BLE advertising data for every provisioned node (RSSI, advertised service UUIDs, `advertises_mesh_proxy` flag, seconds since last seen)
- Full GATT service/characteristic tree of whichever node is currently acting as the mesh proxy (read from the cached bleak client — zero extra BLE traffic)

All network/app/device keys are redacted before export, so the file is safe to share in a bug report.

**Commands fail after a while**
BT Mesh requires monotonically increasing sequence numbers. The integration persists them (in blocks, always ahead of what it has sent), but if you restore an HA snapshot you may need to wait a few minutes for the network to accept new SEQ values (or re-provision).

## Development

```bash
# Tests with a stubbed Home Assistant
pip install -r requirements_test.txt
pytest -v tests/

# Tests against the real Home Assistant package (always in a separate run)
pip install homeassistant bleak-retry-connector pytest
pytest -v tests_ha/
```

CI runs `tests/` on Python 3.12, 3.13 and 3.14 and `tests_ha/` on 3.14, `ruff` and gitleaks, plus [HACS action](https://github.com/hacs/action) and [hassfest](https://developers.home-assistant.io/docs/creating_integration_manifest/#hassfest) on every push.

## Roadmap

### Shipped

- [x] **Brand logo/icon** (bundled in `custom_components/haefele_mesh/brand/`; served locally on HA 2026.3+ via the [Brands Proxy API](https://developers.home-assistant.io/blog/2026/02/24/brands-proxy-api))
- [x] **RGB light support** (standard Light HSL Set opcode `0x8277`; confirmed by a user on Mesh Boxes)
- [x] **Capability tiers** — tunable-white, dimmable, RGB, on-off-only, auto-detected from the `.connect` export
- [x] **One light per output** on Mesh Boxes with several outputs (0.6.0)
- [x] **Reconfigure flow** — re-import an updated `.connect` without losing mesh state (SEQ, IV Index)
- [x] **Downloadable diagnostics** with redacted keys (Settings → Devices & Services → ⋮ → Download diagnostics)
- [x] **Immediate auto-reconnect** on unsolicited BLE disconnect (no more 60 s heartbeat wait)
- [x] **Stuck-link watchdog** — a link that stays open but silent is detected and replaced through another proxy (0.5.1)
- [x] **Issue / PR templates + `CONTRIBUTING.md`**
- [x] **Secret-scanning infrastructure** (gitleaks pre-commit + CI, BT-Mesh-aware rules)

### Next up

- [ ] **Relays and sockets as switches** instead of lights
- [ ] **Exports made on an iPhone** — they bring an address that is not the Bluetooth MAC and may change
- [ ] **React at once to any control** (Häfele app, wall switches, sensors), not only to the remote
- [ ] **Häfele groups and scenes** as entities, and smooth transitions
- [ ] **Options flow** — tweak heartbeat interval, GATT timeouts, reconnect back-off, etc. without re-adding the integration
- [ ] **`haefele_mesh.scan_probe` service** — active BLE sonar from Developer Tools without needing the proxy to be connected
- [ ] **ESPHome Bluetooth Proxy (`active: true`) compatibility audit** — code should already work via `bleak` but wants a documented happy-path + README note

## Support the project

This integration is a hobby project, developed and tested on real hardware in my spare time. If it saves you a Häfele gateway or simply makes your kitchen lights smarter, you can buy me a coffee:

[![Donate with PayPal](https://img.shields.io/badge/Donate-PayPal-00457C.svg?logo=paypal)](https://paypal.me/harpik3d)

Donations are entirely optional. Bug reports, tested device models and pull requests help just as much.

## Acknowledgements

- [Bluetooth Mesh Profile 1.0](https://www.bluetooth.com/specifications/specs/mesh-profile-1-0-1/) — the spec that made this possible
- [`bleak`](https://github.com/hbldh/bleak) + [`bleak-retry-connector`](https://github.com/Bluetooth-Devices/bleak-retry-connector) — the BLE stack HA uses under the hood
- The Häfele firmware team for keeping the BT Mesh implementation standards-compliant

## License

MIT — see [LICENSE](LICENSE).

> Not affiliated with, endorsed by, or supported by Häfele. Use at your own risk.
