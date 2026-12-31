"""Regression tests for plausible mistranslations that preserve the numbers."""
import unittest
from unittest.mock import Mock
import academic as a


class AccuracyTests(unittest.TestCase):
    def test_percent_and_bounds(self):
        for src,dst in [
            ("A reduced the count from 42 to 19 without improving recall.", "数量从42降至19，但未提高召回率。"),
            ("每秒12厘米", "12 centimeters per second"),
            ("尚不能确定是否存在行星。", "It is uncertain whether a planet exists."),
            ("未能记录凌星过程。", "Failure to record the transit."),
            ("The current fell by 12 percent.", "流速下降了12%。"),
            ("The signal did not exceed 35 meters.", "信号未超过35米。"),
            ("It lasted at least 2 weeks.", "至少持续了2周。"),
            ("Heating increased strength by 16% but reduced elongation.", "加热使强度提高了16%，但降低了伸长率。"),
            ("It rose by 6 percentage points.", "上升了6个百分点。")]:
            self.assertTrue(a.consistent(src,dst),src)
        for src,dst in [
            ("It fell by 12 percent.", "下降了12个百分点。"),
            ("It rose by 6 percentage points.", "上升了6%。"),
            ("It did not exceed 35 meters.", "超过35米。"),
            ("A rose by 8% and B fell by 2%.", "甲下降了8%，乙上升了2%。")]:
            self.assertFalse(a.consistent(src,dst),src)

    def test_data_request(self):
        self.assertEqual(a.to_english(None,"请访问 https://example.org/a?id=7 下载代码。"),
                         "Please visit https://example.org/a?id=7 to download the code.")

    def test_corrupted_claims(self):
        cases = [
            ("凌星深度为1%。","Stellar depth is 1%."),
            ("浓度低于0.2毫克/升的检出限。","Detection limits below 0.2 mg/L."),
            ("False positives decreased.", "假阳性率下降了。"),
            ("该事件不太可能发生。","The event is likely to occur."),
            ("The distance is 2 km.", "距离为2米。"),
            ("Temperature decreased from 18 to 12.", "温度从12下降到18。"),
            ("温度从18降至12。", "Temperature decreased from 12 to 18."),
            ("The dose increased by 5%.", "剂量降低了5%。"),
            ("误差降低了3%。", "The error increased by 3%."),
            ("The effect may be transient.", "该效应是暂时的。"),
            ("这可能是测量误差。", "This is measurement error."),
            ("Exposure was associated with risk.", "暴露导致风险。"),
            ("降水与温度相关。", "Precipitation causes temperature changes."),
            ("No effect was detected.", "检测到了效应。"),
            ("结果无统计学意义。", "Results were statistically significant."),
            ("The effect was statistically significant.", "存在这种效应。"),
            ("At least 30 subjects.", "少于30名受试者。"),
            ("At least 30 subjects.", "30名受试者。"),
            ("The result was statistically significant.", "结果无统计学意义。"),
            ("两组差异显著。", "The difference was not significant."),
            ("不超过5%。", "More than 5%."),
            ("低于10%。", "At most 10%."),
            ("约为30毫克。", "About 30 kg."),
            ("Measured 3 mm and 5 cm.", "测得3厘米和5毫米。"),
            ("The mean was ≈5 kW.", "平均值为5 kW。"),
            ("The flux was >200 m.", "通量为<200 m。"),
        ]
        for source,bad in cases:
            with self.subTest(source=source):
                self.assertFalse(a.consistent(source,bad))

    def test_valid_claims(self):
        for source,good in [
            ("凌星深度为1%。","The transit depth is 1%."),
            ("浓度低于0.2毫克/升的检出限。","The concentration was below the detection limit of 0.2 mg/L."),
            ("The distance is 2 km.", "距离为2公里。"),
            ("The pottery predates the wall by at least 200 years.", "该陶器至少比墙体早了200年。"),
            ("深度为10千米。", "The depth is 10 kilometers."),
            ("低于10赫兹。", "Below 10 hertz."),
            ("该事件不太可能发生。", "The event is unlikely to occur."),
            ("仍有这种可能性。", "This possibility remains."),
            ("指说话者而非听者。", "Refers to the speaker rather than the listener."),
            ("May 2020", "2020年5月"),
            ("04 August 2009","2009年8月4日"),
            ("At least 30 participants.", "至少有30名参与者。"),
            ("The outcome may be associated with age.", "结果可能与年龄有关。"),
            ("浓度不超过5%。", "The concentration is no more than 5%."),
            ("The value increased from 2 to 3.", "该值从2升至3。"),
            ("温度从18摄氏度降到12摄氏度。","Temperature fell from 18 °C to 12 °C."),
            ("样品质量为30毫克。","Sample mass was 30 milligrams."),
            ("The result was ≈5 kW.", "结果约为5 kW。"),
        ]:
            with self.subTest(source=source):
                self.assertTrue(a.consistent(source,good))

    def test_context_and_glyphs(self):
        self.assertNotIn("subsurface",a.term_hints("subsurface", "groundwater"))
        self.assertIn("subsurface",a.term_hints("subsurface", "ocean"))
        fixes={".200 m":">200 m",",20%":"<20%",",20 kW":"≈20 kW"}
        self.assertEqual(a.restore_symbols(".200 m 0.200 m ,20% ,20 kW 1,20% a,20%", fixes),
                         ">200 m 0.200 m <20% ≈20 kW 1,20% a,20%")

    def test_glossary(self):
        terms=[["wave","波"],["internal wave","内波"]]
        self.assertEqual(a.glossary_matches(terms,"Internal wave and wavelet",False),{"internal wave":"内波"})
        self.assertEqual(a.glossary_matches(terms,"内波",True),{"内波":"internal wave"})
        engine=a.Inference(1,"test")
        engine.glossary=terms
        engine.generate=Mock(return_value={"message":{"content":"测到了波浪。"}})
        sentence="A wave was detected."
        engine.glossary=[["wave","波动"]]
        self.assertEqual(engine.translate(sentence),sentence)
        self.assertEqual(engine.generate.call_count,2)

    def test_retry_and_preserve(self):
        for rev,source,bad,good in [
            (False,"The dose increased by 5%.","剂量降低了5%。","剂量增加了5%。"),
            (True,"剂量降低了5%。","The dose increased by 5%.","The dose declined by 5%.")]:
            for final in (good,bad):
                engine=a.Inference(1,"test")
                engine.reverse=rev
                engine.generate=Mock(side_effect=[{"message":{"content":x}} for x in (bad,final)])
                self.assertEqual(engine.translate(source),good if final==good else source)
                self.assertEqual(engine.generate.call_count,2)
