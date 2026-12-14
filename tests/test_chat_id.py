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


class PrivateReplyTests(unittest.TestCase):
    def setUp(self):
        import hashlib
        import os

        self.code = "radar-" + "a" * 24
        self.digest = hashlib.sha256(self.code.encode()).hexdigest()
        self.enterContext(
            patch.dict(
                os.environ,
                {"TELEGRAM_BOT_TOKEN": "1:dummy", "CODE_SHA256": self.digest},
            )
        )
        self.enterContext(patch("telegram_chat_id.time.time", return_value=100000))
        self.request = self.enterContext(patch("telegram_chat_id.urlopen"))

    def updates(self, *messages):
        return io.BytesIO(
            json.dumps({"result": [{"message": m} for m in messages]}).encode()
        )

    def msg(self, number=55, kind="private", age=20):
        return {
            "chat": {"id": number, "type": kind},
            "text": self.code,
            "date": 100000 - age,
            "from": {"id": number},
        }

    def test_direct_response(self):
        from telegram_chat_id import reply_privately

        self.request.side_effect = [
            self.updates(self.msg(), self.msg(7, "group")),
            io.BytesIO(b'{"ok":true,"result":{"chat":{"id":55}}}'),
        ]
        with patch("builtins.print") as output:
            reply_privately()
        self.assertNotIn("55", str(output.call_args))
        self.assertEqual(json.loads(self.request.call_args.args[0].data)["chat_id"], 55)

    def test_ambiguous_expired_or_mismatch(self):
        from telegram_chat_id import reply_privately

        for msgs in [
            (self.msg(), self.msg(2)),
            (self.msg(age=86401),),
            (dict(self.msg(), text="wrong"),),
            (self.msg(kind="group"),),
        ]:
            self.request.reset_mock()
            self.request.return_value = self.updates(*msgs)
            with self.assertRaises(SystemExit):
                reply_privately()
            self.request.assert_called_once()

    def test_error_redaction(self):
        from telegram_chat_id import reply_privately

        self.request.side_effect = OSError("token 1:dummy")
        with self.assertRaises(SystemExit) as caught:
            reply_privately()
        self.assertNotIn("dummy", str(caught.exception))
