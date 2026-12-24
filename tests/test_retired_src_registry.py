"""Removing and re-adding a network must not rewind its SEQ (HACS review #1).

A new entry from the same export gets the same SRC. Its SEQ store is per
entry, so without the retired-SRC registry it would start again at
SEQ_SEED_MIN, below what the lamps already accepted from that SRC, and
every frame would be dropped as a replay.
"""

from __future__ import annotations

import asyncio

import pytest

# isort: off
# Imported first: installs the HA stubs (Store, DataUpdateCoordinator).
from tests.test_coordinator_seq import NET_KEY_HEX, FakeProxy, FakeStore, _config
# isort: on

from custom_components.haefele_mesh import coordinator as coord_mod
from custom_components.haefele_mesh.const import (
    CONF_SEQ_STORE,
    SEQ_MAX,
    SEQ_ROTATE_THRESHOLD,
    SEQ_SEED_MIN,
    SEQ_STORE_PER_ENTRY,
)
from custom_components.haefele_mesh.coordinator import (
    STORE_KEY_ACTIVE_SRC,
    STORE_KEY_IV_INDEX,
    HaefeleCoordinator,
    async_retire_entry_seq,
)
from custom_components.haefele_mesh.mesh_crypto import network_id_hex

SEQ_KEY = coord_mod.SEQ_STORAGE_KEY
REGISTRY_KEY = coord_mod.SRC_REGISTRY_STORAGE_KEY
# Another (synthetic) network: the test key reversed, no new key literal.
OTHER_NET_KEY_HEX = NET_KEY_HEX[::-1]
SRC = 0x00C8
# Well above anything SEQ_SEED_MIN or the clock seed can give a new entry.
OLD_SEQ = SEQ_SEED_MIN + 0x200000


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    FakeStore.data = {}
    FakeStore.saves = {}
    FakeProxy.instances = []
    monkeypatch.setattr(coord_mod, "MeshProxyConnection", FakeProxy)
    monkeypatch.setattr(coord_mod, "STATE_POLL_PER_NODE_GAP", 0)


def _entry_data(**overrides):
    return _config(**{CONF_SEQ_STORE: SEQ_STORE_PER_ENTRY, **overrides})


def _first_seq(entry_id: str, **overrides) -> tuple[HaefeleCoordinator, int]:
    c = HaefeleCoordinator(object(), _entry_data(**overrides), entry_id=entry_id)

    async def run():
        await c.async_setup()
        seq = await c.next_seq(c._active_src)
        await c.async_shutdown()
        return seq

    return c, asyncio.run(run())


def _remove(entry_id: str, **overrides) -> None:
    asyncio.run(async_retire_entry_seq(object(), _entry_data(**overrides), entry_id))


def test_readded_network_resumes_above_the_removed_entry():
    FakeStore.data[f"{SEQ_KEY}_old"] = {str(SRC): OLD_SEQ, STORE_KEY_IV_INDEX: 1}
    _remove("old")
    c, seq = _first_seq("new")
    assert c._active_src == SRC
    assert seq > OLD_SEQ


def test_without_removal_hook_the_new_entry_would_rewind():
    """Guards the premise: the per-entry store alone does not carry over."""
    FakeStore.data[f"{SEQ_KEY}_old"] = {str(SRC): OLD_SEQ}
    _c, seq = _first_seq("new")
    assert seq <= OLD_SEQ


def test_other_networks_are_not_affected():
    FakeStore.data[f"{SEQ_KEY}_old"] = {str(SRC): OLD_SEQ}
    _remove("old")
    _c, seq = _first_seq("new", network_key=OTHER_NET_KEY_HEX)
    assert seq <= OLD_SEQ


def test_registry_holds_the_network_id_not_the_key():
    FakeStore.data[f"{SEQ_KEY}_old"] = {str(SRC): OLD_SEQ}
    _remove("old")
    networks = FakeStore.data[REGISTRY_KEY]["networks"]
    assert list(networks) == [network_id_hex(NET_KEY_HEX)]
    assert NET_KEY_HEX.lower() not in repr(FakeStore.data[REGISTRY_KEY]).lower()
    assert networks[network_id_hex(NET_KEY_HEX)] == {str(SRC): OLD_SEQ}


def test_metadata_keys_are_not_taken_for_src_counters():
    FakeStore.data[f"{SEQ_KEY}_old"] = {
        str(SRC): OLD_SEQ, STORE_KEY_IV_INDEX: 5, STORE_KEY_ACTIVE_SRC: 0x7EFF,
        # Not unicast addresses / not counters: never a rotation exclusion.
        "0": 9, "40000": 9, "301": -1,
    }
    _remove("old")
    stored = FakeStore.data[REGISTRY_KEY]["networks"][network_id_hex(NET_KEY_HEX)]
    assert stored == {str(SRC): OLD_SEQ}


def test_entry_file_is_removed_only_after_the_registry_is_saved(monkeypatch):
    FakeStore.data[f"{SEQ_KEY}_old"] = {str(SRC): OLD_SEQ}
    original = FakeStore.async_save

    async def failing_save(self, data):
        if self.key == REGISTRY_KEY:
            raise OSError("disk full")
        await original(self, data)

    monkeypatch.setattr(FakeStore, "async_save", failing_save)
    with pytest.raises(OSError):
        _remove("old")
    assert FakeStore.data[f"{SEQ_KEY}_old"] == {str(SRC): OLD_SEQ}

    monkeypatch.setattr(FakeStore, "async_save", original)
    _remove("old")
    assert f"{SEQ_KEY}_old" not in FakeStore.data


def test_repeated_removals_keep_the_highest_counter():
    FakeStore.data[f"{SEQ_KEY}_a"] = {str(SRC): OLD_SEQ}
    _remove("a")
    FakeStore.data[f"{SEQ_KEY}_b"] = {str(SRC): OLD_SEQ - 10, "300": 7}
    _remove("b")
    stored = FakeStore.data[REGISTRY_KEY]["networks"][network_id_hex(NET_KEY_HEX)]
    assert stored == {str(SRC): OLD_SEQ, "300": 7}


def test_second_cycle_carries_the_new_entrys_counter():
    """Remove, re-add, use, remove again: the third entry beats the second."""
    FakeStore.data[f"{SEQ_KEY}_a"] = {str(SRC): OLD_SEQ}
    _remove("a")
    _c, seq_b = _first_seq("b")
    _remove("b")
    _c, seq_c = _first_seq("c")
    assert seq_c > seq_b > OLD_SEQ


def test_legacy_entry_counters_come_from_the_shared_store():
    """Entries without the per-entry marker may only have the shared file."""
    FakeStore.data[SEQ_KEY] = {str(SRC): OLD_SEQ}
    asyncio.run(async_retire_entry_seq(object(), _config(), "legacy"))
    _c, seq = _first_seq("new")
    assert seq > OLD_SEQ


def test_rotation_never_picks_a_retired_src():
    """The old entry had rotated; the new one must not reuse that SRC."""
    FakeStore.data[f"{SEQ_KEY}_old"] = {
        str(SRC): SEQ_ROTATE_THRESHOLD + 5, str(0x7EFF): OLD_SEQ,
    }
    _remove("old")
    c, _seq = _first_seq("new", allocated_unicast_ranges=[[0x0001, 0x1000]])
    assert c._active_src not in (SRC, 0x7EFF)


def test_unreadable_registry_does_not_block_setup(monkeypatch):
    original = FakeStore.async_load

    async def failing_load(self):
        if self.key == REGISTRY_KEY:
            raise ValueError("corrupt JSON")
        return await original(self)

    monkeypatch.setattr(FakeStore, "async_load", failing_load)
    c, seq = _first_seq("new")
    assert c._seq_loaded
    assert seq >= SEQ_SEED_MIN


def test_nothing_to_keep_writes_nothing():
    _remove("never-started")
    assert REGISTRY_KEY not in FakeStore.data


def test_legacy_merge_never_lowers_the_entrys_own_counter():
    """The shared file can lag behind the entry's own (e.g. a failed mirror)."""
    FakeStore.data[f"{SEQ_KEY}_legacy"] = {str(SRC): OLD_SEQ}
    FakeStore.data[SEQ_KEY] = {str(SRC): OLD_SEQ - 1000, "300": 7}
    asyncio.run(async_retire_entry_seq(object(), _config(), "legacy"))
    stored = FakeStore.data[REGISTRY_KEY]["networks"][network_id_hex(NET_KEY_HEX)]
    assert stored == {str(SRC): OLD_SEQ, "300": 7}


def test_stored_counters_above_the_24_bit_range_are_clamped():
    FakeStore.data[f"{SEQ_KEY}_old"] = {str(SRC): SEQ_MAX + 50}
    _remove("old")
    stored = FakeStore.data[REGISTRY_KEY]["networks"][network_id_hex(NET_KEY_HEX)]
    assert stored == {str(SRC): SEQ_MAX}
