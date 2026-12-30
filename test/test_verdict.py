import tempfile
import unittest

from test.installer import verdict


class Verdict(unittest.TestCase):
    def check(self, text):
        with tempfile.NamedTemporaryFile("w", suffix=".log") as log:
            log.write(text)
            log.flush()
            verdict(log.name, 3)

    def test_passes_only_on_the_exact_word(self):
        self.check("noise\r\nok   disk\r\nSYSTEMVERIFIED\r\n")

    def test_refuses_a_failed_check_and_silence(self):
        for text in ("FAIL disk: x\r\nCHECKFAILED\r\n", "ok   disk\r\n", ""):
            with self.assertRaises(RuntimeError):
                self.check(text)
