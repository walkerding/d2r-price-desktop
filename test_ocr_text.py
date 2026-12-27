# -*- coding: utf-8 -*-
from __future__ import annotations

import unittest
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import ocr_text
import item_affixes
import item_identity


FONT_PATH = Path(r"C:\Windows\Fonts\msyh.ttc")


if not FONT_PATH.is_file():
    FONT_PATH = Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")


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


def d2r_blue_circlet_image() -> Image.Image:
    image = Image.new("RGB", (1000, 520), (8, 8, 8))
    draw = ImageDraw.Draw(image)
    draw.rectangle(
        (26, 24, 974, 496),
        fill=(18, 16, 13),
        outline=(126, 105, 62),
        width=3,
    )
    title_font = ImageFont.truetype(str(FONT_PATH), 44)
    body_font = ImageFont.truetype(str(FONT_PATH), 34)
    draw.text(
        (60, 54),
        "珠宝匠之稳定的权冠",
        font=title_font,
        fill=(70, 110, 255),
    )
    for index, text in enumerate((
        "权冠",
        "防御：80",
        "+20% 快速施法",
        "3孔",
        "需要等级：64",
    )):
        draw.text(
            (62, 132 + index * 62),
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

    def test_text_color_classifies_blue_yellow_and_orange_titles(self):
        colors = {
            "blue": (70, 110, 255),
            "yellow": (245, 220, 40),
            "orange": (220, 130, 30),
        }
        font = ImageFont.truetype(str(FONT_PATH), 48)
        box = ((20, 25), (760, 25), (760, 100), (20, 100))
        for expected, rgb in colors.items():
            image = Image.new("RGB", (800, 180), (18, 16, 13))
            ImageDraw.Draw(image).text(
                (25, 35),
                "品质测试标题",
                font=font,
                fill=rgb,
            )
            color_name, _color_rgb = ocr_text._line_color(image, box)
            self.assertEqual(color_name, expected)

    def test_blue_tooltip_end_to_end_uses_color_and_slot_affixes(self):
        result = ocr_text.recognize_image(d2r_blue_circlet_image())
        title = next(
            line for line in result.lines
            if "珠宝匠" in line.text
        )
        self.assertEqual(title.color_name, "blue")
        identity = item_identity.identify_lines(
            [line.text for line in result.lines],
            colors=[line.color_name for line in result.lines],
        )
        self.assertEqual(identity.category, "蓝装")
        self.assertEqual(identity.base_name, "权冠")
        extraction = item_affixes.extract_affixes(
            identity.base_name,
            [line.text for line in result.lines],
            quality=identity.quality,
            base_line=identity.base_line,
        )
        values = {
            match.definition.key: match.value
            for match in extraction.matches
        }
        self.assertEqual(values["fcr"], 20)
        self.assertEqual(values["sockets"], 3)

    def test_real_mystery_tooltip_recovers_the_missed_title_line(self):
        path = (
            Path(__file__).resolve().parent
            / "tests"
            / "fixtures"
            / "mystery-runeword.png"
        )
        if not path.is_file():
            self.skipTest("Private real OCR fixture not distributed")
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
