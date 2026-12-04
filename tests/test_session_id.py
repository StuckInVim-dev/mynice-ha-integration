"""The NHK session id comes from <Authentication id>, not from <Response id>."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
from types import ModuleType
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

COMPONENT = Path(__file__).resolve().parents[1] / "custom_components" / "mynice"
PACKAGE = "_mynice_session_id_tests"
package = ModuleType(PACKAGE)
package.__path__ = [str(COMPONENT)]
sys.modules[PACKAGE] = package


def load_module(name):
    spec = importlib.util.spec_from_file_location(
        f"{PACKAGE}.{name}", COMPONENT / f"{name}.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


ha_const = ModuleType("homeassistant.const")
ha_const.Platform = MagicMock()
with patch.dict(sys.modules, {
    "homeassistant": ModuleType("homeassistant"),
    "homeassistant.const": ha_const,
}):
    load_module("const")
    api = load_module("api")

# A CONNECT reply as the device sends it: Response id echoes our request id (1),
# the session id the device assigned is on <Authentication>.
CONNECT_REPLY = (
    '<Response id="1" protocolType="NHK" protocolVersion="1.0" '
    'source="00:00:00:00:00:00" target="controller" type="CONNECT">\r\n'
    '   <Authentication id="2" username="user" sc="7D157D8D">\r\n'
    "   </Authentication>\r\n</Response>"
)


class ParseSessionIdTests(unittest.TestCase):
    def test_uses_authentication_id_not_the_echoed_request_id(self):
        self.assertEqual(api.parse_session_id(CONNECT_REPLY), 2)

    def test_attribute_order_does_not_matter(self):
        xml = '<Response id="1"><Authentication sc="AABBCCDD" id="9"/></Response>'
        self.assertEqual(api.parse_session_id(xml), 9)

    def test_falls_back_to_the_first_id_without_authentication_id(self):
        xml = '<Response id="7"><Authentication sc="AABBCCDD"/></Response>'
        self.assertEqual(api.parse_session_id(xml), 7)

    def test_no_id_at_all_is_an_error(self):
        with self.assertRaises(api.NiceApiError):
            api.parse_session_id("<Response><Authentication sc='AA'/></Response>")


class AddSessionTests(unittest.IsolatedAsyncioTestCase):
    async def test_requests_after_connect_carry_the_authentication_id(self):
        client = api.NhkClient()
        client._write = AsyncMock()
        client.read_frame = AsyncMock(return_value=CONNECT_REPLY)

        sess = await client.add_session(
            "00:00:00:00:00:00", "user", "00112233445566778899aabbccddeeff", "controller"
        )

        self.assertEqual(sess.session_id, 2)
        # the low byte of every later request id is the session id
        self.assertEqual(sess.next_id() & 0xFF, 2)


if __name__ == "__main__":
    unittest.main()
