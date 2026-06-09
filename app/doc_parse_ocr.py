"""扫描件 OCR 兜底（PyMuPDF + Tesseract / RapidOCR）；单张图片含方向校正。"""

import io
import os
import re
import shutil
import tempfile
import threading

_OCR_ENGINE = None
_OCR_LOCK = threading.Lock()
# Tesseract/Leptonica 非线程安全，并行解析 PDF 扫描件时必须串行 OCR
_TESSERACT_OCR_LOCK = threading.Lock()

TESSERACT_CANDIDATE_PATHS = [
    r'D:\ProgramData\tesseract.exe',
    r'C:\Program Files\Tesseract-OCR\tesseract.exe',
    r'C:\Program Files (x86)\Tesseract-OCR\tesseract.exe',
]

TESSDATA_CANDIDATE_DIRS = [
    r'D:\ProgramData\tessdata',
    r'C:\Program Files\Tesseract-OCR\tessdata',
    r'C:\Program Files (x86)\Tesseract-OCR\tessdata',
]

_IMAGE_ORIENT_PROBE_ANGLES = (0, 90, 180, 270)
_CJK_RE = re.compile(r'[\u4e00-\u9fff]')


def _configure_tesseract_env(tessdata_prefix=''):
    prefix = str(tessdata_prefix or os.environ.get('TESSDATA_PREFIX', '')).strip()
    if prefix and os.path.isdir(prefix):
        os.environ['TESSDATA_PREFIX'] = prefix if prefix.endswith(os.sep) else prefix + os.sep
    else:
        prefix = ''
        for candidate in TESSDATA_CANDIDATE_DIRS:
            if os.path.isdir(candidate):
                os.environ['TESSDATA_PREFIX'] = candidate + os.sep
                prefix = candidate
                break
    exe = _resolve_tesseract_exe(prefix)
    if exe:
        bin_dir = os.path.dirname(os.path.abspath(exe))
        path_parts = os.environ.get('PATH', '').split(os.pathsep)
        if bin_dir and bin_dir not in path_parts:
            os.environ['PATH'] = bin_dir + os.pathsep + os.environ.get('PATH', '')
    return prefix


def _ocr_with_pymupdf_tesseract(file_path, *, max_pages=50, tessdata_prefix='', languages='chi_sim+eng'):
    try:
        import fitz
    except Exception as exc:
        return '', f'pymupdf not installed: {exc}'

    _configure_tesseract_env(tessdata_prefix)
    parts = []
    errors = []
    with _TESSERACT_OCR_LOCK:
        try:
            doc = fitz.open(file_path)
            page_count = min(len(doc), max(1, int(max_pages or 50)))
            for idx in range(page_count):
                page = doc[idx]
                try:
                    tp = page.get_textpage_ocr(dpi=200, full=True, language=languages)
                    text = (tp.extractText() or '').strip()
                    if text:
                        parts.append(text)
                except Exception as page_exc:
                    errors.append(f'page{idx + 1}:{page_exc}')
            doc.close()
        except Exception as exc:
            return '', str(exc)

    merged = '\n\n'.join(parts).strip()
    if merged:
        return merged, ''
    hint = errors[0] if errors else 'Tesseract OCR unavailable'
    if 'Tesseract is not installed' in hint or 'tessdata' in hint.lower():
        hint = (
            '扫描件 OCR 需要安装 Tesseract-OCR（含中文 chi_sim 语言包），'
            '或配置 MINERU_SERVICE_URL / 安装 rapidocr-onnxruntime'
        )
    return '', hint


def _get_rapidocr_engine():
    global _OCR_ENGINE
    if _OCR_ENGINE is not None:
        return _OCR_ENGINE
    with _OCR_LOCK:
        if _OCR_ENGINE is not None:
            return _OCR_ENGINE
        try:
            from rapidocr_onnxruntime import RapidOCR
            _OCR_ENGINE = RapidOCR()
        except Exception:
            _OCR_ENGINE = False
    return _OCR_ENGINE


def _ocr_with_rapidocr(file_path, *, max_pages=30):
    engine = _get_rapidocr_engine()
    if not engine:
        return '', 'rapidocr-onnxruntime not available'

    try:
        import fitz
        import numpy as np
        from PIL import Image
    except Exception as exc:
        return '', str(exc)

    parts = []
    try:
        doc = fitz.open(file_path)
        page_count = min(len(doc), max(1, int(max_pages or 30)))
        for idx in range(page_count):
            page = doc[idx]
            pix = page.get_pixmap(dpi=150)
            img = Image.open(io.BytesIO(pix.tobytes('png')))
            result, _ = engine(np.array(img))
            if result:
                parts.append('\n'.join(str(line[1]) for line in result if len(line) > 1))
        doc.close()
    except Exception as exc:
        return '', str(exc)

    return '\n\n'.join(parts).strip(), ''


def _ocr_with_rapidocr_pil(img):
    """对 PIL 图像做 RapidOCR（用于方向探测，不经过 fitz）。"""
    engine = _get_rapidocr_engine()
    if not engine:
        return ''
    try:
        import numpy as np
        result, _ = engine(np.array(img))
        if not result:
            return ''
        return '\n'.join(str(line[1]) for line in result if len(line) > 1).strip()
    except Exception:
        return ''


def _score_ocr_text(text):
    text = (text or '').strip()
    if not text:
        return 0.0
    cjk = len(_CJK_RE.findall(text))
    alnum = sum(1 for ch in text if ch.isalnum())
    return float(cjk) * 2.0 + float(alnum) + min(len(text), 500) * 0.05


def _cjk_count(text):
    return len(_CJK_RE.findall(text or ''))


def _load_pil_image(file_path):
    from PIL import Image
    with Image.open(file_path) as img:
        return img.convert('RGB')


def _resize_for_probe(img, max_side=1200):
    w, h = img.size
    longest = max(w, h)
    if longest <= max_side:
        return img
    scale = max_side / float(longest)
    from PIL import Image
    return img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)


def _save_work_image(img, base_path, tag='oriented'):
    root, _ = os.path.splitext(base_path)
    fd, out_path = tempfile.mkstemp(
        prefix=os.path.basename(root) + f'_{tag}_',
        suffix='.jpg',
        dir=os.path.dirname(os.path.abspath(base_path)) or None,
    )
    os.close(fd)
    img.save(out_path, format='JPEG', quality=92)
    return out_path


def _apply_exif_transpose(img):
    from PIL import ImageOps
    try:
        corrected = ImageOps.exif_transpose(img)
        if corrected is None:
            return img, False, ''
        changed = corrected.size != img.size or id(corrected) != id(img)
        # exif_transpose may return new image even when no EXIF
        try:
            if not changed and hasattr(img, 'getexif'):
                exif = img.getexif() or {}
                orient = exif.get(274)  # Orientation tag
                changed = orient is not None and orient != 1
        except Exception:
            pass
        return corrected, changed, 'exif_transpose' if changed else ''
    except Exception:
        return img, False, ''


def _rotate_pil(img, degrees):
    if not degrees or int(degrees) % 360 == 0:
        return img
    # Tesseract OSD「Rotate」为顺时针角度；PIL.rotate 正角为逆时针
    return img.rotate(-int(degrees) % 360, expand=True)


def _detect_orientation_osd(file_path, *, tessdata_prefix=''):
    """Tesseract OSD：返回建议顺时针旋转角度 (0/90/180/270) 与置信度。"""
    if not tesseract_available(tessdata_prefix):
        return None, 0.0, 'tesseract_unavailable'
    _configure_tesseract_env(tessdata_prefix)
    try:
        import pytesseract
        from PIL import Image
        with _TESSERACT_OCR_LOCK:
            with Image.open(file_path) as img:
                rgb = img.convert('RGB')
                osd = pytesseract.image_to_osd(rgb, output_type=pytesseract.Output.DICT)
        rotate = int(osd.get('rotate') or 0) % 360
        conf = float(osd.get('orientation_conf') or osd.get('orientation_confidence') or 0)
        return rotate, conf, 'tesseract_osd'
    except ImportError:
        pass
    except Exception:
        pass

    exe = _resolve_tesseract_exe(tessdata_prefix)
    if not exe:
        return None, 0.0, 'tesseract_unavailable'
    try:
        import subprocess
        with _TESSERACT_OCR_LOCK:
            proc = subprocess.run(
                [exe, file_path, 'osd', '-', '--psm', '0'],
                capture_output=True,
                text=True,
                timeout=60,
            )
        if proc.returncode != 0:
            return None, 0.0, 'osd_failed'
        text = proc.stdout or ''
        rotate_m = re.search(r'Rotate:\s*(\d+)', text)
        conf_m = re.search(r'Orientation confidence:\s*([\d.]+)', text)
        if not rotate_m:
            return None, 0.0, 'osd_parse_failed'
        rotate = int(rotate_m.group(1)) % 360
        conf = float(conf_m.group(1)) if conf_m else 0.0
        return rotate, conf, 'tesseract_osd_cli'
    except Exception as exc:
        return None, 0.0, str(exc)


def _probe_best_rotation(img):
    """对 EXIF 校正后的图在 0/90/180/270 中选中文最多的方向（避免拉丁噪声误判）。"""
    probe_img = _resize_for_probe(img)
    scored = []
    for angle in _IMAGE_ORIENT_PROBE_ANGLES:
        candidate = _rotate_pil(probe_img, angle) if angle else probe_img
        text = _ocr_with_rapidocr_pil(candidate)
        cjk = _cjk_count(text)
        scored.append({
            'angle': angle,
            'cjk': cjk,
            'len': len((text or '').strip()),
            'score': float(cjk) * 50.0 + min(len((text or '').strip()), 300),
        })
    if not scored:
        return 0, 'probe_skipped'
    zero_cjk = next((item['cjk'] for item in scored if item['angle'] == 0), 0)
    best = max(scored, key=lambda item: (item['cjk'], item['score']))
    best_angle = int(best['angle'])
    best_cjk = int(best['cjk'])
    if best_angle == 0:
        return 0, 'rapidocr_probe'
    # 仅当旋转后中文明显多于 EXIF 校正后的 0° 才采纳（防止误旋 90° 产生拉丁乱码）
    margin_ok = best_cjk >= max(int(zero_cjk * 1.25), zero_cjk + 12)
    threshold_ok = best_cjk >= 20
    if margin_ok and threshold_ok:
        return best_angle, 'rapidocr_probe'
    return 0, 'rapidocr_probe_rejected'


def prepare_image_for_ocr(
    file_path,
    *,
    auto_orient=True,
    orient_mode='exif_then_probe',
    probe_min_chars=30,
    tessdata_prefix='',
):
    """
    返回 (work_path, orient_meta, cleanup_paths)。
    work_path 可能与原路径相同（无需写临时文件时）。
    """
    orient_meta = {
        'exif_applied': False,
        'detected_angle': 0,
        'method': '',
        'work_path_is_temp': False,
    }
    cleanup_paths = []
    mode = str(orient_mode or 'exif_then_probe').strip().lower()
    if not auto_orient or mode == 'off':
        return file_path, orient_meta, cleanup_paths

    try:
        img = _load_pil_image(file_path)
    except Exception as exc:
        orient_meta['error'] = str(exc)
        return file_path, orient_meta, cleanup_paths

    img, exif_changed, exif_method = _apply_exif_transpose(img)
    if exif_changed:
        orient_meta['exif_applied'] = True
        orient_meta['method'] = exif_method

    rotate_osd = 0
    osd_conf = 0.0
    if mode in ('exif_then_probe', 'exif_then_osd', 'osd'):
        # 先落盘供 OSD 使用
        tmp_exif = _save_work_image(img, file_path, tag='exif')
        cleanup_paths.append(tmp_exif)
        try:
            osd_rotate, osd_conf, osd_method = _detect_orientation_osd(
                tmp_exif,
                tessdata_prefix=tessdata_prefix,
            )
            if osd_rotate and osd_conf >= 1.0:
                rotate_osd = osd_rotate
                orient_meta['method'] = osd_method
                orient_meta['osd_confidence'] = osd_conf
        except Exception:
            pass
        if rotate_osd:
            img = _rotate_pil(img, rotate_osd)
            orient_meta['detected_angle'] = rotate_osd

    probe_angle = 0
    need_probe = mode in ('exif_then_probe', 'probe') and (
        not rotate_osd or osd_conf < 1.0
    )
    if need_probe:
        probe_angle, probe_method = _probe_best_rotation(img)
        if probe_angle:
            img = _rotate_pil(img, probe_angle)
            orient_meta['detected_angle'] = probe_angle
            orient_meta['method'] = (
                f"{orient_meta.get('method')}+{probe_method}" if orient_meta.get('method') else probe_method
            )

    content_rotated = bool(rotate_osd or probe_angle)
    must_save = exif_changed or content_rotated
    if must_save or cleanup_paths:
        work_path = _save_work_image(img, file_path, tag='work')
        cleanup_paths.append(work_path)
        orient_meta['work_path_is_temp'] = True
        # 删除中间 exif 临时文件，保留 work
        for p in list(cleanup_paths):
            if p != work_path and os.path.isfile(p):
                try:
                    os.remove(p)
                except Exception:
                    pass
        cleanup_paths = [work_path]
        return work_path, orient_meta, cleanup_paths

    return file_path, orient_meta, cleanup_paths


def _cleanup_paths(paths):
    for p in paths or []:
        try:
            if p and os.path.isfile(p):
                os.remove(p)
        except Exception:
            pass


def ocr_image_on_path(
    work_path,
    *,
    tessdata_prefix='',
    probe_min_chars=30,
    orient_meta=None,
):
    """对已校正路径执行 OCR，返回 (text, error, orient_meta)。"""
    meta = dict(orient_meta or {})
    text, err = _ocr_with_pymupdf_tesseract(
        work_path,
        max_pages=1,
        tessdata_prefix=tessdata_prefix,
    )
    if text and len(text.strip()) >= int(probe_min_chars or 30):
        meta['engine'] = 'pymupdf_ocr'
        return text, '', meta

    text2, rapid_err = _ocr_with_rapidocr(work_path, max_pages=1)
    if text2:
        meta['engine'] = 'rapidocr'
        return text2, '', meta

    if text:
        meta['engine'] = 'pymupdf_ocr'
        return text, '', meta
    if err:
        return '', err, meta
    return '', rapid_err or 'OCR failed', meta


def ocr_image_file(
    file_path,
    *,
    tessdata_prefix='',
    ocr_enabled=True,
    auto_orient=True,
    orient_mode='exif_then_probe',
    probe_min_chars=30,
    prepared_path=None,
    prepared_orient_meta=None,
    prepared_cleanup=None,
):
    """
    单张图片 OCR。返回 (text, error, orient_meta)。
    若已调用 prepare_image_for_ocr，可传入 prepared_path 避免重复校正。
    """
    if not ocr_enabled:
        return '', 'OCR disabled', {}

    cleanup = list(prepared_cleanup or [])
    if prepared_path:
        work_path = prepared_path
        orient_meta = dict(prepared_orient_meta or {})
    else:
        work_path, orient_meta, cleanup = prepare_image_for_ocr(
            file_path,
            auto_orient=auto_orient,
            orient_mode=orient_mode,
            probe_min_chars=probe_min_chars,
            tessdata_prefix=tessdata_prefix,
        )
    try:
        text, err, meta = ocr_image_on_path(
            work_path,
            tessdata_prefix=tessdata_prefix,
            probe_min_chars=probe_min_chars,
            orient_meta=orient_meta,
        )
        # 误旋转时回退：仅 EXIF 校正不再叠加探测角
        if (
            orient_meta.get('detected_angle')
            and _cjk_count(text) < 20
            and str(orient_meta.get('method') or '').find('rapidocr_probe') >= 0
        ):
            wp_exif, meta_exif, cleanup_exif = prepare_image_for_ocr(
                file_path,
                auto_orient=True,
                orient_mode='exif_only',
                probe_min_chars=probe_min_chars,
                tessdata_prefix=tessdata_prefix,
            )
            try:
                text2, err2, meta2 = ocr_image_on_path(
                    wp_exif,
                    tessdata_prefix=tessdata_prefix,
                    probe_min_chars=probe_min_chars,
                    orient_meta=meta_exif,
                )
                if _cjk_count(text2) > _cjk_count(text):
                    text, err, meta = text2, err2, meta2
                    orient_meta = meta_exif
            finally:
                if meta_exif.get('work_path_is_temp'):
                    _cleanup_paths(cleanup_exif)
        return text, err, meta
    finally:
        if orient_meta.get('work_path_is_temp'):
            _cleanup_paths(cleanup)


def ocr_pdf_scanned(file_path, *, max_pages=50, tessdata_prefix='', ocr_enabled=True):
    if not ocr_enabled:
        return '', 'OCR disabled'

    text, err = _ocr_with_pymupdf_tesseract(
        file_path,
        max_pages=max_pages,
        tessdata_prefix=tessdata_prefix,
    )
    if text:
        return text, ''

    text, rapid_err = _ocr_with_rapidocr(file_path, max_pages=max_pages)
    if text:
        return text, ''

    if err:
        return '', err
    return '', rapid_err or 'OCR failed'


def _resolve_tesseract_exe(tessdata_prefix=''):
    if shutil.which('tesseract'):
        return shutil.which('tesseract')
    prefix = str(tessdata_prefix or os.environ.get('TESSDATA_PREFIX', '')).strip()
    if prefix:
        base = prefix.rstrip('\\/')
        for exe in (
            os.path.join(base, 'tesseract.exe'),
            os.path.join(os.path.dirname(base), 'tesseract.exe'),
        ):
            if os.path.isfile(exe):
                return exe
    for candidate in TESSERACT_CANDIDATE_PATHS:
        if os.path.isfile(candidate):
            return candidate
    return ''


def tesseract_available(tessdata_prefix=''):
    return bool(_resolve_tesseract_exe(tessdata_prefix))
