from __future__ import annotations

import unittest

import app_paths
import core


class AppPathTests(unittest.TestCase):
    def test_vendored_runtime_data_is_complete(self):
        self.assertTrue(app_paths.PRICING_PACKAGE_ROOT.is_dir())
        self.assertTrue(app_paths.DATABASE_PATH.is_file())
        self.assertTrue(app_paths.CATALOG_PATH.is_file())
        self.assertTrue(app_paths.SAMPLE_DIR.is_dir())
        self.assertEqual(app_paths.validation_error(), "")
        self.assertEqual(len(core.ITEMS), 402)
        self.assertEqual(
            sum(1 for item in core.ITEMS if item["has_samples"]),
            225,
        )
        self.assertEqual(len(core.currency_cards()), 6)

    def test_no_external_source_path_is_required(self):
        self.assertTrue(
            str(app_paths.SOURCE_ROOT).startswith(
                str(app_paths.PROJECT_ROOT)
            )
        )


if __name__ == "__main__":
    unittest.main()
