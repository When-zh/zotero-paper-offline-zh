"""4.1 regression checks for source alignment and the offline boundary."""
import os
import unittest
from unittest.mock import patch
import alignment
import assistance
import json


class TestReader(unittest.TestCase):
    def test_sentences(self):
        data=alignment.candidates([("The air cooled. Rain stopped.", "空气变冷了。雨已经停了。")],False)
        self.assertEqual(data,{"空气变冷了":"The air cooled.","雨已经停了":"Rain stopped."})

    def test_reverse_fallback(self):
        data=alignment.candidates([("观察结束。结果如下。","The observations ended with these results.")],True)
        self.assertEqual(list(data.values()),["观察结束。结果如下。"])

    def test_ambiguous_pair(self):
        self.assertFalse(alignment.candidates([("Sample one","这是一组样本"),("Sample two","这是一组样本")],False))

    def test_alias_exclusion(self):
        self.assertFalse(alignment.candidates([("ZQVAR1Z increased.","变量数值增加了。")],False))

    def test_disabled_service(self):
        with patch.dict(os.environ,PAPER_ZH_SERVICE="https://example.invalid/translate"), patch("assistance.send") as send:
            self.assertIsNone(assistance.Assistance(False).request("Unpublished text",100))
            send.assert_not_called()

    def test_service_failure(self):
        with patch.dict(os.environ,PAPER_ZH_SERVICE="https://example.invalid/translate",PAPER_ZH_CLOUD_KEY="private"), patch("assistance.send",side_effect=TimeoutError()) as send:
            mode=assistance.Assistance(False,cloud=True)
            self.assertIsNone(mode.request("Sample",100))
            self.assertFalse(mode.cloud)
            request=send.call_args.args[0]
            self.assertFalse(request.has_header("Authorization"))
            self.assertEqual(json.loads(request.data),{"text":"Sample","reverse":False})
