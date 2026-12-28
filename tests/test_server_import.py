import base64
import io
import unittest
import zipfile

from api.imports import parse
from api.store import Fault


class ImportTests(unittest.TestCase):
    def test_csv_json_and_xlsx(self):
        self.assertEqual(parse("csv", 'id,name\n001,"Test, Sir"')[0]["id"], '001')
        self.assertEqual(parse("json", '{"a":[1,2]}'), [{"a": [1, 2]}])
        workbook = io.BytesIO()
        with zipfile.ZipFile(workbook, 'w') as book:
            book.writestr('xl/worksheets/sheet1.xml', """
            <sheetData>
            <row><c t="inlineStr" r="A1"><is><t>id</t></is></c></row>
            <row><c r="A2"><v>42</v></c></row>
            </sheetData>""")
        self.assertEqual(parse('xlsx', base64.b64encode(workbook.getvalue()).decode()), [{"id": 42}])

    def test_rejects_ambiguous_and_sensitive_data(self):
        for kind, data in [('json', '{"a":1,"a":2}'), ('csv', 'a,a\nx,y'),
                           ('json', '[{"apiKey":"foo"}]'), ('json', '{"cost":1.2345678901234567}'),
                           ('xlsx', 'unknown'), ('json', '{"cost":NaN}')]:
            with self.assertRaises(Fault):
                parse(kind, data)
