# Changelog

All notable changes to this integration are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.6.0] — 2026-12-26

### Added

- **Every output of a Mesh Box is a light.** Only the first one was added, so a
  box with two white channels showed a single light (#25). The outputs of a box
  are lights of one device: the first keeps its entity, name and history, and
  the others are named after the output in the Häfele app. Each has its own
  kind (white, tunable white, RGB) and groups. Locks, lifts and motors are left
  out on any output. **Run a Reconfigure with a new export** to get them.

### Changed

- The stuck-link check asks one light per box. A single box without power could
  have used up all its tries and passed for a stuck link.
- `skipped` in the diagnostics also lists the switches and sensors wired to a
  light, and the outputs that are not lights.
- The log no longer warns that RGB control is experimental.

### Documentation

- RGB and boxes with two channels are confirmed to work on real Mesh Boxes, by
  the author of #25.

## [0.5.4] — 2026-12-24

### Security

- **Locks, lifts and motors are no longer added as lights.** They obey on/off
  like a relay, so they became an on/off light, and "turn on all the lights"
  would have opened a door. An on/off device of a type the integration does
  not know is left out as well. If an existing entry has on/off lights, whose
  type earlier releases did not store, Home Assistant shows a notice asking
  for a **Reconfigure** with a new export.
- **Recorded remote presses are ignored.** A press captured over the air and
  sent again later was accepted as a new one, and ran the automations
  listening to it. Its sequence number is now checked against the last one
  heard from that control. The number is kept in memory: after a restart the
  first press of each control is taken as it comes. A warning in the log says
  so if a remote that was reset gets ignored; reloading the integration
  clears it.
- **The entry's unique ID gave away half of the network key.** It is now the
  Network ID, which every proxy advertises anyway. Existing entries are
  migrated; releases before this one still load them.

### Fixed

- **A light no longer goes back to its old state right after a command.** The
  answer to a state request sent before the command could arrive after it, and
  the light showed, for example, "on" for a whole poll cycle (15 s) after
  being turned off. States that arrive while a command is on its way or in the
  1.5 s after it are not applied; then the light is asked for its state, which
  also reveals a command that got lost. While a light is fading, the state
  shown is the one it is going to, or the level it has at that moment if
  somebody is holding the ring of a remote. RGB lights do not report where they
  are going, so after a command they are asked again until they stop, for
  about 10 s at most.
- **Turning a light on without a brightness goes back to the level it had**,
  instead of always 100 %. It sends a plain "on", like the centre button of
  the remote, so a light with a default level set goes to that one. If an
  automation or script counted on 100 %, set the brightness in it. Entries
  created by an earlier version do not know which of their devices take a
  plain "on" safely, so until a **Reconfigure** they send the last brightness
  Home Assistant saw.
- **Brightness and colour changed outside Home Assistant show up on dimmable
  and RGB lights.** They were only asked whether they were on.
- **Remote triggers keep working in Home Assistant 2027.8**, which removes the
  device lookup they used. Until then it logged a warning.
- **Gateways, wall and furniture switches and sensors no longer appear as
  lights that do nothing.** The diagnostics list what was left out, and why,
  under `skipped`.
- **A Mesh Box takes its kind of light from its first output**, the one it
  controls, and not from the richest of all its outputs.
- **Adding the same network twice says it is already configured** instead of
  "Unexpected error".
- **Lights that are no longer in the export can be deleted** from their device
  page, as remotes already could.
- **Diagnostics say which product each light is.** That field was always empty.

### Changed

- **Home Assistant 2024.11 is the minimum version.** It was already needed for
  *Reconfigure*.

### Documentation

- README: which Häfele devices work, by article number; how to export the
  network with the current app; a warning that the `.connect` file contains
  the keys of the network, also in the bug report form.
- The integration is now in the HACS default catalog. The README installs it
  by searching in HACS / the Marketplace instead of adding a custom
  repository, and the badge says "HACS Default".

## [0.5.3] — 2026-12-14

### Fixed

- **Removing and re-adding the integration no longer locks you out of your
  lights.** A new entry for the same network gets the same source address,
  but its SEQ counter started again at `0x800000`, below what the lamps had
  already accepted from that address, so they dropped every command as a
  replay. The SEQ counters of a removed entry are now kept per network (by
  Network ID, never the key) in `.storage/haefele_mesh_retired_src`, and a
  re-added network resumes above them. Its old per-entry SEQ file is deleted
  once they are kept. Reported in the HACS default-repository review.
  Entries removed with an earlier release left their SEQ file behind without
  saying which network it belonged to, so they are not covered by this fix.
- **Downloading diagnostics no longer changes the stored configuration.**
  The redaction wrote `**REDACTED**` into the node dictionaries of the config
  entry itself, so the device keys of the lights were saved that way the next
  time Home Assistant wrote its config entries. Redaction now works on a copy.
  Nothing uses those keys today; a Reconfigure with a fresh export restores
  them. Reported in the HACS default-repository review.

## [0.5.2] — 2026-12-08

### Changed

- **Manifest declares its category and connectivity** for the Home Assistant
  Marketplace: `categories: ["lighting.lighting_systems"]` and
  `connectivity: ["bluetooth"]`, so the integration can be found by what it is
  and by how it connects. Clears the HACS action warning about missing
  categories.
- **README:** the HACS badge and the installation steps are marked
  `ha-marketplace:exclude`, so the Marketplace page (which has its own install
  button) does not repeat them. GitHub shows the README unchanged.
- **Listed as "Häfele Connect Mesh Direct (Bluetooth)"** in HACS and the
  Marketplace (`hacs.json`), to tell it apart from the gateway/cloud-based
  Häfele integration. The integration's name inside Home Assistant is unchanged.
- **README:** a My Home Assistant button that opens this repository in HACS
  (before 2026.11) or the Marketplace (2026.11 and later).

## [0.5.1] — 2026-11-26

### Fixed

- **Stuck proxy link detected and replaced.** A Bluetooth link to the mesh
  proxy could stay open while no frame went through it: Home Assistant kept
  the lights available and "on", commands went nowhere, and only a reload
  helped. The heartbeat now checks that the link works, not just that it is
  open. Only a light's reply to one of our own state requests (the 15 s poll
  or a probe) counts as proof: frames from remotes, or a state a light
  publishes by itself after a wall switch or the Häfele app, show that the
  mesh is heard, not that it hears us. If no light has replied for 90 s, the
  heartbeat asks up to three lights for their state; if none replies, the
  link is dropped (even when the BLE stack never confirms the disconnect)
  and the integration reconnects, trying the other proxies first. The lights
  are unavailable from the moment the probe fails until a light replies
  again. Until a new link is up, every reconnect (also one started by a
  light command) tries the stuck proxy last. Forced reconnects that keep
  failing back off up to 15 minutes, and three of them within 30 minutes
  raise a persistent notification (the lights may simply be without power,
  which looks the same from Home Assistant).
- Unloading the integration while it connects no longer leaves a Bluetooth
  link (and its receive task) open, and a connect cancelled half-way never
  leaves a link that looks connected without having been set up.
- A late disconnect report from a link that was already replaced no longer
  resets the new link's proxy filter or starts a needless reconnect.
- Stored proxy candidates are now tried in their stored order (last working
  proxy first), as the reconnect logic already assumed.

### Added

- `link_health` in the diagnostics: seconds since a light last answered,
  forced reconnects (total, last 30 min, last one) and the current backoff.

## [0.5.0] — 2026-10-30

### Added

- **Häfele remotes in Home Assistant.** Each remote in the `.connect` export
  becomes a device with an event entity per position (named after the group
  it controls) and device triggers for the automation editor: centre button
  on/off, ring up/down (brightness max/min), ring right/left (colder/warmer)
  and buttons A/B/C where the app assigned a scene. The remote's
  retransmissions are de-duplicated by TID. Existing entries need a
  **Reconfigure** with a fresh export to pick up their remotes.
- **Remote positions configurable from Home Assistant.** A mode select per
  position: *Häfele app* (what the app configured), *Home Assistant only*
  (the position controls no light and only drives automations) or
  *Disabled*. The remote sleeps between presses, so a change is sent on the
  next press and stays pending until the remote confirms each control. Needs
  the remote's device key: existing entries need one Reconfigure.
- Bluetooth Mesh segmented messages: sending them, reassembling the ones
  addressed to us and acknowledging their segments, and Configuration
  messages encrypted with a node's device key.
- A remote press triggers an immediate state read of the lights in the
  pressed position's group, so Home Assistant reflects the change in about a
  second (plus 0.2 s per light) instead of up to 15 s. It never overlaps the
  regular poll, and presses during a read are queued, not dropped.
- Device triggers keep working when a position's entity is disabled. Every
  position gets an enabled entity, including positions disabled in the app
  (they simply never fire until you enable them there and re-import).
- A remote that is no longer in the export (for example re-paired in the
  app) can be deleted from its device page.
- English and Spanish names for the remote's entities, events and triggers
  (translated entity names need Home Assistant 2024.2 or newer).
- `tests_ha/`: tests of the event entity, device triggers and bus forwarder
  against the real Home Assistant package, run by a new `test-ha` CI job.

## [0.4.7] — 2026-10-30

### Fixed

- **Proxy filter messages were never accepted by the proxy.** Proxy
  Configuration messages were encrypted with the Network nonce instead of the
  Proxy nonce (Mesh Profile §3.8.5.4), so the proxy failed their NetMIC and
  dropped them silently, and no Proxy Filter Status was ever seen. Confirmed
  on hardware: with the Proxy nonce a Häfele proxy answers every one.
  Only our own SRC reached the filter (the proxy adds it automatically), so
  publications from the remote and the Häfele app never reached Home
  Assistant and state changes showed up only through the 15 s poll. Incoming
  Proxy Configuration messages are now decrypted with the Proxy nonce too.
- **The proxy now forwards all mesh traffic.** Häfele proxies keep at most
  4 addresses in their filter list (seen on hardware), too few for every
  group the remote publishes to. The filter is now set to an empty reject
  list, which forwards everything; if a proxy does not confirm that, an
  accept list is used as before, with our SRC first, then groups, then
  lamps. Address lists are sent in messages of at most 5 addresses: one "Add
  Addresses to Filter" message is a single 29-byte Network PDU. Waiting for
  that confirmation adds up to 2 s to a connect when the proxy stays silent.
  Diagnostics show the mode in use as `filter_mode` (`forward_all` or
  `accept_list`).
- **Secure Network Beacons are authenticated before their IV Index is used.**
  The Network ID and IV Index travel in clear, so anyone in BLE range could
  forge a beacon and move our IV Index, making the lights drop every frame we
  send. Beacons are now checked against the BeaconKey. Once a beacon has
  confirmed the IV Index it never moves backwards and moves forward by at
  most 42 (Mesh Profile §3.10.5; the 96 h / 192 h timing limits are not
  enforced). An IV Index that only comes from the `.connect` export, or from
  a store written by 0.4.6 or earlier, is not treated as known: the first
  authenticated beacon replaces it, up or down. The store records whether a
  beacon confirmed it.
- **IV Update procedure handled.** While a beacon announces an IV Update
  in progress, messages are still sent with the previous IV Index, as the
  spec requires; received messages are decrypted with the current or the
  previous IV Index according to their IVI bit. Before, the new IV Index was
  used for everything at once, so during an IV Update (at least 96 h) state
  reports from the lights could not be decrypted. An IV Update only starts on
  a beacon for the next IV Index, so a replayed old beacon cannot send us
  back to the previous one.
- **A failed setup is retried.** Errors during setup (Bluetooth, storage,
  first refresh) now raise `ConfigEntryNotReady`, so Home Assistant retries
  with backoff. Entry data whose keys are not 128-bit hex is rejected up
  front with `ConfigEntryError` and not retried. Whatever the coordinator had
  started (poll loop, proxy link) is stopped first so a retry never leaves a
  second one running; if the SEQ store could not be read, it is left
  untouched. No proxy in range is not an error: setup completes and the
  entities stay unavailable until a proxy connects.

### Added

- Diagnostics show the last Proxy Filter Status (`last_filter_status`),
  whether the IV Index was confirmed by a beacon (`iv_confirmed_by_beacon`)
  and whether an IV Update is in progress (`iv_update_in_progress`).
- PayPal donation link: a GitHub **Sponsor** button (`.github/FUNDING.yml`)
  and a badge plus "Support the project" section in the README. Docs only.

### Changed

- **Maintenance only, no runtime behaviour change.** CI now tests on
  Python 3.11, 3.13 and 3.14 (3.11 is the Python of the oldest HA in
  `hacs.json`, 2024.1; HA 2026.10 requires 3.14) instead of 3.11/3.12, and
  runs ruff. Tests use stubbed HA and the latest test dependencies, not each
  HA release's pinned versions. GitHub Actions moved to their Node 24 majors
  (`checkout` v7, `setup-python` v7, `gitleaks-action` v3). Test requirement
  floors raised past versions with known advisories
  (`cryptography>=50.0.1`, `pytest>=9.1`). pre-commit hooks updated
  (gitleaks 8.30.1, pre-commit-hooks 6.0.0, ruff 0.17.2) with the ruff rule
  set pinned in `ruff.toml` (target Python 3.11), and the code reformatted
  to it. Dependabot now proposes Actions and test-dependency updates weekly
  (except `cryptography`, which follows HA core).

## [0.4.6] — 2026-10-07

### Fixed

- **Our SRC now stays out of the provisioning app's address range.** The
  `.connect` import records every provisioner's `allocatedUnicastRange`,
  which the Häfele app uses for new nodes (`0x0001`-`0x1000` on a typical
  export). A later-provisioned light could otherwise be given our SRC.
  - *SRC rotation* prefers a free address outside all ranges, searching down
    from `0x7EFF`. `0x7F00`-`0x7FFF` is left for provisioner addresses.
  - *New config entries* start on such an address too, when the export
    shows the default `0x00C8` is inside a range.
  - *Existing entries* keep their current SRC (changing it on a running
    install has replay/filter implications). They leave the range at their
    next rotation, once a Reconfigure has recorded the ranges.
  - If nothing outside the ranges is free, or the ranges are unknown, the
    previous behaviour applies.
- **An active SRC that a node turns out to use is abandoned at startup.** If
  the last `.connect` import shows a node, element or the provisioner on our
  current SRC (e.g. the app gave `0x00C8` to a new light on an older entry),
  the integration logs an error and switches to a fresh SRC before
  connecting, instead of sharing the address with that node.
- **The app's own unicast address is now read correctly.**
  `tos_network.provisionerMeshAddress` is a hex string (e.g. `"7FF9"`), but it
  was parsed as decimal, which always failed. `provisioner_address` silently
  fell back to the high end of the first allocated range (`0x1000` on a
  typical export), so rotation never excluded the app's real address.
- An export whose `allocatedUnicastRange` is not a list no longer makes the
  import fail; the ranges are just skipped.
- **Uploading a `.connect` (setup or Reconfigure) no longer blocks the event
  loop.** HA's `process_uploaded_file` does blocking I/O (it deletes the upload
  directory on exit) and was entered on the event loop; it now runs entirely
  in the executor. HA logged this as "Detected blocking call to scandir".

## [0.4.5] — 2026-10-06

### Fixed

- **SEQ exhaustion no longer locks the integration out.** The 24-bit BT Mesh
  sequence counter used to wrap to 0 with `& 0xFFFFFF`; every lamp then
  treats our frames as replays and drops them silently (the same symptom as
  the 0.4.2 lockout). With the 15 s state polling a small network burns
  about 11.5k SEQ per light per day, so a counter seeded at `0x800000` ran
  out in well under a year. The coordinator now switches to a fresh,
  never-used source address once the active one crosses `0xF00000`,
  persists that choice, and adds the new address to the proxy filter on
  the live link. Candidates skip every node (with a 16-address margin per
  node), the provisioner, legacy SRCs and any SRC used before. The
  `.connect` import now also records the unicast range of every
  provisioned node, including the remotes and switches that get no entity,
  and rotation avoids those too; existing entries pick this up on the next
  Reconfigure. If no
  address is free it logs a single error and refuses to emit rather than
  wrapping.
- PDUs are built with the SRC captured before the SEQ is allocated, so a
  rotation can never produce a frame mixing SRC and SEQ from different
  address spaces.

### Changed

- **Half the SEQ burn from polling.** Each poll cycle now sends one Get per
  light instead of two: CTL Get for tunable-white lights (CTL Status already
  carries lightness, from which on/off is derived) and OnOff Get for the
  rest (their entities ignore CTL Status, so that Get was wasted). Resulting
  HA state is unchanged.
- **SEQ is persisted in blocks of 256** instead of on every frame, cutting
  `.storage` writes from tens of thousands per day to a few hundred (matters
  on SD-card installs). The stored value is a ceiling, always ahead of the
  last SEQ sent, so an unclean shutdown still never rewinds the counter. The
  IV Index is also saved on shutdown. Stores written by older releases are
  read as before.
- **SEQ is only handed out once it is safely on disk.** A failed write at
  the start of a block used to raise the in-memory ceiling anyway, so the
  next SEQs went out unpersisted and could be reused after a crash. Block
  saves and SRC rotation are now save-then-commit: on a failed write nothing
  changes, the frame isn't sent, and the next call retries. A failed rotation
  save keeps the old SRC (still far from exhaustion) and retries.
- **One SEQ store per config entry** (`haefele_mesh_seq_<entry_id>`). All
  entries used to share one file, so a second Häfele network could overwrite
  the first one's SEQ (and, with rotation, its active SRC). Entries created
  before this release migrate from the shared file once and keep mirroring to
  it, without the active SRC, so a downgrade resumes from a current SEQ. New
  entries never touch the shared file.
- The rotation filter update now runs as a tracked background task, cancelled
  on shutdown, instead of an unreferenced `asyncio.create_task`.
- Dropped `cryptography` from the manifest requirements. It ships with Home
  Assistant core, and hassfest now rejects custom integrations that list it.

## [0.4.4] — 2026-08-26

### Changed

- **Scanner-only Bluetooth gateways are now called out explicitly instead of
  failing as "no proxy visible"**
  ([#7](https://github.com/Harpik/haefele-connect-mesh-ha/issues/7)). Shelly
  BLE gateways, BTHome-style bridges and ESPHome proxies without
  `active: true` forward advertisements to Home Assistant but never open
  outbound GATT connections, so they can't carry the mesh proxy link. The
  connection path now checks whether HA has *any* connectable scanner before
  attempting discovery and, when it doesn't, logs a single explicit error
  naming that as the cause — the previous generic warning read like a range
  problem and sent users looking for a Häfele Proxy-feature setting that
  wasn't involved. The requirements and troubleshooting sections of the
  README now state the limitation up front.

## [0.4.3] — 2026-07-18

### Fixed

- **Light capabilities are now detected from the Bluetooth Mesh SIG server
  models a node advertises, not only from `tos_node.type`**
  ([#6](https://github.com/Harpik/haefele-connect-mesh-ha/pull/6)). The
  Häfele product-type string (e.g. `com.haefele.meshbox.esp.mw.1c`) can be
  too generic to describe what a node actually implements, so tunable-white
  distributors were mis-detected (the type exported without `tw`/`tunable`
  even though the node advertises Light CTL models). The `.connect` parser
  now resolves the capability from the advertised SIG models — Light HSL →
  `rgb`, Light CTL / CTL Temperature → `tunable_white`, Light Lightness →
  `dimmable`, Generic OnOff → `onoff` — and keeps the `tos_node.type` string
  match as a backward-compatible fallback for older exports.
  Remote/sensor/switch nodes are still filtered by an early guard before
  model detection, so they never produce spurious light entities.

## [0.4.2] — 2026-06-22

### Fixed

- **Commands silently dropped after a SEQ store reset (replay-cache
  lockout).** The mesh SRC override persisted by the config flow under
  `src_address_base` was read from the wrong key in the coordinator, so
  the SRC was always pinned to the shipped constant (`0x00C0`). When the
  persisted SEQ store (`.storage/haefele_mesh_seq`) was deleted, the SEQ
  counter for that SRC rewound *below* the replay-protection watermark
  the lamps had already cached, so every Set/Get we emitted looked like a
  replay and was discarded by the nodes (no Status replies, no
  actuation) while RX/decryption kept working perfectly. Fixed by:
  - bumping `SRC_ADDRESS_BASE` to a fresh `0x00C8` (empty replay list on
    every lamp -> accepted from the first frame);
  - reading the override from `src_address_base` (with a legacy
    `src_address` fallback) so the value is honoured for real;
  - a v1->v2 config-entry migration that rewrites any legacy/default SRC
    (`0x0060`/`0x0080`/`0x00C0`) to the current `SRC_ADDRESS_BASE`,
    leaving a genuinely custom SRC untouched.

## [0.4.1] — 2026-05-26

### Fixed

- **Proxy connection no longer depends on stored MAC addresses**
  ([#1](https://github.com/Harpik/haefele-connect-mesh-ha/issues/1)).
  The integration now locates the mesh proxy by scanning live BLE
  advertisements for the Mesh Proxy service UUID (`0x1828`) with a
  Service Data payload of `0x00 || NetworkID(8 bytes)` matching
  `k3(NetKey)` for your session — the standard BT Mesh discovery
  pattern. Stored candidate MACs (when valid) are still used as an
  ordering hint to keep reconnect stickiness, but stale or
  non-MAC-shaped identifiers in the `.connect` file no longer block
  recovery: any proxy-capable node on your network that's currently
  in BLE range is now reachable.

### Tests

- `tests/test_proxy_candidates.py` rewritten against the new
  discovery internals (`_discover_proxy_candidates` +
  `_try_connect_device`); adds coverage for the empty-discovery
  branch and for the "stored MAC stale, different proxy advertising"
  recovery case.
- `tests/test_proxy_discovery_recovery.py` adds an end-to-end-style
  test that drives the *real* `_discover_proxy_candidates` against a
  mocked HA bluetooth layer and asserts the MAC-stale → Network-ID
  recovery path: stale stored MAC is never probed, the advertising
  node is connected through, and the
  `Discovered N proxy candidate(s) on our network (0 matched stored
  MACs)` debug line is emitted.

### Docs

- README architecture and troubleshooting sections updated to
  describe Network-ID-based discovery and the two distinct
  log-message cases for unreachable mesh.

## [0.4.0] — 2026-04-27

Big quality-of-life release: more device types, recover automatically
from BLE drops, re-import your `.connect` without losing mesh state,
and a downloadable diagnostics bundle for bug reports.

### Added

- **Capability tiers — support for more Häfele models.** The parser
  now detects four light tiers from the `.connect` export and the
  light entity picks the matching BT Mesh opcodes automatically:
    - `tunable_white` → on/off + brightness + color temp (CTL) _[verified]_
    - `dimmable` → on/off + brightness (Light Lightness) _[plausible]_
    - `rgb` → on/off + brightness + hue/saturation via
      Light HSL Set Unack `0x8277` _[experimental, standard spec
      opcode; vendor-opcode-only fixtures not yet supported]_
    - `onoff` → on/off only (Generic OnOff) _[plausible]_
- **Reconfigure flow.** Integration three-dot menu → _Reconfigure_
  lets you re-import an updated `.connect` file after adding /
  renaming / removing lights in the Häfele app. Preserves the
  persisted BT Mesh SEQ counters and the live IV Index so the mesh
  keeps accepting our frames; shows an added / removed / kept diff
  before applying. Rejects a `.connect` with a different NetKey.
- **Downloadable diagnostics.** Settings → Devices & Services →
  Häfele Connect Mesh → ⋮ → Download diagnostics. Ships the
  coordinator state, per-node BLE visibility (RSSI, service
  UUIDs, last-seen, mesh proxy / mesh provisioning flags) and the
  full GATT service tree of the active proxy. All keys redacted
  via triple-layer scrubbing; safe to attach to a bug report.
- **Immediate auto-reconnect on unsolicited BLE disconnect.** The
  proxy relinks within ~3 s of a bluez drop instead of waiting up
  to 60 s for the next heartbeat. The heartbeat remains as the
  long-term safety net.
- **Issue / PR templates + `CONTRIBUTING.md`.** Structured bug
  report form that includes a `diagnostics.json` drop zone and
  sanity checkboxes for the two most common root causes. Dev-setup
  recipe for offline tests, security rules, and a concrete
  "add a new device type" walkthrough.

### Security

- **New secret-scanning infrastructure.** `.gitleaks.toml` with
  BT-Mesh-aware detectors (NetKey / AppKey / DevKey), pre-commit
  hook, and a CI workflow running on every push / PR plus a
  weekly full-history scan. Triggered by a real-key leak that
  was patched within ~80 min on 2026-04-27; history rewritten.
  Contributors: run `pre-commit install` after cloning.

### Tests

- `tests/test_mesh_session.py`: PDU build / decode round-trips
  for access and proxy-config frames, rejection of foreign
  NetKey / AppKey / IV Index, SEQ counter plumbing.
- `tests/test_proxy_candidates.py`: iteration order, winner
  promotion, empty list, already-connected short-circuit.
- `tests/test_connect_parser_models.py`: device-type detection
  for each capability tier plus remote-skip.
- `tests/test_models_capability.py`: `resolve_capability`
  parametric table (12 cases) + Light HSL Set opcode / payload
  framing (0x8277) + value masking.
- `tests/test_diagnostics.py`: `dump_active_gatt_tree` service
  tree extraction, disconnected / missing-services handling.

### Docs

- README: single-proxy architecture, Proxy-feature requirement,
  15 s polling, troubleshooting section (including diagnostics
  usage), capability-tier table.

### Breaking changes

- _None for end users._ SEQ / IV-Index storage layout unchanged,
  config-entry shape backward-compatible.

## [0.3.0]

Initial tagged release after the single-proxy refactor
(`MeshSession` + `MeshProxyConnection` + `HaefeleCoordinator`,
with the legacy per-node `MeshGattNode` removed).

[0.6.0]: https://github.com/Harpik/haefele-connect-mesh-ha/releases/tag/v0.6.0
[0.5.4]: https://github.com/Harpik/haefele-connect-mesh-ha/releases/tag/v0.5.4
[0.5.3]: https://github.com/Harpik/haefele-connect-mesh-ha/releases/tag/v0.5.3
[0.5.2]: https://github.com/Harpik/haefele-connect-mesh-ha/releases/tag/v0.5.2
[0.5.1]: https://github.com/Harpik/haefele-connect-mesh-ha/releases/tag/v0.5.1
[0.5.0]: https://github.com/Harpik/haefele-connect-mesh-ha/releases/tag/v0.5.0
[0.4.7]: https://github.com/Harpik/haefele-connect-mesh-ha/releases/tag/v0.4.7
[0.4.6]: https://github.com/Harpik/haefele-connect-mesh-ha/releases/tag/v0.4.6
[0.4.5]: https://github.com/Harpik/haefele-connect-mesh-ha/releases/tag/v0.4.5
[0.4.4]: https://github.com/Harpik/haefele-connect-mesh-ha/releases/tag/v0.4.4
[0.4.3]: https://github.com/Harpik/haefele-connect-mesh-ha/releases/tag/v0.4.3
[0.4.0]: https://github.com/Harpik/haefele-connect-mesh-ha/releases/tag/v0.4.0
[0.3.0]: https://github.com/Harpik/haefele-connect-mesh-ha/releases/tag/v0.3.0
