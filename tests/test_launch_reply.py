"""Only this command's own reply counts (28 Nov 2026 review, Q8-3). Runs where Home Assistant is installed."""
import asyncio
import os
import sys
import types

import pytest

pytest.importorskip("homeassistant")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _load  # noqa: E402,F401
from custom_components.sportsdb_tracker import launch  # noqa: E402


def box(runs):
    """A bridge that keeps its last reply: when a command does not run, the attribute stays as it was."""
    attributes = {"adb_response": "Events injected: 1"}
    sent = []

    async def call(domain, service, data, blocking=False):
        sent.append(data["command"])
        if runs:
            attributes["adb_response"] = "Starting: Intent\n" + data["command"].rsplit("echo ", 1)[1]

    hass = types.SimpleNamespace(services=types.SimpleNamespace(async_call=call),
                                 states=types.SimpleNamespace(get=lambda e: types.SimpleNamespace(attributes=attributes)))
    return hass, sent


def test_a_command_that_never_ran_gives_no_reply():
    hass, sent = box(runs=False)
    assert asyncio.run(launch._adb(hass, "media_player.bridge", "monkey -p a.b 1")) == ""
    assert sent[0].startswith("monkey -p a.b 1; echo sdb-")


def test_a_command_that_ran_gives_its_own_reply_without_the_mark():
    hass, sent = box(runs=True)
    assert asyncio.run(launch._adb(hass, "media_player.bridge", "am start x")) == "Starting: Intent"
