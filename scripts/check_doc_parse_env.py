"""检查文件智能解析依赖是否就绪。"""
import importlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

try:
    from dotenv import load_dotenv
    load_dotenv(ROOT / '.env')
except Exception:
    pass


def check(name, fn):
    try:
        ok, msg = fn()
        status = 'OK' if ok else 'MISSING'
        print(f'[{status}] {name}: {msg}')
        return ok
    except Exception as exc:
        err = str(exc).strip().splitlines()[0] if str(exc) else repr(exc)
        print(f'[FAIL] {name}: {err}')
        return False


def _try_import(module_name):
    mod = importlib.import_module(module_name)
    return True, f'installed ({getattr(mod, "__version__", "?")})'


def _try_import_markitdown():
    import markitdown  # noqa: F401
    return True, f'installed ({getattr(markitdown, "__version__", "?")})'


def _numpy_diagnosis():
    try:
        import numpy as np
        ver = np.__version__
    except Exception as exc:
        print(f'[FAIL] numpy: {exc}')
        return
    print(f'[INFO] numpy version: {ver}')
    try:
        import pandas as pd
        print(f'[INFO] pandas version: {pd.__version__} (import ok)')
    except Exception as exc:
        print('[WARN] pandas import failed (markitdown/Excel 会受影响，PDF 文本层不受影响):')
        print(f'       {exc}')
        print('       修复建议见下方「NumPy 冲突」说明。')


def main():
    print('=== 文件智能解析依赖检查 ===\n')
    _numpy_diagnosis()
    print()

    checks = []
    checks.append(check('pypdf', lambda: _try_import('pypdf')))
    checks.append(check('pymupdf', lambda: _try_import('fitz')))
    checks.append(check('pdfplumber', lambda: _try_import('pdfplumber')))
    checks.append(check('pdfminer', lambda: _try_import('pdfminer.high_level')))
    checks.append(check('markitdown', _try_import_markitdown))

    from app.doc_parse_ocr import (
        TESSDATA_CANDIDATE_DIRS,
        _configure_tesseract_env,
        _resolve_tesseract_exe,
        tesseract_available,
    )

    tess_prefix = os.environ.get('TESSDATA_PREFIX', '').strip()
    checks.append(check(
        'tesseract',
        lambda: (
            tesseract_available(tess_prefix),
            _resolve_tesseract_exe(tess_prefix) or '请安装 Tesseract-OCR 并勾选 chi_sim 语言包',
        ),
    ))
    tess_dirs = [tess_prefix] if tess_prefix else []
    tess_dirs.extend(TESSDATA_CANDIDATE_DIRS)
    tess_found = False
    for d in tess_dirs:
        dp = Path(d)
        if not dp.is_dir():
            continue
        print(f'[INFO] tessdata: {dp}')
        chi = dp / 'chi_sim.traineddata'
        print(f'[INFO] chi_sim: {"OK" if chi.is_file() else "MISSING"}')
        tess_found = True
        _configure_tesseract_env(str(dp))
        break
    if not tess_found:
        print('[INFO] tessdata: 未找到，请在 .env 设置 TESSDATA_PREFIX（例如 D:\\ProgramData\\tessdata）')

    def _rapidocr_check():
        from rapidocr_onnxruntime import RapidOCR  # noqa: F401
        return True, 'installed'

    try:
        checks.append(check('rapidocr', _rapidocr_check))
    except Exception:
        checks.append(check('rapidocr', lambda: (False, 'pip install rapidocr-onnxruntime opencv-python-headless (可选)')))

    sample_jpg = None
    sample_dir = ROOT / 'uploads' / 'doc_parse' / '02_可行性研究报告'
    if sample_dir.is_dir():
        for p in sorted(sample_dir.glob('*.jpg')):
            sample_jpg = p
            break

    def _image_parse_smoke():
        if not sample_jpg or not sample_jpg.is_file():
            return False, 'no sample jpg under uploads/doc_parse/02_可行性研究报告'
        if not (checks[5] or checks[6]):
            return False, 'need tesseract or rapidocr for image OCR'
        from app.doc_parse_engine import parse_single_file
        parsed = parse_single_file(
            str(sample_jpg),
            mineru_url=os.environ.get('MINERU_SERVICE_URL', '').strip(),
            ocr_enabled=True,
            tessdata_prefix=os.environ.get('TESSDATA_PREFIX', '').strip(),
            image_auto_orient=True,
            image_orient_mode=os.environ.get('DOC_PARSE_IMAGE_ORIENT_MODE', 'exif_then_probe'),
        )
        n = len(parsed.get('ocr_text') or '')
        eng = parsed.get('engine') or ''
        if n > 0:
            return True, f'ocr_len={n}, engine={eng}'
        return False, parsed.get('error') or 'empty ocr_text'

    if sample_jpg:
        checks.append(check('image_ocr_smoke', _image_parse_smoke))

    print('\n---')
    core_pdf = checks[0] and checks[1] and checks[3]  # pypdf, pymupdf, pdfminer
    ocr_ready = checks[5] or checks[6]  # tesseract or rapidocr
    if core_pdf and ocr_ready:
        print('PDF 扫描件解析：核心依赖就绪。')
        if len(checks) > 7 and checks[7]:
            print('图片 jpg/png 解析：冒烟通过。')
        elif len(checks) > 7:
            print('图片解析：依赖就绪但冒烟未通过，请检查样例或方向校正配置。')
    elif core_pdf:
        print('电子版 PDF 可解析；扫描件 PDF 还需 Tesseract 或 RapidOCR/MinerU。')
    else:
        print('请先安装 PDF 相关依赖：pip install pymupdf pdfplumber pdfminer.six pypdf')
    if ocr_ready:
        print('图片格式：上传已支持；本地 OCR 需 Tesseract/RapidOCR，可选 MINERU_SERVICE_URL。')

    print("""
=== NumPy 冲突说明（若 markitdown / pandas 报错）===
原因：pip 安装了 NumPy 2.x（用户目录），而 Anaconda 自带 pandas/pyarrow 按 NumPy 1.x 编译，二者冲突。

推荐修复（在 Anaconda Prompt 中，任选一种）：

  方案1（推荐）：统一用 Conda 升级二进制包
    conda update numpy pandas pyarrow -y

  方案2：去掉用户目录里 pip 安装的 NumPy 2.x，回退用 Conda 自带版本
    D:\\Anaconda\\python.exe -m pip uninstall numpy -y
    conda install numpy pandas pyarrow -y

  方案3：仅为本项目降级 NumPy（可能影响其它 pip 包）
    D:\\Anaconda\\python.exe -m pip install "numpy<2" --user --force-reinstall

说明：扫描件 PDF 解析主要依赖 pymupdf + Tesseract，不依赖 markitdown。
Office 文档（docx/pptx）才需要 markitdown，需先解决 NumPy 冲突。
""")


if __name__ == '__main__':
    main()
