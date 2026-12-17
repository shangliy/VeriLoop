"""Check the detached example without running a privileged worker."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from eval.phase5 import attest as a


class TestAttest(unittest.TestCase):
    def setUp(self):
        self.lock = a.LOCK.read_bytes()
        self.receipt = a.REFERENCE.read_bytes()
        self.envelope = json.loads((a.HERE / "demo.signature.json").read_bytes())
        self.pub = (a.HERE / "demo.pub").read_bytes()

    def test_signature(self):
        self.assertEqual(
            a.verify(self.lock, self.receipt, self.envelope, self.pub)["trust"], "T0"
        )

    def test_input_changes(self):
        for lock, receipt in [
            (self.lock + b" ", self.receipt),
            (self.lock, self.receipt + b" "),
        ]:
            with self.assertRaisesRegex(ValueError, "signed input mismatch"):
                a.verify(lock, receipt, self.envelope, self.pub)
        self.envelope["statement"]["trust"] = "T1"
        with self.assertRaises(ValueError):
            a.verify(self.lock, self.receipt, self.envelope, self.pub)

    def test_wrong_key_and_forged_signature(self):
        wrong = (
            Ed25519PrivateKey.generate()
            .public_key()
            .public_bytes(
                serialization.Encoding.PEM,
                serialization.PublicFormat.SubjectPublicKeyInfo,
            )
        )
        with self.assertRaises(InvalidSignature):
            a.verify(self.lock, self.receipt, self.envelope, wrong)
        self.envelope["signature"] = "00" * 64
        with self.assertRaises(InvalidSignature):
            a.verify(self.lock, self.receipt, self.envelope, self.pub)

    def test_code_drift(self):
        with patch.object(a, "sources", return_value={}):
            with self.assertRaisesRegex(ValueError, "drift"):
                a.verify(self.lock, self.receipt, self.envelope, self.pub)

    def test_runtime_drift(self):
        with (
            patch.object(a, "runtime", return_value={}),
            patch.object(a.replay, "replay") as run,
        ):
            with self.assertRaisesRegex(ValueError, "runtime drift"):
                a.execute(json.loads(self.lock))
            run.assert_not_called()

    def test_no_signature_for_failed_replay(self):
        with (
            tempfile.TemporaryDirectory() as td,
            patch.object(a, "execute", return_value={}),
        ):
            out = Path(td) / "signature.json"
            with self.assertRaisesRegex(ValueError, "receipt changed"):
                a.sign(self.lock, Ed25519PrivateKey.generate(), out)
            self.assertFalse(out.exists())
