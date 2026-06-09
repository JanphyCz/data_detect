"""图片解析与方向校正单元测试。"""

import os
import tempfile
import unittest
from unittest.mock import patch

from app.doc_parse_engine import IMAGE_EXTENSIONS, parse_single_file
from app.doc_parse_ocr import (
    _probe_best_rotation,
    _rotate_pil,
    _score_ocr_text,
    prepare_image_for_ocr,
)


class TestImageExtensions(unittest.TestCase):
    def test_image_extensions_subset(self):
        self.assertIn('jpg', IMAGE_EXTENSIONS)
        self.assertIn('png', IMAGE_EXTENSIONS)
        self.assertNotIn('pdf', IMAGE_EXTENSIONS)


class TestOrientationHelpers(unittest.TestCase):
    def test_score_ocr_text_prefers_cjk(self):
        self.assertGreater(_score_ocr_text('批复文号：赣发改字'), _score_ocr_text('abc'))

    def test_rotate_pil_90(self):
        from PIL import Image
        img = Image.new('RGB', (200, 100), color='white')
        rotated = _rotate_pil(img, 90)
        self.assertEqual(rotated.size[0], 100)
        self.assertEqual(rotated.size[1], 200)


def _temp_image(suffix='.jpg'):
    from PIL import Image
    fd, path = tempfile.mkstemp(suffix=suffix)
    os.close(fd)
    Image.new('RGB', (80, 80), 'white').save(path, format='JPEG' if suffix.lower() in {'.jpg', '.jpeg'} else 'PNG')
    return path


class TestParseSingleFileImage(unittest.TestCase):
    def test_image_failed_when_ocr_disabled_and_no_mineru(self):
        path = _temp_image('.png')
        try:
            out = parse_single_file(
                path,
                mineru_url='',
                ocr_enabled=False,
                image_auto_orient=False,
            )
            self.assertEqual(out.get('engine'), 'image_failed')
            self.assertFalse(out.get('ocr_text'))
        finally:
            os.unlink(path)

    @patch('app.doc_parse_engine._parse_with_mineru')
    def test_mineru_success_on_image(self, mock_mineru):
        mock_mineru.return_value = {
            'engine': 'mineru',
            'ocr_text': '测试批复文号',
            'layout_blocks': [],
            'error': '',
        }
        path = _temp_image('.jpg')
        try:
            out = parse_single_file(
                path,
                mineru_url='http://127.0.0.1:8000',
                pdf_engine='auto',
                ocr_enabled=False,
                image_auto_orient=False,
            )
            self.assertEqual(out.get('engine'), 'mineru')
            self.assertIn('批复', out.get('ocr_text', ''))
            mock_mineru.assert_called_once()
        finally:
            os.unlink(path)

    @patch('app.doc_parse_engine.ocr_image_on_path')
    @patch('app.doc_parse_engine.prepare_image_for_ocr')
    def test_local_ocr_path(self, mock_prepare, mock_ocr):
        mock_prepare.return_value = ('/tmp/work.jpg', {'work_path_is_temp': False}, [])
        mock_ocr.return_value = ('本地OCR文本', '', {'engine': 'pymupdf_ocr'})
        path = _temp_image('.jpg')
        try:
            out = parse_single_file(
                path,
                mineru_url='',
                ocr_enabled=True,
                image_auto_orient=True,
            )
            self.assertEqual(out.get('engine'), 'pymupdf_ocr')
            self.assertEqual(out.get('ocr_text'), '本地OCR文本')
        finally:
            os.unlink(path)


class TestPrepareImageOrient(unittest.TestCase):
    def test_exif_only_mode_returns_path(self):
        path = _temp_image('.jpg')
        try:
            work, meta, cleanup = prepare_image_for_ocr(
                path,
                auto_orient=True,
                orient_mode='exif_only',
            )
            self.assertTrue(os.path.isfile(work))
            self.assertIsInstance(meta, dict)
        finally:
            for p in cleanup:
                try:
                    os.remove(p)
                except Exception:
                    pass
            os.unlink(path)


if __name__ == '__main__':
    unittest.main()
