# -*- coding: utf-8 -*-
from __future__ import annotations

import unittest
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import ocr_text
import item_identity


FONT_PATH = Path(r"C:\Windows\Fonts\msyh.ttc")


def d2r_tooltip_image() -> Image.Image:
    image = Image.new("RGB", (1000, 720), (8, 8, 8))
    draw = ImageDraw.Draw(image)
    draw.rectangle(
        (26, 24, 974, 696),
        fill=(18, 16, 13),
        outline=(126, 105, 62),
        width=3,
    )
    title_font = ImageFont.truetype(str(FONT_PATH), 48)
    body_font = ImageFont.truetype(str(FONT_PATH), 35)
    draw.text(
        (60, 55),
        "奥玛斯之袍",
        font=title_font,
        fill=(196, 155, 60),
    )
    lines = (
        "灰幕寿衣",
        "防御：550",
        "+3 暴风雪（仅限法师）",
        "+15% 冰霜技能伤害",
        "+15% 闪电技能伤害",
        "+15% 火焰技能伤害",
        "+10% 法力回复",
        "需要等级：75",
    )
    for index, text in enumerate(lines):
        draw.text(
            (62, 135 + index * 62),
            text,
            font=body_font,
            fill=(225, 220, 205),
        )
    return image


class OCRTextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.result = ocr_text.recognize_image(d2r_tooltip_image())

    def test_recognizes_item_title_and_variant_values(self):
        text = self.result.text
        self.assertIn("奥玛斯之袍", text)
        self.assertIn("暴风雪", text)
        self.assertIn("冰霜技能伤害", text)
        self.assertIn("15", text)
        self.assertIn("法力回复", text)

    def test_returns_ordered_lines_with_coordinates_and_confidence(self):
        self.assertGreaterEqual(len(self.result.lines), 7)
        self.assertEqual(self.result.lines[0].text, "奥玛斯之袍")
        self.assertTrue(all(
            line.confidence >= 0.35
            for line in self.result.lines
        ))
        self.assertTrue(all(
            len(line.box) == 4
            for line in self.result.lines
        ))
        self.assertEqual(
            (self.result.width, self.result.height),
            (1000, 720),
        )

    def test_normalization_handles_fullwidth_punctuation(self):
        self.assertEqual(
            ocr_text.normalize_recognized_text("＋１５％  冰霜伤害"),
            "+15% 冰霜伤害",
        )

    def test_real_mystery_tooltip_recovers_the_missed_title_line(self):
        path = (
            Path(__file__).resolve().parent
            / "tests"
            / "fixtures"
            / "mystery-runeword.png"
        )
        result = ocr_text.recognize_image(path)
        title = next(
            line for line in result.lines
            if line.text == "谜团"
        )
        self.assertTrue(title.recovered)
        self.assertGreater(title.confidence, 0.9)

        identity = item_identity.identify_lines([
            line.text for line in result.lines
        ])
        self.assertEqual(identity.category, "符文之语")
        self.assertEqual(identity.base_name, "法师铠")
        self.assertEqual(identity.candidates[0].name, "谜团")
        self.assertFalse(identity.unresolved)


if __name__ == "__main__":
    unittest.main()
