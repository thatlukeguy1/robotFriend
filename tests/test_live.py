"""The Studio's live tab: status in from the Pi, commands out to it, all checked."""
import pytest

from robot_friend.live import CommandError, LiveDesk, check


def test_commands_are_checked_and_tidied():
    assert check({"kind": "face", "name": "happy"}) == {"kind": "face", "name": "happy", "seconds": 5.0}
    assert check({"kind": "head", "pan": 500, "tilt": -99}) == {"kind": "head", "pan": 90.0, "tilt": -20.0}
    assert check({"kind": "say", "text": "  hi  ", "gesture": "wave"}) == {"kind": "say", "text": "hi"}
    for bad in ({"kind": "face", "name": "../etc"}, {"kind": "say", "text": ""}, {"kind": "say", "text": "x" * 301},
                {"kind": "shutdown"}, {"kind": "head", "pan": "left"}, "face"):
        with pytest.raises(CommandError):
            check(bad)


def test_only_the_newest_head_position_waits():
    desk = LiveDesk()
    desk.push({"kind": "face", "name": "happy"})
    for pan in (10, 20, 30):
        desk.push({"kind": "head", "pan": pan, "tilt": 0})
    got = desk.take()
    assert [c["kind"] for c in got] == ["face", "head"] and got[1]["pan"] == 30
    assert desk.take() == []                                    # taken once


def test_status_goes_stale_and_keeps_only_known_fields():
    t = [100.0]
    desk = LiveDesk(clock=lambda: t[0])
    assert desk.status()["online"] is False
    desk.report({"state": "awake", "temperature": 51.2, "secret": "x", "pan": "nope"})
    s = desk.status()
    assert s["online"] and s["state"] == "awake" and "secret" not in s and "pan" not in s
    t[0] += 60
    assert desk.status()["online"] is False


def test_the_endpoints(tmp_path):
    from tests.test_server import make
    _, _, client = make(tmp_path)
    assert client.post("/live/command", json={"kind": "face", "name": "happy"}).status_code == 200
    assert client.post("/live/command", json={"kind": "self_destruct"}).status_code == 400
    assert client.get("/body/commands").get_json()["commands"][0]["name"] == "happy"
    client.post("/body/status", json={"state": "awake", "mood": "idle"})
    s = client.get("/live/status").get_json()
    assert s["online"] and s["mood"] == "idle"


def test_the_sound_meter_only_flows_while_someone_watches():
    t = [100.0]
    desk = LiveDesk(clock=lambda: t[0])
    assert desk.report({"state": "awake"}) is False               # nobody's on the Live tab
    desk.status()                                                  # the Live tab asks...
    assert desk.report({"levels": [[500, "voice"], [80, "sound"], [9, "shout"]]}) is True
    s = desk.status()
    assert s["levels"] == [[500, "voice"], [80, "sound"]] and s["state"] == "awake"   # bad kinds dropped, rest kept
    t[0] += 10
    assert desk.report({"levels": []}) is False                   # tab closed a while ago


def test_camera_commands_are_checked():
    assert check({"kind": "camera", "zoom": 9, "brightness": -9, "focus": "near"}) == \
        {"kind": "camera", "zoom": 3.0, "brightness": -5, "focus": "near"}
    with pytest.raises(CommandError):
        check({"kind": "camera", "focus": "macro"})


def test_rest_and_focus_commands():
    assert check({"kind": "sleep"}) == {"kind": "sleep"} and check({"kind": "focus_stop"}) == {"kind": "focus_stop"}
    assert check({"kind": "focus", "minutes": 25}) == {"kind": "focus", "minutes": 25}
    with pytest.raises(CommandError):
        check({"kind": "focus", "minutes": 0})


def test_phone_sensitivity_command():
    assert check({"kind": "phone", "sensitivity": 9}) == {"kind": "phone", "sensitivity": 9}
    with pytest.raises(CommandError):
        check({"kind": "phone", "sensitivity": 11})
