import io
import json
import unittest
from unittest.mock import patch

from telegram_chat_id import lookup


class ChatIdTests(unittest.TestCase):
    @patch("telegram_chat_id.urlopen")
    def test_private_message_only(self, request):
        messages = [
            ("private", 1, "radar-test"),
            ("private", 2, "hi"),
            ("supergroup", -3, "radar-test"),
        ]
        results = [
            {"message": {"chat": {"type": kind, "id": number}, "text": text}}
            for kind, number, text in messages
        ]
        request.return_value = io.BytesIO(json.dumps({"result": results}).encode())
        self.assertEqual(lookup("1:dummy", "radar-test"), 1)

    @patch("telegram_chat_id.urlopen")
    def test_no_match(self, request):
        request.return_value = io.BytesIO(b'{"result":[]}')
        self.assertIsNone(lookup("1:dummy", "radar-test"))

    @patch("telegram_chat_id.urlopen")
    def test_rejects_api_id(self, request):
        with self.assertRaises(ValueError):
            lookup("12345", "radar-test")
        request.assert_not_called()
