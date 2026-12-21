"""Verify semantic validation even when the archive checksum is intact."""
import json
import unittest
import zlib
from base64 import b64encode
from hashlib import sha256

from service import Service, encode
from test_api import BASE, package


class Journal(unittest.TestCase):
    def test_bad_scan_does_not_replace_state(self):
        source = Service(":memory:")
        target = Service(":memory:")
        self.addCleanup(source.db.close)
        self.addCleanup(target.db.close)
        for service in (source, target):
            self.assertEqual(service.request("POST", "/_test/reset", raw=encode(BASE))[0], 204)
        for n in range(2):
            body = dict(day=0, **package(f"1.0.{n}"))
            self.assertEqual(source.request("POST", "/releases", "Bearer f", str(n), encode(body))[0], 201)
        body = dict(day=1, packages=[package("1.0.0")])
        self.assertEqual(source.request("POST", "/deployments/d/scans", "Bearer s",
                                        "first", encode(body))[0], 200)
        before = target.export()
        rows = list(source.records())
        scan = json.loads(rows[-1][1:])
        for bad in [[-1], [True], [0, 1], [2], [1], None]:
            with self.subTest(ids=bad):
                scan[3] = bad
                rows[-1] = b"S" + encode(scan)
                archive = zlib.compress(b"".join(len(r).to_bytes(8, "big") + r for r in rows), 1)
                doc = dict(format="exposure-1", journal=b64encode(archive).decode(),
                           sha256=sha256(archive).hexdigest())
                status, raw = target.request("POST", "/_test/import", raw=encode(doc))
                self.assertEqual((status, json.loads(raw)["error"]["code"]), (422, "validation_failed"))
                self.assertEqual(target.export(), before)
                self.assertEqual(target.state.fleet.day, 0)
                self.assertFalse(target.state.retries)


if __name__ == "__main__":
    unittest.main(verbosity=2)
