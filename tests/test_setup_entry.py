"""async_setup_entry: failures raise ConfigEntryNotReady and leave nothing running.

Also entry migration and the notice for entries that may hold a lock.
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
import types
from pathlib import Path

import pytest

# The loaded __init__.py resolves its relative imports through an explicit
# __package__, which differs from its spec parent by design.
pytestmark = pytest.mark.filterwarnings("ignore:__package__ != __spec__.parent:DeprecationWarning")

INIT_PATH = (
    Path(__file__).resolve().parent.parent
    / "custom_components" / "haefele_mesh" / "__init__.py"
)


class _ConfigEntryNotReady(Exception):
    pass


class _ConfigEntryError(Exception):
    pass


class _FakeCoordinator:
    instances: list[_FakeCoordinator] = []
    fail_setup: Exception | None = None
    fail_refresh: Exception | None = None

    def __init__(self, hass, data, entry_id):
        self.shutdown_calls = 0
        self.remotes_cfg = []
        self.remote_listeners = []
        _FakeCoordinator.instances.append(self)

    def register_remote_listener(self, callback):
        self.remote_listeners.append(callback)
        return lambda: self.remote_listeners.remove(callback)

    async def async_setup(self):
        if _FakeCoordinator.fail_setup is not None:
            raise _FakeCoordinator.fail_setup

    async def async_config_entry_first_refresh(self):
        if _FakeCoordinator.fail_refresh is not None:
            raise _FakeCoordinator.fail_refresh

    async def async_shutdown(self):
        self.shutdown_calls += 1


_retire_calls: list[tuple[object, str]] = []
_retire_error: list[Exception] = []
# Open Repairs issues: {issue_id: arguments}
_issues: dict[str, dict] = {}


async def _fake_retire(hass, data, entry_id):
    _retire_calls.append((data, entry_id))
    if _retire_error:
        raise _retire_error[0]


@pytest.fixture
def integration(monkeypatch):
    """Load the integration's __init__.py against stubbed HA modules.

    The fake coordinator module is only in sys.modules while this test runs,
    so it never shadows the real one for other test files.
    """
    exc = types.ModuleType("homeassistant.exceptions")
    exc.ConfigEntryNotReady = _ConfigEntryNotReady
    exc.ConfigEntryError = _ConfigEntryError
    monkeypatch.setitem(sys.modules, "homeassistant.exceptions", exc)
    if "homeassistant.config_entries" not in sys.modules:
        ce = types.ModuleType("homeassistant.config_entries")
        ce.ConfigEntry = object
        monkeypatch.setitem(sys.modules, "homeassistant.config_entries", ce)
    for helper in ("homeassistant.helpers", "homeassistant.helpers.device_registry"):
        if helper not in sys.modules:
            monkeypatch.setitem(sys.modules, helper, types.ModuleType(helper))
    ir = types.ModuleType("homeassistant.helpers.issue_registry")
    ir.IssueSeverity = types.SimpleNamespace(WARNING="warning")
    ir.async_create_issue = lambda hass, domain, issue_id, **kw: _issues.update({issue_id: kw})
    ir.async_delete_issue = lambda hass, domain, issue_id: _issues.pop(issue_id, None)
    monkeypatch.setitem(sys.modules, "homeassistant.helpers.issue_registry", ir)
    coord = types.ModuleType("custom_components.haefele_mesh.coordinator")
    coord.HaefeleCoordinator = _FakeCoordinator
    coord.async_retire_entry_seq = _fake_retire
    coord.light_device_identifier = lambda node: ("haefele_mesh", node["mac"])
    monkeypatch.setitem(sys.modules, "custom_components.haefele_mesh.coordinator", coord)

    name = "custom_components.haefele_mesh._setup_entry_under_test"
    spec = importlib.util.spec_from_file_location(name, INIT_PATH)
    module = importlib.util.module_from_spec(spec)
    module.__package__ = "custom_components.haefele_mesh"
    spec.loader.exec_module(module)

    _FakeCoordinator.instances = []
    _FakeCoordinator.fail_setup = None
    _FakeCoordinator.fail_refresh = None
    _retire_calls.clear()
    _retire_error.clear()
    _issues.clear()
    return module


VALID_DATA = {
    "network_key": "00112233445566778899AABBCCDDEEFF",
    "app_key": "FFEEDDCCBBAA99887766554433221100",
    "nodes": [],
}


def _hass_and_entry(data: dict | None = None):
    forwarded: list[object] = []

    async def _forward(entry, platforms):
        forwarded.append((entry, tuple(platforms)))

    hass = types.SimpleNamespace(
        data={},
        config_entries=types.SimpleNamespace(async_forward_entry_setups=_forward),
    )
    unloads: list = []
    entry = types.SimpleNamespace(
        entry_id="abc", data=VALID_DATA if data is None else data,
        async_on_unload=unloads.append, unloads=unloads,
    )
    return hass, entry, forwarded


def test_setup_failure_raises_not_ready_and_shuts_down(integration):
    _FakeCoordinator.fail_setup = OSError("adapter busy")
    hass, entry, forwarded = _hass_and_entry()
    with pytest.raises(_ConfigEntryNotReady, match="adapter busy"):
        asyncio.run(integration.async_setup_entry(hass, entry))
    (coordinator,) = _FakeCoordinator.instances
    assert coordinator.shutdown_calls == 1
    assert hass.data.get(integration.DOMAIN, {}) == {}
    assert forwarded == []


def test_first_refresh_failure_shuts_down_and_reraises(integration):
    _FakeCoordinator.fail_refresh = _ConfigEntryNotReady("no data")
    hass, entry, forwarded = _hass_and_entry()
    with pytest.raises(_ConfigEntryNotReady, match="no data"):
        asyncio.run(integration.async_setup_entry(hass, entry))
    (coordinator,) = _FakeCoordinator.instances
    assert coordinator.shutdown_calls == 1
    assert hass.data.get(integration.DOMAIN, {}) == {}
    assert forwarded == []


def test_successful_setup_registers_and_forwards(integration):
    hass, entry, forwarded = _hass_and_entry()
    assert asyncio.run(integration.async_setup_entry(hass, entry)) is True
    (coordinator,) = _FakeCoordinator.instances
    assert coordinator.shutdown_calls == 0
    assert hass.data[integration.DOMAIN]["abc"] is coordinator
    assert forwarded == [(entry, ("light", "event", "select"))]
    # Remote presses are forwarded to the bus for device triggers, and the
    # listener is removed when the entry unloads.
    assert len(coordinator.remote_listeners) == 1
    (unsub,) = entry.unloads
    unsub()
    assert coordinator.remote_listeners == []


@pytest.mark.parametrize(
    ("override", "match"),
    [
        ({"network_key": "not hex at all"}, "network_key"),
        ({"app_key": "0011"}, "app_key"),  # valid hex, wrong length
        ({"app_key": None}, "app_key"),
        ({"nodes": "x"}, "nodes"),
    ],
)
def test_invalid_entry_data_is_a_permanent_error(integration, override, match):
    hass, entry, forwarded = _hass_and_entry({**VALID_DATA, **override})
    with pytest.raises(_ConfigEntryError, match=match):
        asyncio.run(integration.async_setup_entry(hass, entry))
    assert _FakeCoordinator.instances == []  # nothing was started
    assert forwarded == []


def test_keys_with_spaces_are_accepted_like_bytes_fromhex_does(integration):
    data = {**VALID_DATA, "network_key": "00112233 44556677 8899AABB CCDDEEFF"}
    hass, entry, _forwarded = _hass_and_entry(data)
    assert asyncio.run(integration.async_setup_entry(hass, entry)) is True


def test_value_error_at_runtime_is_retried_not_permanent(integration):
    # e.g. raised from inside the Bluetooth stack while connecting
    _FakeCoordinator.fail_setup = ValueError("bad advertisement")
    hass, entry, _forwarded = _hass_and_entry()
    with pytest.raises(_ConfigEntryNotReady, match="bad advertisement"):
        asyncio.run(integration.async_setup_entry(hass, entry))
    assert _FakeCoordinator.instances[0].shutdown_calls == 1


def test_config_entry_error_from_coordinator_is_not_downgraded(integration):
    _FakeCoordinator.fail_refresh = _ConfigEntryError("auth failed")
    hass, entry, _forwarded = _hass_and_entry()
    with pytest.raises(_ConfigEntryError, match="auth failed"):
        asyncio.run(integration.async_setup_entry(hass, entry))
    assert _FakeCoordinator.instances[0].shutdown_calls == 1


def test_removing_the_entry_keeps_its_seq_counters(integration):
    hass, entry, _forwarded = _hass_and_entry()
    asyncio.run(integration.async_remove_entry(hass, entry))
    assert _retire_calls == [(entry.data, "abc")]


def test_a_failure_keeping_the_counters_does_not_block_the_removal(integration, caplog):
    _retire_error.append(OSError("disk full"))
    hass, entry, _forwarded = _hass_and_entry()
    asyncio.run(integration.async_remove_entry(hass, entry))  # no raise
    assert "Could not keep the SEQ counters" in caplog.text


# ---------------------------------------------------------------------------
# Entries imported before 0.5.4: an on/off "light" may be a lock
# ---------------------------------------------------------------------------

def _entry_with(*nodes):
    return _hass_and_entry({**VALID_DATA, "nodes": list(nodes)})


@pytest.mark.parametrize("device_type", ["onoff", "unknown"])
def test_an_old_on_off_light_asks_for_a_reconfigure(integration, device_type):
    lamp = {"name": "Lamp", "device_type": "tunable_white"}
    hass, entry, _forwarded = _entry_with(lamp, {"name": "Box", "device_type": device_type})
    assert asyncio.run(integration.async_setup_entry(hass, entry)) is True
    ((issue_id, issue),) = _issues.items()
    assert issue_id == "on_off_devices_abc"
    assert issue["translation_key"] == "on_off_devices"
    assert issue["translation_placeholders"] == {"names": "Box"}
    assert issue["is_fixable"] is False


def test_the_notice_goes_away_after_the_reconfigure(integration):
    _issues["on_off_devices_abc"] = {}
    relay = {"name": "Relay", "device_type": "onoff", "type": "com.haefele.socket"}
    hass, entry, _forwarded = _entry_with(relay)
    assert asyncio.run(integration.async_setup_entry(hass, entry)) is True
    assert _issues == {}


def test_no_notice_for_old_entries_with_real_lights_only(integration):
    hass, entry, _forwarded = _entry_with({"name": "Lamp", "device_type": "dimmable"})
    assert asyncio.run(integration.async_setup_entry(hass, entry)) is True
    assert _issues == {}


def test_removing_the_entry_removes_its_notice(integration):
    _issues["on_off_devices_abc"] = {}
    hass, entry, _forwarded = _hass_and_entry()
    asyncio.run(integration.async_remove_entry(hass, entry))
    assert _issues == {}


def test_the_notice_has_its_texts():
    folder = INIT_PATH.parent
    for name in ("strings.json", "translations/en.json", "translations/es.json"):
        issue = json.loads((folder / name).read_text(encoding="utf-8"))["issues"]["on_off_devices"]
        assert issue["title"]
        assert "{names}" in issue["description"]


# ---------------------------------------------------------------------------
# Migration
# ---------------------------------------------------------------------------

def _migrate(integration, **attrs):
    updates = []

    def async_update_entry(entry, **changes):
        updates.append(changes)
        for key, value in changes.items():
            setattr(entry, key, value)

    hass = types.SimpleNamespace(
        config_entries=types.SimpleNamespace(async_update_entry=async_update_entry),
    )
    entry = types.SimpleNamespace(**{
        "version": 2, "minor_version": 1, "data": VALID_DATA,
        "unique_id": VALID_DATA["network_key"][:16].lower(), **attrs,
    })
    return asyncio.run(integration.async_migrate_entry(hass, entry)), entry, updates


def test_the_entry_no_longer_uses_half_the_netkey_as_its_id(integration):
    from custom_components.haefele_mesh.mesh_crypto import network_id_hex

    ok, entry, _updates = _migrate(integration)
    assert ok is True
    # Same major version: releases before 0.5.4 still load the entry.
    assert (entry.version, entry.minor_version) == (2, 2)
    assert entry.unique_id == network_id_hex(VALID_DATA["network_key"])
    assert entry.unique_id not in VALID_DATA["network_key"].lower()
    assert entry.data is VALID_DATA


def test_a_version_1_entry_goes_through_both_steps(integration):
    data = {**VALID_DATA, "src_address_base": 0x0060}
    ok, entry, _updates = _migrate(integration, version=1, data=data)
    assert ok is True
    assert (entry.version, entry.minor_version) == (2, 2)
    assert entry.data["src_address_base"] == 0x00C8
    assert entry.unique_id != VALID_DATA["network_key"][:16].lower()


def test_an_unusable_key_does_not_stop_the_migration(integration):
    ok, entry, _updates = _migrate(integration, data={"network_key": "zz"}, unique_id="old")
    assert (ok, entry.unique_id, entry.minor_version) == (True, "old", 2)


def test_an_entry_from_a_newer_major_version_is_refused_untouched(integration):
    ok, _entry, updates = _migrate(integration, version=3)
    assert (ok, updates) == (False, [])
