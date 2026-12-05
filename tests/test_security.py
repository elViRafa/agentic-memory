from __future__ import annotations

import unittest

from memory_fabric.security import (
    SECRET_VALUE,
    _looks_like_secret,
    _shannon_entropy,
    redact_secrets,
)


class SecurityTests(unittest.TestCase):
    def test_redact_github_token(self) -> None:
        text = "My github token is ghp_12345678901234567890"
        redacted, count = redact_secrets(text)
        self.assertEqual(count, 1)
        self.assertIn("[REDACTED_SECRET]", redacted)
        self.assertNotIn("ghp_12345678901234567890", redacted)

    def test_redact_aws_key(self) -> None:
        text = "AWS key: AKIA1234567890ABCDEF"
        redacted, count = redact_secrets(text)
        self.assertEqual(count, 1)
        self.assertIn("[REDACTED_SECRET]", redacted)
        self.assertNotIn("AKIA1234567890ABCDEF", redacted)

    def test_redact_openai_key(self) -> None:
        text = "sk-A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6"
        redacted, count = redact_secrets(text)
        self.assertEqual(count, 1)
        self.assertEqual(redacted, "[REDACTED_SECRET]")

    def test_redact_key_value_assignment(self) -> None:
        text = 'super_secret_token = "some_random_value_longer_than_12"'
        redacted, count = redact_secrets(text)
        self.assertEqual(count, 1)
        self.assertEqual(redacted, 'super_secret_token = "[REDACTED_SECRET]"')

    def test_shannon_entropy_calculation(self) -> None:
        # A repeating string has low entropy
        low_entropy = _shannon_entropy("aaaaabbbbb")
        # 2 symbols with equal probability -> H = -2 * (0.5 * log2(0.5)) = 1.0
        self.assertAlmostEqual(low_entropy, 1.0)

        # A string with many unique characters has higher entropy
        high_entropy = _shannon_entropy("abcdefghij")
        self.assertGreater(high_entropy, 3.0)

    def test_looks_like_secret_checks(self) -> None:
        # Too short
        self.assertFalse(_looks_like_secret("short"))
        # Long but only lowercase
        self.assertFalse(_looks_like_secret("abcdefghijklmnopqrstuvwxyzabcdefghijklmn"))
        # High entropy, mix of cases, digits, symbols -> likely secret
        self.assertTrue(_looks_like_secret("aB3$eF8*kL2!nO9#qR5^uU1(xX7_zZ0-pP4%yY6Q"))

    def test_no_redaction_for_ordinary_text(self) -> None:
        ordinary = "This is a normal sentence about memory fabric architecture, path resolving and unit testing."
        redacted, count = redact_secrets(ordinary)
        self.assertEqual(count, 0)
        self.assertEqual(redacted, ordinary)

    def test_paths_urls_and_descriptive_identifiers_survive_entropy_scan(self) -> None:
        name = "ExportV1ForSearchSermonsPipelineRegressionFixture"
        for value in (
            "continued_pretrain/kaggle/runpod_cpt_v3/vast_cpt_s8_mhi_continue/"
            "fetch/mhi_continue_launcher.log",
            "fine_tuning/VULTR_RUNBOOK_SFT.md",
            "app/src/main/java/org/notificationrelay/MercadoPagoPixDepositRule.kt",
            f"docs/pipeline/{name}.json",
            f"assets/{name}",
            f"artifacts\\{name}",
            f"C:\\repo\\artifacts\\{name}",
            f"{name}.test.json",
            f"C:\\repo\\artifacts\\{name}.kt",
            f"https://example.com/models/vast_cpt_s8_mhi_continue_remote/{name}.json",
            f"hf://{name}",
            "SFT_v3_descriptive_finetuning_continuation_config",
        ):
            with self.subTest(value=value):
                text = f"Reference: {value}"
                self.assertEqual(redact_secrets(text), (text, 0))

    def test_standalone_base64_and_jwt_remain_redacted_in_full(self) -> None:
        for value in (
            "D3qS5m7iL9aNb1VXe6Yp/u0k+T2Rc4Gw8zHfMs0Qv9E=",
            "u0k/T2Rc4Gw8zHfMs0Qv9ED3qS5m7iL9aNb1VXe6Yp",
            "abcde/Q2sW4xY6nT8uP0rV3mH9kL7fA1dC5jB2gE4zXW",
            "D3qS5m7iL9aNb1VXe6Ypu0kT2Rc4Gw8zHfM-sk9_7gw0",
            "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ0ZXN0In0.c2lnbmF0dXJl",
        ):
            with self.subTest(value=value):
                self.assertEqual(redact_secrets(f"({value})"), (f"({SECRET_VALUE})", 1))

    def test_explicit_secrets_are_still_redacted_in_file_and_uri_context(self) -> None:
        text = 'API_KEY="D3qS5m7iL9aNb1VXe6Yp/u0k+T2Rc4Gw8zHfMs0Qv9E="'
        self.assertEqual(redact_secrets(text), (f'API_KEY="{SECRET_VALUE}"', 1))
        text = "https://example.com/artifacts/ghp_12345678901234567890.json"
        self.assertEqual(
            redact_secrets(text), (f"https://example.com/artifacts/{SECRET_VALUE}.json", 1)
        )
        text = "https://example.com/?token=D3qS5m7iL9aNb1VXe6Yp/u0k+T2Rc4Gw8zHfMs0Qv9E="
        self.assertEqual(redact_secrets(text), (f"https://example.com/?token={SECRET_VALUE}", 1))


if __name__ == "__main__":
    unittest.main()
