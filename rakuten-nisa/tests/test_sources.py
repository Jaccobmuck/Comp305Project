import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

import helpers  # noqa: F401  (src をパスに載せる)

from rakuten_nisa.sources import csv_source, parsing


class ParseValueTest(unittest.TestCase):
    def test_いろいろな日付書式(self):
        for text in ("2026/03/01", "2026-03-01", "20260301", "2026年03月01日"):
            self.assertEqual(parsing.parse_date(text), date(2026, 3, 1))

    def test_読めない日付は例外(self):
        with self.assertRaises(parsing.ParseError):
            parsing.parse_date("令和8年3月1日")

    def test_桁区切りと単位を落とす(self):
        self.assertEqual(parsing.parse_number(' "12,345" '), 12345.0)
        self.assertEqual(parsing.parse_number("12345円"), 12345.0)

    def test_空欄は例外(self):
        for text in ("", "-", "―"):
            with self.assertRaises(parsing.ParseError):
                parsing.parse_number(text)


class ParseSeriesTest(unittest.TestCase):
    CSV = "基準日,基準価額,純資産\n2026/01/05,\"10,000\",1\n2026/01/06,\"10,100\",1\n"

    def test_ヘッダ名で列を指定する(self):
        points = parsing.parse_series(self.CSV, "基準日", "基準価額")
        self.assertEqual([p.nav for p in points], [10000.0, 10100.0])

    def test_列番号でも指定できる(self):
        points = parsing.parse_series(self.CSV, 0, 1)
        self.assertEqual(len(points), 2)

    def test_無い列名は例外(self):
        with self.assertRaises(parsing.ParseError):
            parsing.parse_series(self.CSV, "存在しない列", "基準価額")

    def test_日付は昇順になる(self):
        text = "d,v\n2026/01/06,2\n2026/01/05,1\n"
        points = parsing.parse_series(text, "d", "v")
        self.assertEqual([p.on.day for p in points], [5, 6])

    def test_読めない行は飛ばす(self):
        text = "d,v\n※注記行\n2026/01/05,1\n合計,-\n2026/01/06,2\n"
        points = parsing.parse_series(text, "d", "v")
        self.assertEqual(len(points), 2)

    def test_全行読めなければ例外(self):
        with self.assertRaises(parsing.ParseError):
            parsing.parse_series("d,v\n※注記だけ\n", "d", "v")

    def test_表の前の注記行をskip_rowsで飛ばす(self):
        text = "このファイルについて\n\n基準日,基準価額\n2026/01/05,1\n2026/01/06,2\n"
        points = parsing.parse_series(text, "基準日", "基準価額", skip_rows=2)
        self.assertEqual(len(points), 2)

    def test_同じ日付が二度出たら後の行を採る(self):
        text = "d,v\n2026/01/05,1\n2026/01/05,9\n"
        points = parsing.parse_series(text, "d", "v")
        self.assertEqual([p.nav for p in points], [9.0])


class CsvSourceTest(unittest.TestCase):
    def test_ファンドとして読み込む(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "nav.csv"
            path.write_text("基準日,基準価額\n2026/01/05,10000\n2026/01/06,10100\n", encoding="utf-8")
            fund = csv_source.CsvSource().load(
                {
                    "code": "x",
                    "name": "テストファンド",
                    "path": str(path),
                    "date_column": "基準日",
                    "nav_column": "基準価額",
                    "expense_ratio": 0.001,
                }
            )
        self.assertEqual(fund.name, "テストファンド")
        self.assertEqual(fund.quota, "tsumitate")
        self.assertEqual(fund.expense_ratio, 0.001)
        self.assertEqual(len(fund.series), 2)

    def test_サンプルデータが読める(self):
        fund = csv_source.CsvSource().load(
            {
                "code": "sp500",
                "path": str(helpers.ROOT / "data/sample/emaxis-slim-sp500.csv"),
                "date_column": "基準日",
                "nav_column": "基準価額",
            }
        )
        self.assertGreater(len(fund.series), 1000)
        self.assertEqual(fund.series, fund.sorted_series())


if __name__ == "__main__":
    unittest.main()
