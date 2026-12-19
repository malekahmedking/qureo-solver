import hashlib
import hmac
import os
import time
import unittest

os.environ["BOT_TOKEN"] = "test-telegram-token"
os.environ["SESSION_SECRET"] = "test-session-secret"

from portal.app import make_cookie, parse_session, valid_telegram


class PortalAuthTests(unittest.TestCase):
    def test_telegram_signature_is_verified(self):
        data = {
            "id": 12345,
            "first_name": "Test",
            "auth_date": int(time.time()),
            "username": "student",
        }
        payload = "\n".join(f"{k}={data[k]}" for k in sorted(data))
        secret = hashlib.sha256(os.environ["BOT_TOKEN"].encode()).digest()
        data["hash"] = hmac.new(secret, payload.encode(), hashlib.sha256).hexdigest()
        self.assertTrue(valid_telegram(data))
        data["first_name"] = "Changed"
        self.assertFalse(valid_telegram(data))

    def test_session_cookie_round_trip_and_tamper_detection(self):
        token = make_cookie("00000000-0000-0000-0000-000000000001", 12345)
        self.assertEqual(
            parse_session(token),
            ("00000000-0000-0000-0000-000000000001", 12345),
        )
        self.assertIsNone(parse_session(token + "x"))


if __name__ == "__main__":
    unittest.main()
