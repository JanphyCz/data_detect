"""无效文件魔数检测。"""
import os
import tempfile
import unittest

from app.doc_parse_engine import parse_single_file


class TestInvalidFileMagic(unittest.TestCase):
    def test_json_saved_as_pdf(self):
        fd, path = tempfile.mkstemp(suffix='.pdf')
        os.close(fd)
        try:
            with open(path, 'wb') as fp:
                fp.write(b'{"success":true,"message":"success"}')
            out = parse_single_file(path, ocr_enabled=True)
            self.assertEqual(out.get('engine'), 'invalid_file')
            self.assertIn('JSON', out.get('error') or '')
        finally:
            os.unlink(path)


if __name__ == '__main__':
    unittest.main()
