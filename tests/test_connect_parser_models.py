"""Tests for connect_parser device_type detection."""
from __future__ import annotations

import json

import pytest

from connect_parser import (
    MODEL_GENERIC_ONOFF_SERVER,
    MODEL_LIGHT_CTL_SERVER,
    MODEL_LIGHT_CTL_TEMPERATURE_SERVER,
    MODEL_LIGHT_HSL_SERVER,
    MODEL_LIGHT_LIGHTNESS_SERVER,
    detect_device_type_from_models,
    light_key,
    light_label,
    parse_connect_file,
)

_NETKEY = "0" * 32
_APPKEY = "1" * 32


def _mk_connect(nodes: list[dict]) -> str:
    """Build a minimal .connect payload with the given per-node overrides."""
    node_entries = []
    for i, n in enumerate(nodes, start=1):
        node_entries.append({
            "UUID": f"uuid-{i}",
            "unicastAddress": f"{0x0010 + i:04X}",
            "deviceKey": "a" * 32,
            "tos_node": {
                "type": n.get("type", "com.haefele.meshbox.esp.mw.1c"),
                "proxyBleAddress": f"AA:BB:CC:DD:EE:{i:02X}",
                "firmwareVersion": "1.2.3",
            },
            "tos_devices": [{"name": n.get("name", f"node {i}")}],
            "elements": [{"models": n.get("models", [])}],
        })
    payload = {
        "netKeys": [{"key": _NETKEY}],
        "appKeys": [{"key": _APPKEY}],
        "ivIndex": 1,
        "provisioners": [],
        "nodes": node_entries,
    }
    return json.dumps(payload)


_LIGHT = {"type": "com.haefele.meshbox.esp.tw.1c", "name": "lamp",
          "models": [{"modelId": "1303"}]}


@pytest.mark.parametrize("models,expected", [
    ([{"modelId": "1307"}], "rgb"),
    ([{"modelId": "0x1303"}], "tunable_white"),
    ([{"modelId": MODEL_LIGHT_CTL_TEMPERATURE_SERVER}], "tunable_white"),
    ([{"modelId": MODEL_LIGHT_LIGHTNESS_SERVER}], "dimmable"),
    ([{"modelId": "1000"}], "onoff"),
    ([{"modelId": "9999"}], "unknown"),
    ([{"modelId": "not-a-model"}], "unknown"),
])
def test_detect_device_type_from_models(models, expected):
    assert detect_device_type_from_models(models) == expected


def test_mixed_models_use_requested_precedence():
    assert detect_device_type_from_models([
        {"modelId": MODEL_GENERIC_ONOFF_SERVER},
        {"modelId": MODEL_LIGHT_LIGHTNESS_SERVER},
        {"modelId": MODEL_LIGHT_CTL_SERVER},
        {"modelId": MODEL_LIGHT_HSL_SERVER},
    ]) == "rgb"
    assert detect_device_type_from_models([
        {"modelId": MODEL_GENERIC_ONOFF_SERVER},
        {"modelId": MODEL_LIGHT_LIGHTNESS_SERVER},
        {"modelId": MODEL_LIGHT_CTL_SERVER},
    ]) == "tunable_white"
    assert detect_device_type_from_models([
        {"modelId": MODEL_GENERIC_ONOFF_SERVER},
        {"modelId": MODEL_LIGHT_LIGHTNESS_SERVER},
    ]) == "dimmable"


def test_tunable_white_detected_from_ctl_models_despite_generic_type():
    parsed = parse_connect_file(_mk_connect([
        {
            "type": "com.haefele.meshbox.esp.mw.1c",
            "name": "2-way distributor TW",
            "models": [
                {"modelId": "1300"},  # Light Lightness Server
                {"modelId": "1301"},  # Light Lightness Setup Server
                {"modelId": "1303"},  # Light CTL Server
                {"modelId": "1304"},  # Light CTL Setup Server
            ],
        },
    ]))
    assert parsed["nodes"][0]["device_type"] == "tunable_white"


def test_rgb_detected_from_hsl_model():
    parsed = parse_connect_file(_mk_connect([
        {"models": [{"modelId": "1307"}], "name": "rgb strip"},
    ]))
    assert parsed["nodes"][0]["device_type"] == "rgb"


def test_dimmable_detected_from_lightness_model():
    parsed = parse_connect_file(_mk_connect([
        {"models": [{"modelId": MODEL_LIGHT_LIGHTNESS_SERVER}], "name": "dimmer"},
    ]))
    assert parsed["nodes"][0]["device_type"] == "dimmable"


def test_onoff_detected_from_generic_onoff_model():
    parsed = parse_connect_file(_mk_connect([
        {"models": [{"modelId": "1000"}], "name": "relay", "type": "com.haefele.socket"},
    ]))
    assert parsed["nodes"][0]["device_type"] == "onoff"


def test_unknown_models_fall_back_to_type_matching():
    parsed = parse_connect_file(_mk_connect([
        {
            "type": "com.haefele.meshbox.tw1c",
            "name": "kitchen",
            "models": [{"modelId": "9999"}],
        },
    ]))
    assert parsed["nodes"][0]["device_type"] == "tunable_white"


def test_unknown_type_and_unknown_models_is_not_a_light():
    parsed = parse_connect_file(_mk_connect([
        {
            "type": "com.example.unknown",
            "name": "mystery node",
            "models": [{"modelId": "9999"}],
        },
        _LIGHT,
    ]))
    assert [n["name"] for n in parsed["nodes"]] == ["lamp"]
    assert parsed["skipped"] == [{
        "name": "mystery node", "type": "com.example.unknown",
        "node_type": "com.example.unknown", "unicast": 0x0011, "reason": "unknown",
    }]


def test_rgb_detected_from_rgb_type_fallback():
    parsed = parse_connect_file(_mk_connect([
        {"type": "com.haefele.led.rgb_strip", "name": "rgb strip"},
    ]))
    assert parsed["nodes"][0]["device_type"] == "rgb"


def test_rgb_detected_from_hsl_or_color_keywords_fallback():
    parsed = parse_connect_file(_mk_connect([
        {"type": "com.haefele.driver.hsl", "name": "driver hsl"},
        {"type": "com.haefele.led.colored", "name": "colored"},
    ]))
    assert parsed["nodes"][0]["device_type"] == "rgb"
    assert parsed["nodes"][1]["device_type"] == "rgb"


def test_dimmable_detected_from_type_fallback():
    parsed = parse_connect_file(_mk_connect([
        {"type": "com.haefele.driver.dimmer_60w", "name": "dimmer"},
    ]))
    assert parsed["nodes"][0]["device_type"] == "dimmable"


def test_generic_light_falls_back_to_dimmable():
    parsed = parse_connect_file(_mk_connect([
        # Matches _LIGHT_TYPE_PREFIXES but no tw/rgb/dim keyword
        {"type": "com.haefele.led.basic", "name": "basic led"},
    ]))
    assert parsed["nodes"][0]["device_type"] == "dimmable"


def test_onoff_detected_from_type_fallback():
    parsed = parse_connect_file(_mk_connect([
        {"type": "com.haefele.driver.relay", "name": "relay"},
    ]))
    assert parsed["nodes"][0]["device_type"] == "onoff"


def test_remote_skipped():
    parsed = parse_connect_file(_mk_connect([
        {"type": "com.haefele.remote.wall_switch", "name": "wall"},
        {"type": "com.haefele.meshbox.tw1c", "name": "actual light"},
    ]))
    assert len(parsed["nodes"]) == 1
    assert parsed["nodes"][0]["name"] == "actual light"


def test_non_light_types_with_onoff_model_are_skipped():
    parsed = parse_connect_file(_mk_connect([
        {
            "type": "com.haefele.remote.wall_switch",
            "name": "wall remote",
            "models": [{"modelId": "1000"}],
        },
        {
            "type": "com.haefele.sensor.motion",
            "name": "motion sensor",
            "models": [{"modelId": "1000"}],
        },
        {
            "type": "com.haefele.switch.wall",
            "name": "wall switch",
            "models": [{"modelId": "1000"}],
        },
        {
            "type": "com.haefele.meshbox.esp.mw.1c",
            "name": "actual light",
            "models": [{"modelId": "1303"}],
        },
    ]))
    assert len(parsed["nodes"]) == 1
    assert parsed["nodes"][0]["name"] == "actual light"
    assert parsed["nodes"][0]["device_type"] == "tunable_white"


# ---------------------------------------------------------------------------
# What must not become a light. Shapes taken from real exports: a Mesh Box
# lists itself first, then one entry per output with its own meshAddress.
# ---------------------------------------------------------------------------

BOX = "com.haefele.24v.blebox.v2"
FOUNDATION = ["0000", "0002"]
CLIENTS = ["1001", "1003", "1205"]
ONOFF = ["1000", "1203", "1204"]
WHITE = ["1000", "1002", "1300", "1301"]
RGB = ["1000", "1002", "1300", "1301", "1307", "1308"]


def _node(address, node_type, elements, outputs=()):
    """A node; ``outputs`` are (type, name, element offset)."""
    return {
        "UUID": f"uuid-{address}",
        "unicastAddress": f"{address:04X}",
        "tos_node": {"type": node_type, "proxyBleAddress": f"AA:BB:CC:DD:EE:{address:02X}"},
        "elements": [
            {"index": i, "models": [{"modelId": m} for m in models]}
            for i, models in enumerate(elements)
        ],
        "tos_devices": [{"type": node_type, "name": "itself", "meshAddress": address}] + [
            {"type": t, "name": n, "meshAddress": address + offset}
            for t, n, offset in outputs
        ],
    }


def _parse(*nodes):
    lamp = _node(0x70, "de.nimbus.q.four.multiwhite", [[*FOUNDATION, "1000", "1300", "1303"]])
    parsed = parse_connect_file(json.dumps({
        "netKeys": [{"key": _NETKEY}], "appKeys": [{"key": _APPKEY}],
        "provisioners": [], "nodes": [*nodes, lamp],
    }))
    assert parsed["nodes"][-1]["unicast"] == 0x70  # the lamp is always there
    return parsed["nodes"][:-1], parsed["skipped"]


@pytest.mark.parametrize("output", [
    "com.haefele.pushlock", "com.haefele.pushlock.5s", "com.haefele.tvlift",
    "com.haefele.lift.wardrobe", "com.haefele.motor",
    # Made up: whatever else the name says, it still opens something.
    "com.haefele.lock.actuator", "com.haefele.pushlock.relay", "com.haefele.tvlift.receiver",
    "com.haefele.lock.white",
])
@pytest.mark.parametrize("models", [ONOFF, WHITE])
def test_a_lock_lift_or_motor_is_never_a_light(output, models):
    # On a Mesh Box the actuator answers at the box's own address.
    on_a_box = _node(0x01, BOX, [[*FOUNDATION, *models]], [(output, "Door", 0)])
    on_its_own = _node(0x10, output, [[*FOUNDATION, *models]])
    nodes, skipped = _parse(on_a_box, on_its_own)
    assert nodes == []
    assert [(s["name"], s["type"], s["node_type"], s["unicast"], s["reason"]) for s in skipped] == [
        ("Door", output, BOX, 0x01, "actuator"),
        ("itself", output, output, 0x10, "actuator"),
    ]


@pytest.mark.parametrize(("node_type", "elements", "reason"), [
    ("com.haefele.gateway", [["07E91000", "07E9100B"]], "unknown"),
    ("com.haefele.wallswitch", [[*FOUNDATION, *CLIENTS]] * 4, "control"),
    ("com.haefele.furniture.switch", [[*FOUNDATION, *CLIENTS]], "control"),
    ("com.haefele.motion.sensor", [[*FOUNDATION, "1100"]], "control"),
    # A type we never heard of that only has clients still is a control.
    ("com.haefele.newcontrol", [[*FOUNDATION, *CLIENTS]], "control"),
    # A Mesh Box with nothing configured on its ports.
    ("com.haefele.meshbox.esp.mw.6c", [FOUNDATION], "unknown"),
])
def test_what_cannot_be_driven_is_not_a_light(node_type, elements, reason):
    nodes, skipped = _parse(_node(0x01, node_type, elements))
    assert nodes == []
    assert [s["reason"] for s in skipped] == [reason]


@pytest.mark.parametrize("node_type", [
    "com.haefele.wallcontroller.actuator",  # 230 V two-channel interface
    "de.ledvance.socket", "de.jung.socket", "com.haefele.socket",
])
def test_relays_and_sockets_still_work_as_on_off(node_type):
    ((node,), skipped) = _parse(_node(0x01, node_type, [[*FOUNDATION, *ONOFF], CLIENTS]))
    assert node["device_type"] == "onoff"
    assert skipped == []


@pytest.mark.parametrize("node_type", [
    "com.haefele.door.opener",
    "com.haefele.network.thing",  # not "tw"
    # A box that lists no outputs: something is plugged in, but what?
    BOX, "com.haefele.meshbox.esp.mw.6c", "com.haefele.meshbox.esp.tw.1c",
])
def test_an_on_off_device_nobody_knows_is_left_out(node_type):
    nodes, skipped = _parse(_node(0x01, node_type, [[*FOUNDATION, *ONOFF]]))
    assert nodes == []
    assert skipped[0]["reason"] == "unknown_on_off"


@pytest.mark.parametrize(("node_type", "expected"), [
    ("com.haefele.meshbox.esp.tw.1c", "tunable_white"),
    ("com.haefele.meshbox.tw1c", "tunable_white"),
    ("com.haefele.led.two.channels", "dimmable"),
])
def test_tunable_white_by_type_when_the_export_has_no_models(node_type, expected):
    ((node,), _skipped) = _parse(_node(0x01, node_type, [[]]))
    assert node["device_type"] == expected


@pytest.mark.parametrize(("first", "models", "expected"), [
    ("com.haefele.led.white", WHITE, "dimmable"),
    ("com.haefele.socket", ONOFF, "onoff"),
])
def test_the_first_output_decides_the_type_not_the_whole_box(first, models, expected):
    # Commands go to the box's address, i.e. to its first output.
    box = _node(
        0x01, BOX, [[*FOUNDATION, *models], ["130F"], RGB, ["130F"], ["130A"], ["130B"]],
        [(first, "First", 0), ("com.haefele.led.rgb.spot", "Second", 2)],
    )
    ((node, second), _skipped) = _parse(box)
    assert node["device_type"] == expected
    assert (node["type"], node["node_type"]) == (first, BOX)
    assert second["device_type"] == "rgb"


def test_a_remote_is_not_listed_as_skipped():
    # It gets its own device, with events instead of a light.
    nodes, skipped = _parse(_node(0x01, "com.haefele.remote.v2", [[*FOUNDATION, *CLIENTS]]))
    assert (nodes, skipped) == ([], [])


def test_odd_tos_devices_do_not_break_the_import():
    for odd in (None, "x", [None, 5], [{"meshAddress": "zz", "type": 7}], {}):
        node = _node(0x01, "com.haefele.led.white", [[*FOUNDATION, *WHITE]])
        node["tos_devices"] = odd
        ((parsed,), _skipped) = _parse(node)
        assert parsed["device_type"] == "dimmable"


# ---------------------------------------------------------------------------
# Mesh Boxes with several outputs: one light for each that is a light.
# ---------------------------------------------------------------------------

TUNABLE = ["1000", "1002", "1300", "1301", "1303", "1304"]


def _outputs_of(nodes):
    return [(n["unicast"], n["element"], n["output"], n["device_type"]) for n in nodes]


def test_two_white_channels_are_two_lights():
    """Issue #25: box at 0x001D with outputs at 0x001D and 0x001F."""
    nodes, skipped = _parse(_node(
        0x1D, BOX, [[*FOUNDATION, *WHITE], ["130F"], WHITE, ["130F"]],
        [("com.haefele.led.white", "Monochroom 1", 0),
         ("com.haefele.led.white", "Monochroom 2", 2)],
    ))
    assert skipped == []
    assert _outputs_of(nodes) == [
        (0x1D, 0, "", "dimmable"), (0x1F, 2, "Monochroom 2", "dimmable"),
    ]
    # Same box: same name, MAC and node; told apart by the output.
    assert {(n["name"], n["mac"], n["uuid"]) for n in nodes} == {
        ("itself", "AA:BB:CC:DD:EE:1D", "uuid-29"),
    }
    assert [light_key(n) for n in nodes] == ["AA:BB:CC:DD:EE:1D", "AA:BB:CC:DD:EE:1D-2"]
    assert [light_label(n) for n in nodes] == ["itself", "itself Monochroom 2"]


def test_each_output_has_its_own_kind_of_light():
    nodes, _skipped = _parse(_node(
        0x01, BOX,
        [[*FOUNDATION, *TUNABLE], ["130F"], ["1306"], RGB, ["130F"], ["130A"], ["130B"], WHITE, ["130F"]],
        [("com.haefele.led.multiwhite.spot", "A", 0), ("com.haefele.led.rgb.spot", "B", 3),
         ("com.haefele.led.white", " ", 7)],
    ))
    assert _outputs_of(nodes) == [
        (0x01, 0, "", "tunable_white"), (0x04, 3, "B", "rgb"), (0x08, 7, "Output 3", "dimmable"),
    ]


def test_a_lock_is_left_out_on_any_output():
    lock_first = _node(0x01, BOX, [[*FOUNDATION, *ONOFF], WHITE, ["130F"]],
                       [("com.haefele.pushlock", "Door", 0), ("com.haefele.led.white", "Shelf", 1)])
    lock_second = _node(0x10, BOX, [[*FOUNDATION, *WHITE], ["130F"], ONOFF],
                        [("com.haefele.led.white", "Shelf", 0), ("com.haefele.pushlock.5s", "Door", 2)])
    nodes, skipped = _parse(lock_first, lock_second)
    assert _outputs_of(nodes) == [(0x02, 1, "Shelf", "dimmable"), (0x10, 0, "", "dimmable")]
    assert [(s["name"], s["unicast"], s["reason"]) for s in skipped] == [
        ("Door", 0x01, "actuator"), ("Door", 0x12, "actuator"),
    ]


@pytest.mark.parametrize("element", [0, 2])
def test_a_lock_that_shares_an_address_with_a_light_wins(element):
    # Not seen in any export; if it happens, better no light than an open door.
    nodes, skipped = _parse(_node(
        0x01, BOX, [[*FOUNDATION, *WHITE], ["130F"], WHITE],
        [("com.haefele.led.white", "Shelf", element), ("com.haefele.pushlock", "Door", element)],
    ))
    assert 0x01 + element not in [n["unicast"] for n in nodes]
    assert ("Door", "actuator") in [(s["name"], s["reason"]) for s in skipped]


@pytest.mark.parametrize(("entry_type", "models", "reason"), [
    ("com.haefele.enocean.switch.double", CLIENTS, "control"),
    ("com.haefele.dimmer", CLIENTS, "control"),  # sensor on a cable
    # Without models there is nothing but a name to go by.
    ("com.haefele.dimmer", [], "unknown"),
])
def test_a_switch_or_sensor_wired_to_a_lamp_is_not_a_light(entry_type, models, reason):
    nodes, skipped = _parse(_node(
        0x01, "de.nimbus.q.four.multiwhite", [[*FOUNDATION, *TUNABLE], ["130F"], ["1306"], models],
        [(entry_type, "Wired", 3)],
    ))
    assert _outputs_of(nodes) == [(0x01, 0, "", "tunable_white")]
    assert [(s["name"], s["unicast"], s["reason"]) for s in skipped] == [("Wired", 0x04, reason)]


def test_an_address_outside_the_node_is_not_an_output():
    nodes, skipped = _parse(_node(
        0x05, BOX, [[*FOUNDATION, *WHITE], ["130F"]],
        [("com.haefele.led.white", "A", 0), ("com.haefele.led.white", "B", 2),
         ("com.haefele.led.white", "C", -1)],
    ))
    assert (_outputs_of(nodes), skipped) == ([(0x05, 0, "", "dimmable")], [])


def test_each_output_has_its_own_groups():
    # A remote press reads only the lights of its group.
    box = _node(0x01, BOX, [[*FOUNDATION, *WHITE], ["130F"], WHITE, ["130F"]],
                [("com.haefele.led.white", "A", 0), ("com.haefele.led.white", "B", 2)])
    box["elements"][0]["models"][2]["subscribe"] = ["C001", "0005"]
    box["elements"][1]["models"][0]["subscribe"] = ["C001", "C002"]
    box["elements"][2]["models"][0]["subscribe"] = ["C003", "zz"]
    nodes, _skipped = _parse(box)
    assert [n["groups"] for n in nodes] == [[0xC001, 0xC002], [0xC003]]
