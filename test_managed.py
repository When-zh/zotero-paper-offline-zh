import os
import json
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError
import academic as a
from assistance import Assistance

@patch.dict(os.environ, PAPER_ZH_SERVICE="https://example.invalid/translate")
class Managed(unittest.TestCase):
    def test_rejected_numbers_and_directions(self):
        for reverse,source,bad,good in [
          (False,"The dose increased by 5%.","剂量降低了5%。","剂量增加了5%。"),
          (True,"剂量降低了5%。","The dose increased by 5%.","The dose declined by 5%.")]:
            for candidate in [good,bad]:
                model=a.Inference(1,"dummy")
                model.reverse=reverse
                model.configure(Assistance(reverse,review=True))
                model.generate=Mock(side_effect=[{"message":{"content":bad}},{"message":{"content":good}}])
                with patch("assistance.send",return_value={"choices":[{"message":{"content":candidate},"finish_reason":"stop"}]}) as send:
                    self.assertEqual(model.translate(source),good)
                    self.assertEqual(model.generate.call_count,1 if candidate==good else 2)
                    self.assertEqual(json.loads(send.call_args.args[0].data),dict(text=source,reverse=reverse,review=True))
                    self.assertTrue(send.call_args.args[0].get_header("User-agent").startswith("PaperOfflineTranslate/"))

    def test_no_review_of_valid_result(self):
        model=a.Inference(1,"dummy")
        model.configure(Assistance(False,review=True))
        model.generate=Mock(return_value={"message":{"content":"剂量增加了5%。"}})
        with patch("assistance.send") as send:
            self.assertEqual(model.translate("The dose increased by 5%."),"剂量增加了5%。")
            send.assert_not_called()

    def test_quota_circuit_breaker(self):
        for code in (403,429):
            mode=Assistance(False,cloud=True,review=True)
            with patch("assistance.send",side_effect=HTTPError("https://example.invalid",code,"",{},None)) as send:
                self.assertIsNone(mode.request("example",120))
                self.assertIsNone(mode.request("another example",120,review=True))
                self.assertIn("本地",mode.status())
                self.assertEqual(send.call_count,1)

    def test_truncated_response_stops_further_uploads(self):
        mode=Assistance(False,cloud=True,review=True)
        choice={"message":{"content":"partial"},"finish_reason":"length"}
        with patch("assistance.send",return_value={"choices":[choice]}) as send:
            self.assertIsNone(mode.request("example",120))
            self.assertIsNone(mode.request("another",120,review=True))
            self.assertIn("本地",mode.status())
            self.assertEqual(send.call_count,1)

    def test_layout_fragments_stay_local(self):
        mode=Assistance(False,cloud=True,review=True)
        with patch("assistance.send") as send:
            for token in ["<b1>", "</b2>", "{{v3}}", "{4}"]:
                for review in (False,True):
                    self.assertIsNone(mode.request("Mean bias was "+token+".5 mm",120,review=review))
            send.assert_not_called()
            self.assertEqual(mode.budget,12000)
            self.assertTrue(mode.cloud)

    def test_no_double_opt_in(self):
        with patch("assistance.send") as send:
            self.assertIsNone(Assistance(False,review=True).request("example",120))
            self.assertIsNone(Assistance(False,cloud=True).request("example",120,review=True))
            mode=Assistance(False,cloud=True)
            mode.budget=3
            self.assertIsNone(mode.request("example",120))
            self.assertFalse(mode.cloud)
            send.assert_not_called()
