from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import Mock, patch
from urllib.error import URLError

import academic
from document_formats import translate_document, chunks_for_model, Translator


class TranslationTests(TestCase):
    def test_preserve_numbers_and_placeholders(self):
        engine = academic.Inference(1, "test")
        engine.reverse = True
        engine.call = Mock(return_value={"choices": [{"message": {"content": "Water increased by 5%."}}]})
        for original in ("水位升高了 3%。", "水位升高了 5% <b1>。"):
            self.assertEqual(engine.translate(original), original)
        self.assertEqual(engine.translate("Water temperature"), "Water temperature")
        self.assertEqual(engine.call.call_count, 4)

    def test_scale_and_sign(self):
        self.assertTrue(academic.same_measurements("3 万吨", "30,000 tonnes"))
        self.assertTrue(academic.same_measurements("1.2 亿", "120,000,000"))
        self.assertFalse(academic.same_measurements("3 万吨", "3,000 tonnes"))
        self.assertFalse(academic.same_measurements("−3 万吨", "30,000 tonnes"))
        self.assertFalse(academic.same_measurements("3 万吨", "3 tonnes"))
        self.assertFalse(academic.same_measurements("80 K", "8万"))

    def test_pdf_caption_spaces(self):
        self.assertEqual(academic.restore_caption_spacing("Table2showsthat A"),
                         "Table 2 shows that A")
        self.assertEqual(academic.restore_caption_spacing("Fig.3.1suggests that A"),
                         "Fig. 3.1 suggests that A")
        self.assertEqual(academic.restore_caption_spacing("MyTable2Test"), "MyTable2Test")

    def test_formula_sentences(self):
        engine = Mock(spaces={})
        parts = ["We measured the average temperature at each station throughout January and recorded the results "
                 f"in a separate table <b{i}>." for i in range(4)]
        engine.translate.side_effect = lambda t: "各站一月份的平均温度另表记录" + academic.PDF_TAG.search(t)[0] + "。"
        result = academic.pdf_translate(engine, " ".join(parts))
        self.assertEqual(engine.translate.call_count, 4)
        self.assertEqual(academic.PDF_TAG.findall(result), ["<b0>", "<b1>", "<b2>", "<b3>"])

    def test_references(self):
        citation = "Smith, J. and H. Green. 2021. Coastal winds in the South China Sea and adjacent waters. In Ocean Research Conference, 234–251. "
        self.assertTrue(academic.bibliography_block(citation * 4))
        self.assertFalse(academic.bibliography_block(citation))
        self.assertFalse(academic.bibliography_block("The data cover 2019. 2020. 2021. 2022. " * 20))
        self.assertFalse(academic.bibliography_block("We investigate how coastal winds vary. " * 15 + citation * 3))

    def test_evidence_strength(self):
        source = "The study found no causal relationship."
        self.assertTrue(academic.consistent(source, "该研究未发现因果关系。"))
        self.assertFalse(academic.consistent(source, "该研究证实不存在因果关系。"))

    def test_negative_claim(self):
        engine = academic.Inference(1, "test")
        engine.reverse = True
        engine.call = Mock(return_value={"choices": [{"message": {"content": "There is a difference."}}]})
        self.assertEqual(engine.translate("没有差异。"), "没有差异。")

    def test_layout_details(self):
        before = "图 2 显示 x ≤ 5，p = 0.18 [12]。"
        after = "Fig. 2 shows x ≤ 5, p = 0.18 [12]."
        self.assertFalse(academic.lost_pdf_details(before, after))
        for part in ("≤", "5", "[12]", "0.18"):
            self.assertTrue(academic.lost_pdf_details(before, after.replace(part, "")))

    def test_long_paragraphs(self):
        for phrase, reverse in [("海温下降 0.18 °C [12]。", True),
                                ("Water temperature fell by 0.18 °C [12]. ", False)]:
            source = phrase * 100
            chunks = list(chunks_for_model(source, reverse))
            self.assertEqual("".join(chunks), source)
            self.assertGreater(len(chunks), 1)
            self.assertTrue(all(chunk.strip().endswith(("。", ".")) for chunk in chunks))

    def test_embedded_url(self):
        def run(text, **kwargs):
            return "See {{v0}} for data."
        translator = Translator(run, None, True)
        self.assertEqual(translator("数据见 https://example.org/t?q=2。"),
                         "See https://example.org/t?q=2 for data.")

    def test_english_line_break(self):
        words = {"increased", "temperature"}
        self.assertTrue(academic.english_review_needed("has i\nncreased", words))
        self.assertFalse(academic.english_review_needed("has\nincreased", words))
        self.assertTrue(academic.english_review_needed("这里仍然有中文", words))

    def test_markdown_and_csv(self):
        def run(text, **kwargs):
            return {"温度": "Temperature", "Temperature": "温度"}[text]

        with TemporaryDirectory() as folder:
            root = Path(folder)
            for ext, source, expected, reverse in [
                ("md", "# 温度\n`变量`", "# Temperature\n`变量`", True),
                ("csv", "温度,23,=D2\n", "Temperature,23,=D2\n", True),
                ("txt", "Temperature", "温度", False),
            ]:
                src = root / ("source." + ext)
                src.write_text(source, encoding="utf8")
                out = root / ("output." + ext)
                translate_document(src, out, root/"state.json", run, workers=2, reverse=reverse)
                self.assertEqual(out.read_text("utf8"), expected)

    @patch("academic.time.sleep")
    def test_timeout(self, sleep):
        engine = academic.Inference(1, "test")
        engine.client.open = Mock(side_effect=URLError(TimeoutError()))
        engine.on_retry = Mock()
        with self.assertRaises(URLError):
            engine.call("/v1/chat/completions", {})
        engine.on_retry.assert_called_once()
        self.assertEqual(engine.client.open.call_count, 2)
        self.assertIn("超时", academic.explain_error(engine.failure))

    def test_error_messages(self):
        for error, label in [(PermissionError(), "访问"), (MemoryError(), "内存"),
                             (OSError(28, "full"), "磁盘"), (ConnectionResetError(), "连接")]:
            self.assertIn(label, academic.explain_error(error))


if __name__ == "__main__":
    main()
