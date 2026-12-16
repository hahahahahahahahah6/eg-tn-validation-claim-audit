import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from eg_tn_validation_claim_audit.audit import audit, claims, evidence, prose


class AuditTests(unittest.TestCase):
    def test_claims(self):
        self.assertEqual(claims("We validate the Egypt tax number."), (True, False))
        self.assertEqual(
            claims("Egypt tax registration number validation is supported."),
            (True, False))
        self.assertEqual(
            claims("We check the Egyptian TN."),
            (True, False))
        self.assertEqual(
            claims("It does not validate Egypt tax numbers."),
            (False, True))
        self.assertEqual(
            claims("No Egypt tax number checking is performed."),
            (False, True))
        self.assertEqual(
            claims("Does not validate Egypt tax number; verify Egypt tax number."),
            (True, True))
        self.assertEqual(
            claims(prose("```\nvalidate Egypt tax number\n```")), (False, False))
        self.assertEqual(claims("Unrelated prose."), (False, False))

    def test_evidence(self):
        for source in (
            "import stdnum.eg.tn\nstdnum.eg.tn.validate(x)",
            "from stdnum.eg import tn as tax\ntax.is_valid(x)",
            "from stdnum.eg.tn import validate as check\ncheck(x)",
            "from custom import is_valid_eg_tn\nis_valid_eg_tn(x)",
            "obj.check_egypt_tn(x)",
        ):
            self.assertTrue(evidence(source), source)
        for source in (
            "from stdnum.eg.tn import validate\nvalidate = other\nvalidate(x)",
            "from stdnum.eg import tn\ntn = other\ntn.validate(x)",
            "def validate(x): pass\nvalidate(x)",
            "broken !",
        ):
            self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "README.md").write_text("We validate Egypt tax numbers.\n")
            (root / "tests").mkdir()
            (root / "tests/test_sample.py").write_text(
                "from stdnum.eg.tn import validate\nvalidate(x)\n")
            self.assertEqual(audit(root)["findings"][0]["severity"], "MEDIUM")
            cmd = [sys.executable, "-m", "eg_tn_validation_claim_audit",
                   "audit", temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))

            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True,
                                      capture_output=True)

            finding = "documented-eg-tn-validation-claim-false"
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run("--fail-on", finding).returncode, 1)
            self.assertEqual(run("--ignore", finding).returncode, 0)
            self.assertEqual(
                json.loads(run("--json", "--verbose").stdout)["findings"][0]["id"],
                finding)
            (root / "app.py").write_text(
                "from stdnum.eg.tn import is_valid\nis_valid(x)\n")
            (root / "README.md").write_text("It does not validate Egypt tax number.\n")
            self.assertEqual(audit(root)["findings"][0]["id"],
                             "documented-no-eg-tn-validation-claim-false")
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run("--bad").returncode, 1)
            self.assertEqual(run(str(root / "missing")).returncode, 1)

    def test_self_audit(self):
        self.assertFalse(audit(ROOT)["findings"])
        self.assertEqual(
            claims(prose((ROOT / "README.md").read_text())), (False, False))

    def test_version(self):
        env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
        result = subprocess.run(
            [sys.executable, "-m", "eg_tn_validation_claim_audit", "--version"],
            env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, "0.1.0"))


@unittest.skipUnless(importlib.util.find_spec("stdnum"),
                     "python-stdnum not installed")
class LiveFacts(unittest.TestCase):
    def test_tn(self):
        from stdnum.eg import tn
        from stdnum.exceptions import (
            InvalidFormat, InvalidLength)
        for name in ("validate", "is_valid", "compact", "format"):
            self.assertTrue(callable(getattr(tn, name)), name)
        self.assertFalse(hasattr(tn, "calc_check_digit"))
        self.assertEqual(tn.validate("100531385"), "100531385")
        self.assertEqual(tn.validate("100-531-385"), "100531385")
        self.assertEqual(tn.validate("100/531/385"), "100531385")
        self.assertEqual(tn.validate(" 100531385 "), "100531385")
        self.assertEqual(tn.validate("\u0663\u0663\u0661-\u0661\u0660\u0665-\u0662\u0666\u0668"), "331105268")
        self.assertEqual(tn.compact("100-531-385"), "100531385")
        self.assertEqual(tn.format("100531385"), "100-531-385")
        self.assertTrue(tn.is_valid("100531385"))
        cases = (
            (InvalidLength, ("12345", "1005313850")),
            (InvalidFormat, ("", "VV3456789", "10053138A")),
        )
        for exception, values in cases:
            for value in values:
                with self.subTest(value=value), self.assertRaises(exception):
                    tn.validate(value)
                self.assertFalse(tn.is_valid(value))


if __name__ == "__main__":
    unittest.main()
