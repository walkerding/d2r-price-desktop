import unittest
from unittest.mock import patch
import quality_check as q


class ReplayTests(unittest.TestCase):
    def test_case_is_offline_and_checks_value(self):
        case = dict(id="test", slug="griffons-eye", title="狮鹫之眼 193防御",
                    ranges={}, group="matched", values={"防御": 193})
        with patch.object(q.core, "_fetch_live", side_effect=AssertionError):
            self.assertTrue(q.check_case(case)["passed"])
            case["values"]["防御"] = 192
            self.assertFalse(q.check_case(case)["passed"])

    def test_exclude_raw_data(self):
        self.assertEqual(q.projection(dict(title="x", url="y", shop_number="z",
                                           cookie_header="private", values={})), {"values": {}})
