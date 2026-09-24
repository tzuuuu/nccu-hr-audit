from types import MappingProxyType
import unittest

import pandas as pd

from app.data.canonical_mapping import CanonicalIdentityMap
from app.data.context import DataContext
from app.data.normalizer import STANDARDIZED_IDENTITY_COLUMN
from app.data.normalizer import derive_ds05_identities
from app.engine.models import RuleContext
from rules.R001 import run as run_r001
from rules.R002 import run as run_r002
from rules.R003 import run as run_r003


def rule_context(**frames: pd.DataFrame) -> RuleContext:
    return RuleContext(
        DataContext(
            _sources=MappingProxyType(frames),
            _loaded_sources=MappingProxyType({}),
        ),
        CanonicalIdentityMap((), {}, {}),
    )


class DestroyedIdentityRuleTests(unittest.TestCase):
    def test_normalization_does_not_lookup_destroyed_employee_ids(self) -> None:
        context = DataContext(
            _sources=MappingProxyType(
                {
                    "DS01": pd.DataFrame([{"身分證號": "#N/A", "姓名": ""}]),
                    "DS02": pd.DataFrame(
                        [
                            {"身分證號": "#N/A", "投保金額/平均保險費": 1000},
                            {"身分證號": "#N/A", "投保金額/平均保險費": 1000},
                        ]
                    ),
                    "DS05": pd.DataFrame(
                        [{
                            "員工身分證號": "#N/A",
                            "眷屬身分證號": "B123456789",
                            "資料來源": "眷一",
                            "健保計費身份": "無此欄位",
                            "地區補助": "A地區",
                            "障礙等級": "1輕度",
                        }]
                    ),
                    "DS06": pd.DataFrame([{"保額": 1000, "健保自付": 458}]),
                    "DS07": pd.DataFrame(
                        [
                            {
                                "代號": "007",
                                "名稱": "地區",
                                "補助比率": 0,
                                "補助上限": 10,
                                "原類別": "A",
                                "正常使用": "1",
                            },
                            {
                                "代號": "006",
                                "名稱": "身心輕度",
                                "補助比率": 0,
                                "補助上限": 20,
                                "原類別": "",
                                "正常使用": "1",
                            },
                        ]
                    ),
                }
            ),
            _loaded_sources=MappingProxyType({}),
        )

        result = derive_ds05_identities(context, {"1輕度": "006"})

        self.assertEqual(result.system_errors, ())

    def test_r001_does_not_link_destroyed_employee_or_dependent_ids(self) -> None:
        result = run_r001(
            rule_context(
                DS01=pd.DataFrame(
                    [{
                        "身分證號": "#N/A",
                        "姓名": "已銷毀資料",
                        "健自比對結果": "5.金額錯誤",
                    }]
                ),
                DS02=pd.DataFrame(
                    [
                        {"身分證號": "#N/A", "計費註記": "就保１"},
                        {"身分證號": "B123456789", "計費註記": "就保１"},
                    ]
                ),
                DS05=pd.DataFrame(
                    [{
                        "員工身分證號": "#N/A",
                        "眷屬身分證號": "B123456789",
                        "健保": "1",
                        STANDARDIZED_IDENTITY_COLUMN: "001一般",
                    }]
                ),
            )
        )

        self.assertEqual(result.findings, ())
        self.assertEqual(result.system_errors, ())

    def test_r002_does_not_match_three_destroyed_ids(self) -> None:
        result = run_r002(
            rule_context(
                DS01=pd.DataFrame(
                    [{"身分證號": "#N/A", "姓名": "已銷毀資料", "健雇比對結果": "5.金額錯誤"}]
                ),
                DS02=pd.DataFrame(
                    [{"身分證號": "#N/A", "投保金額/平均保險費": 1000}]
                ),
                DS04=pd.DataFrame(
                    [{"身分證號": "#N/A", "月支薪": 30000}]
                ),
                DS06=pd.DataFrame(
                    [{"下限": 0, "上限": 50000, "保額": 2000}]
                ),
            )
        )

        self.assertEqual(result.findings, ())
        self.assertEqual(result.system_errors, ())

    def test_r003_does_not_use_destroyed_rows_as_person_or_dependent(self) -> None:
        result = run_r003(
            rule_context(
                DS01=pd.DataFrame(
                    [{"身分證號": "A123456789", "姓名": "測試員工", "健自比對結果": "5.金額錯誤"}]
                ),
                DS02=pd.DataFrame(
                    [
                        {"身分證號": "A123456789", "身分別": "2"},
                        {"身分證號": "#N/A", "身分別": ""},
                        {"身分證號": "#N/A", "身分別": "2"},
                    ]
                ),
                DS05=pd.DataFrame(
                    [{"員工身分證號": "#N/A", "眷屬身分證號": "B123456789"}]
                ),
            )
        )

        self.assertEqual(result.findings, ())
        self.assertEqual(result.system_errors, ())


if __name__ == "__main__":
    unittest.main()
