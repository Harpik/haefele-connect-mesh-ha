"""Tests for SRC choice on new entries and the config-flow upload path."""

from __future__ import annotations

import asyncio
import contextlib
import sys
import types
from pathlib import Path

import pytest

from custom_components.haefele_mesh.addressing import pick_initial_src
from custom_components.haefele_mesh.const import ROTATION_SEARCH_TOP, SRC_ADDRESS_BASE

# ---------------------------------------------------------------------------
# pick_initial_src
# ---------------------------------------------------------------------------


def test_initial_src_unchanged_without_ranges():
    assert pick_initial_src({"nodes": [], "provisioner_address": 0x7FF9}) == SRC_ADDRESS_BASE


def test_initial_src_kept_when_base_is_outside_every_range():
    parsed = {"allocated_unicast_ranges": [[0x2000, 0x2FFF]]}
    assert pick_initial_src(parsed) == SRC_ADDRESS_BASE


def test_initial_src_moves_out_of_the_app_range():
    parsed = {
        "allocated_unicast_ranges": [[0x0001, 0x1000]],
        "provisioner_address": 0x7FF9,
        "reserved_unicasts": [{"unicast": 0x0017, "elements": 24}],
    }
    assert pick_initial_src(parsed) == ROTATION_SEARCH_TOP


def test_initial_src_skips_known_addresses_outside_ranges():
    parsed = {
        "allocated_unicast_ranges": [[0x0001, 0x1000]],
        "reserved_unicasts": [{"unicast": ROTATION_SEARCH_TOP - 1, "elements": 2}],
    }
    # 0x7EFE..0x7EFF is a node -> next free one below
    assert pick_initial_src(parsed) == ROTATION_SEARCH_TOP - 2


def test_initial_src_ignores_malformed_ranges():
    parsed = {"allocated_unicast_ranges": [["0001", "1000"], [5], None, "x"]}
    assert pick_initial_src(parsed) == SRC_ADDRESS_BASE


def test_initial_src_never_lands_on_a_legacy_src():
    from custom_components.haefele_mesh.const import LEGACY_SRC_ADDRESSES
    top = max(LEGACY_SRC_ADDRESSES)
    # everything above the highest legacy SRC is inside a range
    parsed = {"allocated_unicast_ranges": [[top + 1, 0x7FFF], [1, top - 1]]}
    assert pick_initial_src(parsed) != top
    assert pick_initial_src(parsed) not in LEGACY_SRC_ADDRESSES


def test_initial_src_moves_when_base_is_a_node_even_outside_ranges():
    parsed = {
        "allocated_unicast_ranges": [[0x2000, 0x2FFF]],
        "reserved_unicasts": [{"unicast": SRC_ADDRESS_BASE, "elements": 1}],
    }
    assert pick_initial_src(parsed) == ROTATION_SEARCH_TOP


def test_initial_src_skips_the_provisioner_address():
    parsed = {
        "allocated_unicast_ranges": [[0x0001, 0x1000]],
        "provisioner_address": ROTATION_SEARCH_TOP,
    }
    assert pick_initial_src(parsed) == ROTATION_SEARCH_TOP - 1


def test_out_of_bounds_ranges_are_dropped():
    from custom_components.haefele_mesh.addressing import valid_ranges
    assert valid_ranges([[0, 5], [5, 0x8000], [9, 3], [1, 2]]) == [(1, 2)]


# ---------------------------------------------------------------------------
# config_flow: the upload must be processed entirely in the executor
# ---------------------------------------------------------------------------


def _stub(name, **attrs):
    mod = sys.modules.get(name) or types.ModuleType(name)
    for k, v in attrs.items():
        if not hasattr(mod, k):
            setattr(mod, k, v)
    sys.modules[name] = mod
    return mod


class _ConfigFlow:
    def __init_subclass__(cls, **kwargs):  # swallow domain=...
        super().__init_subclass__()


_stub("voluptuous", Schema=lambda *a, **k: None, Optional=lambda *a, **k: a[0])
_stub("homeassistant.config_entries", ConfigFlow=_ConfigFlow, ConfigEntry=object)
sys.modules["homeassistant.config_entries"].ConfigFlow = getattr(
    sys.modules["homeassistant.config_entries"], "ConfigFlow", _ConfigFlow,
)
_stub("homeassistant.data_entry_flow", FlowResult=dict)
_stub("homeassistant.helpers")
_stub("homeassistant.helpers.selector")
_upload = _stub("homeassistant.components.file_upload")
sys.modules["homeassistant"].config_entries = sys.modules["homeassistant.config_entries"]
sys.modules["homeassistant.components"].file_upload = _upload
sys.modules["homeassistant.helpers"].selector = sys.modules["homeassistant.helpers.selector"]

from custom_components.haefele_mesh import config_flow as cf


class _Hass:
    def __init__(self):
        self.in_executor = False

    async def async_add_executor_job(self, func, *args):
        self.in_executor = True
        try:
            return func(*args)
        finally:
            self.in_executor = False


def test_uploaded_file_is_processed_in_the_executor(tmp_path, monkeypatch):
    hass = _Hass()
    upload = tmp_path / "upload.connect"
    upload.write_text("{}", encoding="utf-8")
    seen = {}

    @contextlib.contextmanager
    def process_uploaded_file(h, file_id):
        seen["enter"] = hass.in_executor
        yield Path(upload)
        seen["exit"] = hass.in_executor  # rmtree happens here in real HA

    monkeypatch.setattr(cf.file_upload, "process_uploaded_file", process_uploaded_file, raising=False)
    flow = cf.HaefeleConfigFlow.__new__(cf.HaefeleConfigFlow)
    flow.hass = hass
    errors: dict[str, str] = {}
    content = asyncio.run(flow._read_input({cf._FIELD_FILE: "abc"}, errors))
    assert content == "{}"
    assert errors == {}
    assert seen == {"enter": True, "exit": True}


def test_new_entry_is_created_with_the_picked_src():
    flow = cf.HaefeleConfigFlow.__new__(cf.HaefeleConfigFlow)
    flow._parsed_config = {
        "nodes": [],
        "allocated_unicast_ranges": [[0x0001, 0x1000]],
        "provisioner_address": 0x7FF9,
    }
    flow.async_create_entry = lambda **kw: kw
    result = asyncio.run(flow.async_step_confirm({}))
    assert result["data"]["src_address_base"] == ROTATION_SEARCH_TOP


# ---------------------------------------------------------------------------
# config_flow: identity of the entry
# ---------------------------------------------------------------------------

NET_KEY_HEX = "00112233445566778899aabbccddeeff"
FIXTURE = Path(__file__).parent / "fixtures" / "minimal.connect.json"


class _Abort(Exception):
    """Stand-in for Home Assistant's AbortFlow, an exception like any other."""


def _user_flow(configured_keys=(), configured_ids=()):
    flow = cf.HaefeleConfigFlow.__new__(cf.HaefeleConfigFlow)
    flow.hass = _Hass()
    flow._parsed_config = None

    def abort_entries_match(match):
        if match["network_key"] in configured_keys:
            raise _Abort("already_configured")

    async def set_unique_id(unique_id):
        flow.unique_id_set = unique_id

    def abort_if_configured():
        if flow.unique_id_set in configured_ids:
            raise _Abort("already_configured")

    flow._async_abort_entries_match = abort_entries_match
    flow.async_set_unique_id = set_unique_id
    flow._abort_if_unique_id_configured = abort_if_configured
    flow.async_show_form = lambda **kw: kw
    return flow


def _submit(flow):
    text = FIXTURE.read_text(encoding="utf-8")
    return asyncio.run(flow.async_step_user({cf._FIELD_TEXT: text}))


def test_the_unique_id_gives_nothing_of_the_key_away():
    flow = _user_flow()
    assert _submit(flow)["step_id"] == "confirm"
    assert len(flow.unique_id_set) == 16
    assert flow.unique_id_set not in NET_KEY_HEX


def test_adding_the_same_network_twice_aborts_instead_of_showing_an_error():
    from custom_components.haefele_mesh.mesh_crypto import network_id_hex

    for flow in (
        _user_flow(configured_ids=[network_id_hex(NET_KEY_HEX)]),
        # An entry that still has the old unique ID (e.g. disabled).
        _user_flow(configured_keys=[NET_KEY_HEX]),
    ):
        with pytest.raises(_Abort):
            _submit(flow)


# ---------------------------------------------------------------------------
# config_flow: what a Reconfigure says will change
# ---------------------------------------------------------------------------


def _reconfigure_summary(old, new):
    flow = cf.HaefeleConfigFlow.__new__(cf.HaefeleConfigFlow)
    flow._reconfigure_entry = types.SimpleNamespace(data={"nodes": old})
    flow._parsed_config = {"nodes": new}
    flow.async_show_form = lambda **kw: kw["description_placeholders"]
    shown = asyncio.run(flow.async_step_reconfigure_confirm())
    return [shown[k] for k in (
        "kept_count", "added_count", "added_list", "removed_count", "removed_list")]


def test_a_reconfigure_lists_the_outputs_of_a_box_one_by_one():
    box = {"name": "Box", "mac": "AA:BB:CC:DD:EE:01"}
    first = {**box, "unicast": 0x1D, "element": 0, "output": ""}
    second = {**box, "unicast": 0x1F, "element": 2, "output": "Monochroom 2"}
    imported_before = {**box, "unicast": 0x1D}  # up to 0.5.4: no "element"
    assert _reconfigure_summary([imported_before], [first, second]) == [
        "1", "1", "Box Monochroom 2", "0", "—"]
    assert _reconfigure_summary([first, second], [first]) == [
        "1", "0", "—", "1", "Box Monochroom 2"]


def test_the_confirmation_of_a_new_entry_names_every_output():
    flow = cf.HaefeleConfigFlow.__new__(cf.HaefeleConfigFlow)
    flow._parsed_config = {"nodes": [
        {"name": "Box", "output": ""}, {"name": "Box", "output": "Shelf"}]}
    flow.async_show_form = lambda **kw: kw["description_placeholders"]
    shown = asyncio.run(flow.async_step_confirm())
    assert (shown["node_count"], shown["node_names"]) == ("2", "Box, Box Shelf")
