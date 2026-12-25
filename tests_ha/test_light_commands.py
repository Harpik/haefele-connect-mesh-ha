"""The light entity: what a command sends and which states are believed.

Runs against the real Home Assistant package (see conftest.py). The proxy
and the coordinator are fakes that record what they are asked.
"""

from __future__ import annotations

import asyncio
import struct

import pytest

pytest.importorskip("homeassistant.const")

from custom_components.haefele_mesh import light as light_mod
from custom_components.haefele_mesh.const import COMMAND_SETTLE
from custom_components.haefele_mesh.light import (
    OP_CTL_STATUS,
    OP_HSL_STATUS,
    OP_LEVEL_STATUS,
    OP_LIGHTNESS_STATUS,
    OP_ONOFF_STATUS,
    HaefeleLight,
)

UNICAST = 0x003A


class Proxy:
    def __init__(self):
        self.sent = []
        self.during = None  # called while a command is on its way
        self.error = None

    def _sender(name):
        async def send(self, dst, *args):
            assert dst == UNICAST
            if self.during is not None:
                self.during()
            if self.error is not None:
                raise self.error
            self.sent.append((name, *args))
        return send

    set_onoff = _sender("onoff")
    set_lightness = _sender("lightness")
    set_ctl = _sender("ctl")
    set_hsl = _sender("hsl")


class Coordinator:
    def __init__(self):
        self.proxy = Proxy()
        self.availability = {}
        self.read_backs = []

    def read_back(self, unicast):
        self.read_backs.append(unicast)

    def async_add_listener(self, *args):  # pragma: no cover - CoordinatorEntity API
        return lambda: None


class Clock:
    now = 5000.0

    def monotonic(self):
        return self.now


@pytest.fixture
def clock(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(light_mod, "time", clock)
    return clock


def make(device_type="tunable_white", imported_before_054=False):
    node = {
        "name": "Lamp", "mac": "AA:BB:CC:DD:EE:01", "unicast": UNICAST,
        "device_type": device_type, "type": "com.haefele.something",
    }
    if imported_before_054:
        del node["type"]
    entity = HaefeleLight(Coordinator(), node)
    entity.written = []
    entity.async_write_ha_state = lambda: entity.written.append(entity.is_on)
    return entity, entity.coordinator.proxy


def run(coro):
    return asyncio.run(coro)


def ctl(lightness, kelvin=3000):
    return struct.pack("<HH", lightness, kelvin)


# ---------------------------------------------------------------------------
# States that arrive around a command
# ---------------------------------------------------------------------------


def test_a_late_answer_does_not_undo_a_command(clock):
    """Seen at home: 0.4 s after "off" the light was "on" again for a whole
    poll cycle, because a Get sent before the command was answered after it."""
    entity, _proxy = make()
    run(entity.async_turn_on(brightness=255))
    clock.now += 60
    run(entity.async_turn_off())
    clock.now += 0.4
    entity._on_status(OP_CTL_STATUS, ctl(65535))
    assert entity.is_on is False
    # Once settled, the answer to the reading the coordinator does counts.
    clock.now += COMMAND_SETTLE
    entity._on_status(OP_CTL_STATUS, ctl(65535))
    assert entity.is_on is True


def test_a_state_that_arrives_while_the_command_is_sent_is_not_applied(clock):
    entity, proxy = make()
    entity._on_status(OP_CTL_STATUS, ctl(65535))
    proxy.during = lambda: entity._on_status(OP_CTL_STATUS, ctl(1000, 5000))
    run(entity.async_turn_on(brightness=128))
    assert (entity.is_on, entity.brightness, entity.color_temp_kelvin) == (True, 128, 3000)


def test_every_command_asks_for_a_reading(clock):
    entity, _proxy = make()
    run(entity.async_turn_on())
    run(entity.async_turn_on(brightness=10))
    run(entity.async_turn_off())
    assert entity.coordinator.read_backs == [UNICAST] * 3


def test_a_command_that_fails_does_not_mute_the_light(clock):
    entity, proxy = make()
    proxy.error = ConnectionError("No mesh proxy available")
    run(entity.async_turn_on(brightness=128))
    assert entity.is_on is False
    assert entity.coordinator.read_backs == []
    entity._on_status(OP_CTL_STATUS, ctl(65535))
    assert (entity.is_on, entity.brightness) == (True, 255)


# ---------------------------------------------------------------------------
# Turning on goes back to the previous brightness
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("device_type", ["tunable_white", "rgb", "dimmable", "onoff"])
def test_just_on_leaves_the_level_to_the_light(clock, device_type):
    entity, proxy = make(device_type)
    run(entity.async_turn_on())
    assert proxy.sent == [("onoff", True)]
    assert entity.is_on is True


@pytest.mark.parametrize(("device_type", "sent"), [
    ("tunable_white", ("lightness", 13107)),
    ("dimmable", ("lightness", 13107)),
    ("rgb", ("hsl", 13107, 0, 0)),
    ("onoff", ("onoff", True)),  # what it has always sent; there is a notice
])
def test_an_entry_imported_earlier_gets_no_plain_on(clock, device_type, sent):
    """Its kind of light may be that of the second output of a Mesh Box whose
    first one, the one we reach, is a lock: a level does nothing to a lock,
    but a plain "on" opens it."""
    entity, proxy = make(device_type, imported_before_054=True)
    entity._on_status(OP_LIGHTNESS_STATUS, struct.pack("<H", 13107))
    entity._on_status(OP_LIGHTNESS_STATUS, struct.pack("<H", 0))
    run(entity.async_turn_on())
    assert proxy.sent == [sent]
    assert entity.is_on is True


def test_off_and_on_again_keeps_showing_the_last_brightness(clock):
    entity, _proxy = make()
    run(entity.async_turn_on(brightness=77))
    run(entity.async_turn_off())
    clock.now += 60
    entity._on_status(OP_CTL_STATUS, ctl(0))  # the poll sees it off
    assert entity.is_on is False
    run(entity.async_turn_on())
    assert entity.brightness == 77


def test_a_new_colour_temperature_turns_on_at_the_last_brightness(clock):
    entity, proxy = make()
    run(entity.async_turn_on(brightness=51))
    clock.now += 60
    entity._on_status(OP_CTL_STATUS, ctl(0))
    run(entity.async_turn_on(color_temp_kelvin=4000))
    assert proxy.sent[-1] == ("ctl", 13107, 4000)


@pytest.mark.parametrize(("device_type", "kwargs", "sent"), [
    ("tunable_white", {"brightness": 255}, ("lightness", 65535)),
    ("tunable_white", {"brightness": 255, "color_temp_kelvin": 2700}, ("ctl", 65535, 2700)),
    ("dimmable", {"brightness": 51}, ("lightness", 13107)),
    ("rgb", {"brightness": 255, "hs_color": (0, 100)}, ("hsl", 65535, 0, 65535)),
    ("rgb", {"hs_color": (0, 100)}, ("hsl", 65535, 0, 65535)),
])
def test_a_given_level_or_colour_is_sent_as_such(clock, device_type, kwargs, sent):
    entity, proxy = make(device_type)
    run(entity.async_turn_on(**kwargs))
    assert proxy.sent == [sent]


@pytest.mark.parametrize(("device_type", "sent"), [
    ("tunable_white", ("lightness", 0)), ("rgb", ("lightness", 0)),
    ("dimmable", ("lightness", 0)), ("onoff", ("onoff", False)),
])
def test_off(clock, device_type, sent):
    entity, proxy = make(device_type)
    run(entity.async_turn_off())
    assert proxy.sent == [sent]


# ---------------------------------------------------------------------------
# Reading states
# ---------------------------------------------------------------------------


def test_brightness_changed_outside_reaches_a_dimmable_light(clock):
    entity, _proxy = make("dimmable")
    entity._on_status(OP_LIGHTNESS_STATUS, struct.pack("<H", 13107))
    assert (entity.is_on, entity.brightness) == (True, 51)


def test_colour_changed_outside_reaches_an_rgb_light(clock):
    entity, _proxy = make("rgb")
    entity._on_status(OP_HSL_STATUS, struct.pack("<HHH", 32768, 21845, 65535))
    assert (entity.is_on, entity.brightness) == (True, 128)
    assert entity.hs_color == pytest.approx((120, 100), abs=0.1)


@pytest.mark.parametrize(("device_type", "opcode", "fading_off", "fading_up"), [
    ("tunable_white", OP_CTL_STATUS,
     struct.pack("<HHHHB", 40000, 3000, 0, 3000, 0x05),
     struct.pack("<HHHHB", 300, 3000, 13107, 4000, 0x05)),
    ("dimmable", OP_LIGHTNESS_STATUS,
     struct.pack("<HHB", 40000, 0, 0x05), struct.pack("<HHB", 300, 13107, 0x05)),
    ("dimmable", OP_LEVEL_STATUS,
     struct.pack("<hhB", 7000, -32768, 0x05),
     struct.pack("<hhB", -32000, 13107 - 32768, 0x05)),
])
def test_while_fading_the_target_is_the_state(clock, device_type, opcode, fading_off, fading_up):
    entity, _proxy = make(device_type)
    entity._on_status(opcode, fading_up)
    assert (entity.is_on, entity.brightness) == (True, 51)
    if device_type == "tunable_white":
        assert entity.color_temp_kelvin == 4000
    entity._on_status(opcode, fading_off)
    assert (entity.is_on, entity.brightness) == (False, 51)


def test_on_off_status_while_fading(clock):
    entity, _proxy = make("onoff")
    entity._on_status(OP_ONOFF_STATUS, b"\x01")
    assert entity.is_on is True
    entity._on_status(OP_ONOFF_STATUS, b"\x01\x00\x05")
    assert entity.is_on is False


@pytest.mark.parametrize(("device_type", "opcode", "status"), [
    ("tunable_white", OP_CTL_STATUS, struct.pack("<HHHHB", 13107, 3000, 0, 3000, 0x3F)),
    ("dimmable", OP_LIGHTNESS_STATUS, struct.pack("<HHB", 13107, 0, 0x7F)),
    ("dimmable", OP_LEVEL_STATUS, struct.pack("<hhB", 13107 - 32768, -32768, 0x3F)),
    ("onoff", OP_ONOFF_STATUS, b"\x01\x00\x3f"),
])
def test_while_the_ring_is_held_the_present_state_counts(clock, device_type, opcode, status):
    """Seen at home: a lamp being dimmed by holding the ring of a remote
    answered with an unknown remaining time (00008c0a00008c0a3f)."""
    entity, _proxy = make(device_type)
    entity._on_status(opcode, status)
    assert entity.is_on is True
    if device_type != "onoff":
        assert entity.brightness == 51


@pytest.mark.parametrize("remaining", [0x46, 0x00])
def test_an_rgb_light_still_fading_after_a_command_is_asked_again(clock, remaining):
    """Its status does not say where it is going: a light just turned off would
    be on again, at the level it was passing through. A remaining time of 0
    means less than 0.1 s, not that it is over (seen at home on a CTL lamp)."""
    entity, _proxy = make("rgb")
    run(entity.async_turn_on(brightness=255))
    run(entity.async_turn_off())
    del entity.coordinator.read_backs[:]
    clock.now += COMMAND_SETTLE + 0.1
    entity._on_status(OP_HSL_STATUS, struct.pack("<HHHB", 45000, 0, 65535, remaining))
    assert (entity.is_on, entity.brightness) == (False, 255)
    assert entity.coordinator.read_backs == [UNICAST]
    # Once it stops, what it says counts, even if it is not what was asked.
    entity._on_status(OP_HSL_STATUS, struct.pack("<HHH", 13107, 0, 65535))
    assert (entity.is_on, entity.brightness) == (True, 51)
    assert entity.coordinator.read_backs == [UNICAST]


def test_a_colour_change_logs_no_warning(clock, caplog):
    entity, proxy = make("rgb")
    run(entity.async_turn_on(hs_color=(120, 100), brightness=255))
    assert [name for name, *_ in proxy.sent] == ["hsl"]
    assert caplog.records == []


def test_a_fade_nobody_asked_for_here_is_shown_as_it_goes(clock):
    """One started by a schedule of the Häfele app, for example."""
    entity, _proxy = make("rgb")
    entity._on_status(OP_HSL_STATUS, struct.pack("<HHHB", 45000, 0, 65535, 0x46))
    assert (entity.is_on, entity.brightness) == (True, 175)
    assert entity.coordinator.read_backs == []


def test_the_dimmest_level_is_not_shown_as_zero(clock):
    entity, _proxy = make("dimmable")
    entity._on_status(OP_LIGHTNESS_STATUS, struct.pack("<H", 1))
    assert (entity.is_on, entity.brightness) == (True, 1)


# ---------------------------------------------------------------------------
# Outputs of a Mesh Box
# ---------------------------------------------------------------------------


def test_the_outputs_of_a_box_are_lights_of_one_device():
    box = {"name": "Box", "mac": "AA:BB:CC:DD:EE:01", "device_type": "dimmable", "type": "x"}
    coordinator = Coordinator()
    first = HaefeleLight(coordinator, {**box, "unicast": 0x1D, "element": 0, "output": ""})
    second = HaefeleLight(coordinator, {
        **box, "unicast": 0x1F, "element": 2, "output": "Monochroom 2", "device_type": "rgb"})
    imported_before = HaefeleLight(coordinator, {**box, "unicast": 0x1D})

    # The one that was already there keeps its ID and goes by the box's name.
    assert first.unique_id == imported_before.unique_id == "aabbccddee01_light"
    assert first.name is imported_before.name is None
    assert (second.unique_id, second.name) == ("aabbccddee01_light_2", "Monochroom 2")
    assert first.device_info.identifiers == second.device_info.identifiers
    # The device says what its first output is, whichever is added last.
    assert first.device_info.model == "Connect Mesh Dimmable"
    assert second.device_info.model != "Connect Mesh RGB"
