import unittest

from app.data.identity import InvalidIdentityError, normalize_identity


class IdentityNormalizationTests(unittest.TestCase):
    def test_normal_identity_is_trimmed_and_kept(self) -> None:
        self.assertEqual(normalize_identity("  A123456789  "), "A123456789")

    def test_extended_alphanumeric_identities_are_case_normalized(self) -> None:
        self.assertEqual(normalize_identity("AB12345678"), "AB12345678")
        self.assertEqual(normalize_identity("  ab12Cd34  "), "AB12CD34")

    def test_blank_and_destroyed_identity_are_not_linkable(self) -> None:
        self.assertIsNone(normalize_identity(None))
        self.assertIsNone(normalize_identity("   "))
        self.assertIsNone(normalize_identity("#N/A"))

    def test_invalid_identity_raises_instead_of_being_treated_as_blank(self) -> None:
        with self.assertRaises(InvalidIdentityError):
            normalize_identity("AB-1234567")


if __name__ == "__main__":
    unittest.main()
