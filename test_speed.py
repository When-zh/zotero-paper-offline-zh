import os
import unittest
from unittest.mock import patch, Mock
from types import SimpleNamespace

import academic as a
import assistance as net


class SpeedTests(unittest.TestCase):
    def test_exclusions(self):
        citation = "1. Wang, S. Coastal waves in the Pacific. Marine Waves 24, 36–41 (2021). "
        self.assertTrue(a.bibliography_block(citation*6))
        self.assertFalse(a.bibliography_block("We observed a rapid change. " + citation*6))
        self.assertFalse(a.bibliography_block(citation*6 + " We conclude that the current is weak."))
        self.assertTrue(a.pdf_metadata("doi:10.1000/abc"))
        self.assertTrue(a.pdf_metadata("John Smith<b1>"*8))
        self.assertFalse(a.pdf_metadata("The temperature varied throughout the summer <b1>."*8))

    def test_weight(self):
        meter = a.TextProgress.__new__(a.TextProgress)
        import re
        meter.pattern = re.compile("[A-Za-z]")
        meter.total, meter.done, meter.excluded, meter.percent = 100, 0, 0, 0
        self.assertEqual(meter.update("A"*20, True), 0)
        self.assertEqual(meter.update("<b9>" + "t"*8), 10)
        self.assertEqual(meter.update("123"), 10)
        self.assertEqual(meter.update("t"*8, credited=8), 10)
        self.assertEqual(meter.update("A"*72), 99)

    def test_symbols(self):
        self.assertEqual(a.restore_symbols("630u 40 6 8", {}), "630u 40 6 8")
        self.assertEqual(a.restore_symbols("630u 40 6 8", {"630u":"±30°","40 6 8":"40 ± 8"}), "±30° 40 ± 8")
        self.assertFalse(a.consistent("40 ± 8", "40 8"))

    @patch("assistance.send")
    def test_default_local_only(self, send):
        engine = a.Inference(1, "local")
        engine.workers = 1
        mode = net.Assistance(False)
        engine.configure(mode)
        engine.learn_names(["Greenhouse effect. "*3])
        engine.call = Mock(return_value={"choices":[{"message":{"content":"温室效应。"}}]})
        engine.translate("The greenhouse effect is warming the air.")
        send.assert_not_called()

    def test_closed_network(self):
        mode = net.Assistance(False,terms=True)
        with patch("assistance.lookup",side_effect=TimeoutError()), patch("assistance.Thread") as thread:
            thread.side_effect=lambda target,daemon:Mock(start=target)
            mode.prefetch("Greenhouse effect. "*3, {})
            self.assertIn("本地",mode.status())
            self.assertEqual(mode.hints("greenhouse effect"),[])

    @patch.dict(os.environ, PAPER_ZH_CLOUD_URL="https://example.invalid/v1/chat/completions",
                PAPER_ZH_CLOUD_MODEL="test",PAPER_ZH_CLOUD_KEY="fake")
    def test_bad_cloud_number_triggers_local_retry(self):
        engine=a.Inference(1,"local")
        engine.workers=1
        engine.reverse=True
        mode=net.Assistance(True,cloud=True)
        engine.configure(mode)
        engine.local_slots.acquire()
        def fake_cloud(text,limit):
            engine.local_slots.release()
            return {"message":{"content":"The recorded temperature was 18 °C."},"finish_reason":"stop"}
        mode.request=Mock(side_effect=fake_cloud)
        engine.call=Mock(return_value={"choices":[{"message":{"content":"The recorded temperature was 20 °C."}}]})
        value=engine.translate("该海洋科学考察站最终记录的海水温度为 20 °C。")
        self.assertIn("20 °C",value)
        mode.request.assert_called_once()
        engine.call.assert_called_once()

    def test_dictionary(self):
        words = net.candidates("Greenhouse effect. South China Sea. https://example.org/ user@example.net "*3,False,a.TERM_LOOKUP)
        self.assertEqual(words,["greenhouse effect"])
        self.assertEqual(net.candidates("温室效应。傅里叶变换。"*3, True, {}),["温室效应","傅里叶变换"])
        with patch("assistance.send",return_value={"query":{"pages":[{"ns":0,"title":"Greenhouse effect",
                "langlinks":[{"lang":"zh","title":"温室效应"}]}]}}):
            self.assertEqual(net.lookup(words,False),{"greenhouse effect":"温室效应"})

    @patch.dict(os.environ, PAPER_ZH_CLOUD_URL="https://example.invalid/v1/chat/completions",
                PAPER_ZH_CLOUD_MODEL="test",PAPER_ZH_CLOUD_KEY="fake")
    def test_cloud_and_failure(self):
        engine=a.Inference(1,"local")
        engine.workers=1
        mode=net.Assistance(False,cloud=True)
        engine.configure(mode)
        engine.local_slots.acquire()
        cloud={"message":{"content":"温度上升了 2 °C。"},"finish_reason":"stop"}
        with patch("assistance.send",return_value={"choices":[cloud]}) as send:
            self.assertEqual(engine.generate("The temperature increased by 2 °C.","PRIVATE TITLE",0,180,0),cloud)
            self.assertNotIn(b"PRIVATE TITLE",send.call_args.args[0].data)
        with patch("assistance.send",side_effect=TimeoutError()):
            self.assertIsNone(mode.request("example",30))
            self.assertFalse(mode.cloud)
        engine.local_slots.release()
        engine.call=Mock(return_value={"choices":[cloud]})
        self.assertEqual(engine.generate("sample","prompt",0,100,0),cloud)

    @patch.dict(os.environ,PAPER_ZH_CLOUD_URL="http://example.invalid",PAPER_ZH_CLOUD_MODEL="test",PAPER_ZH_CLOUD_KEY="fake")
    def test_no_cleartext_cloud(self):
        self.assertFalse(net.Assistance(False,cloud=True).cloud)


if __name__=="__main__":
    unittest.main()
