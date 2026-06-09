"""文件解析引擎：MinerU HTTP / MarkItDown / 多路 PDF 文本层 / OCR 兜底。"""

import json
import os
import re
import shutil
import sys
import tempfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed

try:
    import httpx
except Exception:
    httpx = None

from app.doc_parse_ocr import ocr_image_file, ocr_image_on_path, ocr_pdf_scanned, prepare_image_for_ocr

OFFICE_PLACEHOLDER_TEXTS = frozenset({
    '暂无', '无', '无内容', 'null', 'none', 'n/a', '暂无数据',
})
OFFICE_MIN_USEFUL_CHARS = int(os.environ.get('DOC_PARSE_OFFICE_MIN_CHARS', '30'))

OFFICE_EXTENSIONS = {'doc', 'docx', 'ppt', 'pptx', 'xls', 'xlsx'}
IMAGE_EXTENSIONS = {'png', 'jpg', 'jpeg', 'tiff', 'tif', 'bmp', 'webp'}
PDF_IMAGE_EXTENSIONS = {'pdf'} | IMAGE_EXTENSIONS
ALLOWED_EXTENSIONS = OFFICE_EXTENSIONS | PDF_IMAGE_EXTENSIONS | {'zip'}


def normalize_extension(filename):
    name = str(filename or '').strip().lower()
    if '.' not in name:
        return ''
    return name.rsplit('.', 1)[-1]


def _validate_file_content(file_path, ext):
    """检测文件魔数，避免将 API/JSON 占位内容当 PDF 解析。"""
    try:
        with open(file_path, 'rb') as fp:
            head = fp.read(32)
    except Exception as exc:
        return str(exc)
    if ext == 'pdf':
        if head.startswith(b'%PDF'):
            return ''
        preview = head[:12].decode('utf-8', errors='replace')
        if head.lstrip().startswith(b'{') or '{"' in preview:
            return (
                '文件不是有效 PDF：内容为 JSON/API 响应（常见于下载失败），'
                '请重新获取源文件后再解析。'
            )
        return f'文件不是有效 PDF（文件头 {preview!r}），请确认文件未损坏或重新下载。'
    if ext == 'docx' and not head.startswith(b'PK'):
        return '文件不是有效 docx（ZIP 头缺失），请重新下载源文件。'
    return ''


def is_allowed_doc_file(filename):
    return normalize_extension(filename) in ALLOWED_EXTENSIONS


def _result(
    engine,
    ocr_text='',
    layout_blocks=None,
    error='',
    duration_sec=None,
    tables_raw=None,
    page_count=None,
    image_orientation=None,
    ocr_quality_hint=None,
):
    payload = {
        'engine': engine,
        'ocr_text': str(ocr_text or '').strip(),
        'layout_blocks': layout_blocks if layout_blocks is not None else [],
        'error': str(error or '').strip(),
    }
    if ocr_quality_hint:
        payload['ocr_quality_hint'] = str(ocr_quality_hint).strip()
    if tables_raw is not None:
        payload['tables_raw'] = tables_raw
    if page_count is not None:
        payload['page_count'] = page_count
    if duration_sec is not None:
        payload['duration_sec'] = duration_sec
    if image_orientation:
        payload['image_orientation'] = image_orientation
    return payload


def _read_pdf_pypdf(file_path):
    try:
        from pypdf import PdfReader
        reader = PdfReader(file_path)
        parts = [page.extract_text() or '' for page in reader.pages]
        return '\n'.join(parts).strip()
    except Exception:
        return ''


def _read_pdf_pymupdf(file_path):
    try:
        import fitz
        doc = fitz.open(file_path)
        parts = [page.get_text('text') or '' for page in doc]
        doc.close()
        return '\n'.join(parts).strip()
    except Exception:
        return ''


def _read_pdf_pdfplumber(file_path):
    try:
        import pdfplumber
        parts = []
        with pdfplumber.open(file_path) as pdf:
            for page in pdf.pages:
                parts.append(page.extract_text() or '')
        return '\n'.join(parts).strip()
    except Exception:
        return ''


def _read_pdf_pdfminer(file_path):
    try:
        from pdfminer.high_level import extract_text
        return (extract_text(file_path) or '').strip()
    except Exception:
        return ''


def _extract_pdf_text_layer(file_path):
    """电子版 PDF 文本层抽取（多引擎顺序尝试）。"""
    engines = (
        ('pymupdf', _read_pdf_pymupdf),
        ('pypdf', _read_pdf_pypdf),
        ('pdfplumber', _read_pdf_pdfplumber),
        ('pdfminer', _read_pdf_pdfminer),
    )
    for name, fn in engines:
        text = fn(file_path)
        if text and len(text.strip()) >= 8:
            return text, name
    return '', ''


def _agent_debug_log(location, message, data=None, hypothesis_id='', run_id='pre-fix'):
    # #region agent log
    try:
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        log_path = os.path.join(root, 'debug-7bcbb0.log')
        payload = {
            'sessionId': '7bcbb0',
            'runId': run_id,
            'hypothesisId': hypothesis_id,
            'location': location,
            'message': message,
            'data': data or {},
            'timestamp': int(time.time() * 1000),
        }
        with open(log_path, 'a', encoding='utf-8') as fp:
            fp.write(json.dumps(payload, ensure_ascii=False) + '\n')
    except Exception:
        pass
    # #endregion


def _parse_with_markitdown(file_path):
    try:
        from markitdown import MarkItDown
    except Exception as exc:
        return _result('markitdown', error=f'markitdown import failed: {exc}')
    try:
        md = MarkItDown()
        result = md.convert(file_path)
        text = getattr(result, 'text_content', None) or getattr(result, 'markdown', None) or str(result)
        text = str(text or '').strip()
        if text:
            return _result('markitdown', ocr_text=text, layout_blocks=[{'type': 'markdown', 'text': text[:20000]}])
        return _result('markitdown', error='markitdown returned empty text')
    except Exception as exc:
        return _result('markitdown', error=str(exc))


def _parse_docx_python_docx(file_path):
    try:
        from docx import Document
    except Exception as exc:
        return _result('python-docx', error=f'python-docx import failed: {exc}')
    try:
        doc = Document(file_path)
        parts = []
        for para in doc.paragraphs:
            text = (para.text or '').strip()
            if text:
                parts.append(text)
        for table in doc.tables:
            for row in table.rows:
                cells = [(cell.text or '').strip() for cell in row.cells]
                line = '\t'.join(c for c in cells if c)
                if line:
                    parts.append(line)
        body = '\n'.join(parts).strip()
        if body:
            return _result(
                'python-docx',
                ocr_text=body,
                layout_blocks=[{'type': 'docx_text', 'text': body[:20000]}],
            )
        return _result('python-docx', error='python-docx returned empty text')
    except Exception as exc:
        return _result('python-docx', error=str(exc))


def _parse_legacy_doc_word_com(file_path):
    if sys.platform != 'win32':
        return _result('word-com', error='legacy .doc requires Windows Word COM')
    try:
        import pythoncom
        import win32com.client
    except Exception as exc:
        return _result('word-com', error=f'pywin32 import failed: {exc}')
    word = None
    doc = None
    try:
        pythoncom.CoInitialize()
        abs_path = os.path.abspath(file_path)
        word = win32com.client.Dispatch('Word.Application')
        word.Visible = False
        doc = word.Documents.Open(abs_path, ReadOnly=True, AddToRecentFiles=False)
        text = str(doc.Content.Text or '').strip()
        if text:
            return _result(
                'word-com',
                ocr_text=text,
                layout_blocks=[{'type': 'word_text', 'text': text[:20000]}],
            )
        return _result('word-com', error='Word COM returned empty text')
    except Exception as exc:
        return _result('word-com', error=str(exc))
    finally:
        try:
            if doc is not None:
                doc.Close(False)
        except Exception:
            pass
        try:
            if word is not None:
                word.Quit()
        except Exception:
            pass
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass


def _libreoffice_candidates():
    env_path = (os.environ.get('LIBREOFFICE_PATH') or '').strip()
    if env_path:
        yield env_path
    if sys.platform == 'win32':
        for base in (
            r'C:\Program Files\LibreOffice\program\soffice.exe',
            r'C:\Program Files (x86)\LibreOffice\program\soffice.exe',
        ):
            yield base
    else:
        yield 'soffice'
        yield 'libreoffice'


def _office_text_len(text):
    return len(str(text or '').strip())


def _is_insufficient_office_text(text, min_chars=None):
    """过短或占位符文本视为未真正抽取到正文，需继续兜底。"""
    t = str(text or '').strip()
    if not t:
        return True
    threshold = int(min_chars if min_chars is not None else OFFICE_MIN_USEFUL_CHARS)
    if t in OFFICE_PLACEHOLDER_TEXTS:
        return True
    if len(t) < 8:
        return True
    if len(t) < threshold and not re.search(r'[\u4e00-\u9fff]{4,}', t):
        return True
    return False


def _annotate_office_quality(result):
    text = str(result.get('ocr_text') or '').strip()
    if not _is_insufficient_office_text(text, min_chars=OFFICE_MIN_USEFUL_CHARS):
        return result
    hint = ''
    if text in OFFICE_PLACEHOLDER_TEXTS:
        hint = (
            f'源文件可提取正文仅为占位符「{text}」，并非 OCR 识别乱码；'
            '请从业务系统重新下载含完整批复正文的附件。'
        )
    elif text:
        hint = (
            f'源文件可提取正文过短（{len(text)} 字），可能为占位页或扫描件嵌在文档内；'
            '已尝试多种抽取方式仍不足，请核对源文件或改用 PDF/图片上传。'
        )
    else:
        hint = '未能从 Office 文档抽取正文，请确认文件未损坏或改用 PDF/图片上传。'
    result['ocr_quality_hint'] = hint
    if text in OFFICE_PLACEHOLDER_TEXTS and not result.get('error'):
        result['error'] = hint
    return result


def _pick_richer_office_result(candidates):
    best = None
    best_len = -1
    for item in candidates:
        if not isinstance(item, dict):
            continue
        n = _office_text_len(item.get('ocr_text'))
        if n > best_len:
            best_len = n
            best = item
    return best


def _extract_docx_xml_text(file_path):
    parts = []
    try:
        with zipfile.ZipFile(file_path, 'r') as zf:
            for name in sorted(zf.namelist()):
                if not name.startswith('word/') or not name.endswith('.xml'):
                    continue
                data = zf.read(name).decode('utf-8', errors='ignore')
                texts = re.findall(r'<w:t[^>]*>([^<]*)</w:t>', data)
                block = ''.join(texts).strip()
                if block:
                    parts.append(block)
    except Exception as exc:
        return '', str(exc)
    return '\n'.join(parts).strip(), ''


def _parse_docx_embedded_images(
    file_path,
    *,
    tessdata_prefix='',
    ocr_enabled=True,
):
    if not ocr_enabled:
        return '', 'OCR disabled'
    tmp_dir = tempfile.mkdtemp(prefix='doc_parse_docx_img_')
    try:
        image_paths = []
        with zipfile.ZipFile(file_path, 'r') as zf:
            for name in zf.namelist():
                if not name.startswith('word/media/'):
                    continue
                if normalize_extension(name) not in IMAGE_EXTENSIONS:
                    continue
                out_path = os.path.join(tmp_dir, os.path.basename(name))
                with zf.open(name) as src, open(out_path, 'wb') as dst:
                    dst.write(src.read())
                image_paths.append(out_path)
        if not image_paths:
            return '', 'no embedded images'
        chunks = []
        for img_path in image_paths:
            text, err, _meta = ocr_image_file(
                img_path,
                tessdata_prefix=tessdata_prefix,
                ocr_enabled=True,
            )
            if text:
                chunks.append(text)
        merged = '\n\n'.join(chunks).strip()
        if merged:
            return merged, ''
        return '', 'embedded image OCR empty'
    except Exception as exc:
        return '', str(exc)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _parse_docx_word_export_pdf(
    file_path,
    *,
    tessdata_prefix='',
    ocr_enabled=True,
    ocr_max_pages=50,
):
    if sys.platform != 'win32':
        return '', 'docx pdf export requires Windows Word'
    try:
        import pythoncom
        import win32com.client
    except Exception as exc:
        return '', f'pywin32 import failed: {exc}'
    pdf_path = tempfile.mktemp(suffix='.pdf')
    word = None
    doc = None
    try:
        pythoncom.CoInitialize()
        word = win32com.client.Dispatch('Word.Application')
        word.Visible = False
        doc = word.Documents.Open(
            os.path.abspath(file_path),
            ReadOnly=True,
            AddToRecentFiles=False,
        )
        doc.ExportAsFixedFormat(pdf_path, 17)
        parsed = _parse_pdf_file(
            pdf_path,
            ocr_enabled=ocr_enabled,
            ocr_max_pages=ocr_max_pages,
            tessdata_prefix=tessdata_prefix,
        )
        text = parsed.get('ocr_text') or ''
        err = parsed.get('error') or ''
        return text, err
    except Exception as exc:
        return '', str(exc)
    finally:
        try:
            if doc is not None:
                doc.Close(False)
        except Exception:
            pass
        try:
            if word is not None:
                word.Quit()
        except Exception:
            pass
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass
        try:
            if os.path.isfile(pdf_path):
                os.remove(pdf_path)
        except Exception:
            pass


def _parse_legacy_doc_libreoffice(file_path):
    import subprocess
    import tempfile

    soffice = None
    for candidate in _libreoffice_candidates():
        if candidate and os.path.isfile(candidate):
            soffice = candidate
            break
    if not soffice:
        return _result('libreoffice', error='LibreOffice soffice not found')
    out_dir = tempfile.mkdtemp(prefix='doc_parse_lo_')
    try:
        proc = subprocess.run(
            [
                soffice,
                '--headless',
                '--norestore',
                '--convert-to',
                'txt:Text',
                '--outdir',
                out_dir,
                os.path.abspath(file_path),
            ],
            capture_output=True,
            text=True,
            timeout=180,
        )
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or '').strip()[:500]
            return _result('libreoffice', error=f'LibreOffice exit {proc.returncode}: {err}')
        base = os.path.splitext(os.path.basename(file_path))[0]
        txt_path = os.path.join(out_dir, base + '.txt')
        if not os.path.isfile(txt_path):
            return _result('libreoffice', error='LibreOffice did not produce txt output')
        with open(txt_path, 'r', encoding='utf-8', errors='ignore') as fp:
            text = fp.read().strip()
        if text:
            return _result(
                'libreoffice',
                ocr_text=text,
                layout_blocks=[{'type': 'lo_text', 'text': text[:20000]}],
            )
        return _result('libreoffice', error='LibreOffice txt output empty')
    except Exception as exc:
        return _result('libreoffice', error=str(exc))
    finally:
        try:
            for name in os.listdir(out_dir):
                try:
                    os.remove(os.path.join(out_dir, name))
                except Exception:
                    pass
            os.rmdir(out_dir)
        except Exception:
            pass


def _parse_office_file(
    file_path,
    *,
    tessdata_prefix='',
    ocr_enabled=True,
    ocr_max_pages=50,
    image_auto_orient=True,
    image_orient_mode='exif_then_probe',
    image_orient_probe_min_chars=30,
):
    ext = normalize_extension(file_path)
    errors = []
    candidates = []

    def _try(result):
        if isinstance(result, dict):
            candidates.append(result)

    md_result = _parse_with_markitdown(file_path)
    _try(md_result)
    if md_result.get('ocr_text') and not _is_insufficient_office_text(md_result.get('ocr_text')):
        return _annotate_office_quality(md_result)
    if md_result.get('error'):
        errors.append(f"markitdown: {md_result['error']}")

    if ext == 'docx':
        docx_result = _parse_docx_python_docx(file_path)
        _try(docx_result)
        if docx_result.get('ocr_text') and not _is_insufficient_office_text(docx_result.get('ocr_text')):
            return _annotate_office_quality(docx_result)
        if docx_result.get('error'):
            errors.append(f"python-docx: {docx_result['error']}")

        xml_text, xml_err = _extract_docx_xml_text(file_path)
        if xml_text:
            _try(_result('docx_xml', ocr_text=xml_text, layout_blocks=[{'type': 'docx_xml', 'text': xml_text[:20000]}]))
        elif xml_err:
            errors.append(f"docx-xml: {xml_err}")

        img_text, img_err = _parse_docx_embedded_images(
            file_path,
            tessdata_prefix=tessdata_prefix,
            ocr_enabled=ocr_enabled,
        )
        if img_text:
            _try(_result(
                'docx_image_ocr',
                ocr_text=img_text,
                layout_blocks=[{'type': 'docx_image_ocr', 'text': img_text[:50000]}],
            ))
        elif img_err and img_err != 'no embedded images':
            errors.append(f"docx-images: {img_err}")

        pdf_text, pdf_err = _parse_docx_word_export_pdf(
            file_path,
            tessdata_prefix=tessdata_prefix,
            ocr_enabled=ocr_enabled,
            ocr_max_pages=ocr_max_pages,
        )
        if pdf_text:
            _try(_result(
                'docx_word_pdf_ocr',
                ocr_text=pdf_text,
                layout_blocks=[{'type': 'docx_word_pdf_ocr', 'text': pdf_text[:50000]}],
            ))
        elif pdf_err:
            errors.append(f"docx-word-pdf: {pdf_err}")
    elif ext == 'doc':
        word_result = _parse_legacy_doc_word_com(file_path)
        if word_result.get('ocr_text'):
            _agent_debug_log(
                'doc_parse_engine.py:_parse_office_file',
                'word-com fallback success',
                {'ext': ext, 'engine': 'word-com'},
                hypothesis_id='H2',
            )
            return word_result
        if word_result.get('error'):
            errors.append(f"word-com: {word_result['error']}")
        lo_result = _parse_legacy_doc_libreoffice(file_path)
        if lo_result.get('ocr_text'):
            _agent_debug_log(
                'doc_parse_engine.py:_parse_office_file',
                'libreoffice fallback success',
                {'ext': ext, 'engine': 'libreoffice'},
                hypothesis_id='H2',
            )
            return lo_result
        if lo_result.get('error'):
            errors.append(f"libreoffice: {lo_result['error']}")

    best = _pick_richer_office_result(candidates)
    if best and best.get('ocr_text'):
        return _annotate_office_quality(best)

    detail = '; '.join(errors) if errors else 'Office 文档解析失败'
    hint = (
        '建议：pip install -r requirements.txt（含 markitdown[docx]、python-docx）；'
        'legacy .doc 在 Windows 需安装 Microsoft Word 与 pywin32，或安装 LibreOffice 并设置 LIBREOFFICE_PATH；'
        '扫描件请优先上传 PDF/图片'
    )
    return _result('office_failed', error=f'{detail}。{hint}')


def _parse_with_mineru(file_path, service_url, timeout_sec):
    if not service_url or httpx is None:
        return None
    url = service_url.rstrip('/') + '/parse'
    try:
        with open(file_path, 'rb') as fp:
            files = {'file': (os.path.basename(file_path), fp)}
            with httpx.Client(timeout=timeout_sec) as client:
                resp = client.post(url, files=files)
        if resp.status_code >= 400:
            return _result('mineru', error=f'HTTP {resp.status_code}: {resp.text[:500]}')
        payload = resp.json()
        data = payload.get('data') if isinstance(payload, dict) else payload
        if not isinstance(data, dict):
            data = payload if isinstance(payload, dict) else {}
        ocr_text = data.get('ocr_text') or data.get('markdown') or data.get('text') or ''
        layout = data.get('layout_blocks') or data.get('blocks') or []
        return _result(
            'mineru',
            ocr_text=str(ocr_text).strip(),
            layout_blocks=layout if isinstance(layout, list) else [],
            error='' if ocr_text else 'mineru returned empty',
        )
    except Exception as exc:
        return _result('mineru', error=str(exc))


def _pdf_page_count(file_path):
    try:
        import fitz
        doc = fitz.open(file_path)
        n = doc.page_count
        doc.close()
        return n
    except Exception:
        return None


def _parse_pdf_file(
    file_path,
    *,
    mineru_url='',
    mineru_timeout=300,
    pdf_engine='auto',
    ocr_enabled=True,
    ocr_max_pages=50,
    tessdata_prefix='',
    extract_tables_raw=False,
):
    errors = []
    page_count = _pdf_page_count(file_path)
    tables_raw = []
    max_pages = int(ocr_max_pages or 50)

    if extract_tables_raw:
        try:
            from app.doc_table_extract import extract_raw_tables_pdfplumber
            tables_raw = extract_raw_tables_pdfplumber(file_path, max_pages=max_pages or 200)
        except Exception:
            tables_raw = []

    if pdf_engine in ('auto', 'mineru') and mineru_url:
        mineru_result = _parse_with_mineru(file_path, mineru_url, mineru_timeout)
        if mineru_result and mineru_result.get('ocr_text'):
            if tables_raw and not mineru_result.get('tables_raw'):
                mineru_result['tables_raw'] = tables_raw
            if page_count is not None:
                mineru_result['page_count'] = page_count
            return mineru_result
        if mineru_result and mineru_result.get('error'):
            errors.append(f"MinerU: {mineru_result.get('error')}")

    text, text_engine = _extract_pdf_text_layer(file_path)
    if text:
        return _result(
            text_engine,
            ocr_text=text,
            layout_blocks=[{'type': 'page_text', 'text': text[:50000]}],
            tables_raw=tables_raw if tables_raw else None,
            page_count=page_count,
        )

    # 扫描件不走 MarkItDown（避免 numpy/pandas 冲突且对扫描件无效）
    if ocr_enabled:
        ocr_text, ocr_err = ocr_pdf_scanned(
            file_path,
            max_pages=ocr_max_pages,
            tessdata_prefix=tessdata_prefix,
            ocr_enabled=True,
        )
        if ocr_text:
            return _result(
                'pymupdf_ocr',
                ocr_text=ocr_text,
                layout_blocks=[{'type': 'ocr_text', 'text': ocr_text[:50000]}],
                tables_raw=tables_raw if tables_raw else None,
                page_count=page_count,
            )
        if ocr_err:
            errors.append(f"OCR: {ocr_err}")

    detail = '; '.join(errors) if errors else '未能从 PDF 提取文本'
    return _result(
        'pdf_failed',
        error=(
            f'PDF 解析失败（多为扫描件）：{detail}。'
            '建议：1) 安装 Tesseract-OCR 及 chi_sim 语言包；'
            '2) pip install pymupdf pdfplumber pdfminer.six markitdown[pdf]；'
            '3) 或配置 MINERU_SERVICE_URL 使用 MinerU 侧车'
        ),
    )


def _parse_image_file(
    file_path,
    *,
    mineru_url='',
    mineru_timeout=300,
    pdf_engine='auto',
    ocr_enabled=True,
    tessdata_prefix='',
    image_auto_orient=True,
    image_orient_mode='exif_then_probe',
    image_orient_probe_min_chars=30,
):
    errors = []
    orient_meta = {}
    work_path = file_path
    cleanup = []

    if image_auto_orient and str(image_orient_mode or '').strip().lower() != 'off':
        try:
            work_path, orient_meta, cleanup = prepare_image_for_ocr(
                file_path,
                auto_orient=True,
                orient_mode=image_orient_mode,
                probe_min_chars=image_orient_probe_min_chars,
                tessdata_prefix=tessdata_prefix,
            )
        except Exception as exc:
            errors.append(f'orient: {exc}')
            work_path = file_path

    try:
        if pdf_engine in ('auto', 'mineru') and mineru_url:
            mineru_result = _parse_with_mineru(work_path, mineru_url, mineru_timeout)
            if mineru_result and mineru_result.get('ocr_text'):
                if orient_meta:
                    mineru_result['image_orientation'] = orient_meta
                return mineru_result
            if mineru_result and mineru_result.get('error'):
                errors.append(f"MinerU: {mineru_result.get('error')}")

        if ocr_enabled:
            ocr_text, ocr_err, ocr_orient = ocr_image_on_path(
                work_path,
                tessdata_prefix=tessdata_prefix,
                probe_min_chars=image_orient_probe_min_chars,
                orient_meta=orient_meta,
            )
            merged_orient = {**(orient_meta or {}), **(ocr_orient or {})}
            if ocr_text:
                engine = merged_orient.get('engine') or 'pymupdf_ocr'
                return _result(
                    engine,
                    ocr_text=ocr_text,
                    layout_blocks=[{'type': 'ocr_text', 'text': ocr_text[:50000]}],
                    image_orientation=merged_orient or None,
                )
            if ocr_err:
                errors.append(f"OCR: {ocr_err}")
        elif not ocr_enabled:
            errors.append('OCR disabled')

        detail = '; '.join(errors) if errors else '未能从图片提取文本'
        return _result(
            'image_failed',
            error=(
                f'图片解析失败：{detail}。'
                '建议：1) 安装 Tesseract-OCR 及 chi_sim；'
                '2) pip install rapidocr-onnxruntime；'
                '3) 或配置 MINERU_SERVICE_URL'
            ),
            image_orientation=orient_meta or None,
        )
    finally:
        if orient_meta.get('work_path_is_temp') and cleanup:
            for p in cleanup:
                try:
                    if p and os.path.isfile(p):
                        os.remove(p)
                except Exception:
                    pass


def parse_single_file(
    file_path,
    *,
    mineru_url='',
    mineru_timeout=300,
    pdf_engine='auto',
    ocr_enabled=True,
    ocr_max_pages=50,
    tessdata_prefix='',
    extract_tables_raw=False,
    image_auto_orient=True,
    image_orient_mode='exif_then_probe',
    image_orient_probe_min_chars=30,
):
    ext = normalize_extension(file_path)
    started = time.time()
    magic_err = _validate_file_content(file_path, ext) if ext in ('pdf', 'docx') else ''
    if magic_err:
        return _result('invalid_file', error=magic_err, duration_sec=0)

    def _finalize(result):
        result['duration_sec'] = round(time.time() - started, 3)
        return result

    if ext in OFFICE_EXTENSIONS:
        return _finalize(_parse_office_file(
            file_path,
            tessdata_prefix=tessdata_prefix,
            ocr_enabled=ocr_enabled,
            ocr_max_pages=ocr_max_pages,
            image_auto_orient=image_auto_orient,
            image_orient_mode=image_orient_mode,
            image_orient_probe_min_chars=image_orient_probe_min_chars,
        ))

    if ext == 'pdf':
        return _finalize(_parse_pdf_file(
            file_path,
            mineru_url=mineru_url,
            mineru_timeout=mineru_timeout,
            pdf_engine=pdf_engine,
            ocr_enabled=ocr_enabled,
            ocr_max_pages=ocr_max_pages,
            tessdata_prefix=tessdata_prefix,
            extract_tables_raw=extract_tables_raw,
        ))

    if ext in IMAGE_EXTENSIONS:
        return _finalize(_parse_image_file(
            file_path,
            mineru_url=mineru_url,
            mineru_timeout=mineru_timeout,
            pdf_engine=pdf_engine,
            ocr_enabled=ocr_enabled,
            tessdata_prefix=tessdata_prefix,
            image_auto_orient=image_auto_orient,
            image_orient_mode=image_orient_mode,
            image_orient_probe_min_chars=image_orient_probe_min_chars,
        ))

    return _finalize(_result('unsupported', error=f'不支持的文件类型: {ext or "(无扩展名)"}'))


def extract_zip_files(zip_path, target_dir):
    extracted = []
    os.makedirs(target_dir, exist_ok=True)
    with zipfile.ZipFile(zip_path, 'r') as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            base_name = os.path.basename(info.filename)
            if not base_name or base_name.startswith('.'):
                continue
            if not is_allowed_doc_file(base_name):
                continue
            safe_name = re.sub(r'[^0-9A-Za-z\u4e00-\u9fff._-]+', '_', base_name)
            out_path = os.path.join(target_dir, safe_name)
            with zf.open(info) as src, open(out_path, 'wb') as dst:
                dst.write(src.read())
            extracted.append(out_path)
    return extracted


def parse_files_parallel(
    file_paths,
    *,
    max_workers=8,
    mineru_url='',
    mineru_timeout=300,
    pdf_engine='auto',
    ocr_enabled=True,
    ocr_max_pages=50,
    tessdata_prefix='',
    stop_checker=None,
):
    results = {}

    def _one(path):
        if callable(stop_checker) and stop_checker():
            return path, _result('stopped', error='Task stopped')
        return path, parse_single_file(
            path,
            mineru_url=mineru_url,
            mineru_timeout=mineru_timeout,
            pdf_engine=pdf_engine,
            ocr_enabled=ocr_enabled,
            ocr_max_pages=ocr_max_pages,
            tessdata_prefix=tessdata_prefix,
        )

    workers = max(1, min(int(max_workers or 8), len(file_paths) or 1))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_one, p) for p in file_paths]
        for fut in as_completed(futures):
            path, payload = fut.result()
            results[path] = payload
    return results


def dumps_json_safe(value):
    try:
        return json.dumps(value, ensure_ascii=False)
    except Exception:
        return '{}'
