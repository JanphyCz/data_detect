FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_DISABLE_PIP_VERSION_CHECK=1
ENV PIP_DEFAULT_TIMEOUT=120

WORKDIR /app

ARG DEBIAN_MIRROR=mirrors.aliyun.com
ARG PIP_INDEX_URL=https://mirrors.aliyun.com/pypi/simple
ARG PIP_TRUSTED_HOST=mirrors.aliyun.com

# Use Aliyun Debian mirror by default to avoid slow upstream fetches on CN cloud.
RUN if [ -f /etc/apt/sources.list ]; then \
      sed -i "s|deb.debian.org|${DEBIAN_MIRROR}|g; s|security.debian.org|${DEBIAN_MIRROR}|g" /etc/apt/sources.list; \
    fi \
    && if [ -f /etc/apt/sources.list.d/debian.sources ]; then \
      sed -i "s|deb.debian.org|${DEBIAN_MIRROR}|g; s|security.debian.org|${DEBIAN_MIRROR}|g" /etc/apt/sources.list.d/debian.sources; \
    fi

# 文件解析：扫描 PDF OCR（Tesseract + 中英文语言包）；旧版 .doc 可选 LibreOffice 转换
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-chi-sim \
    tesseract-ocr-eng \
    libreoffice-writer-nogui \
    && rm -rf /var/lib/apt/lists/*

# 自动探测 tessdata 并挂到固定路径，供 TESSDATA_PREFIX 使用
RUN ln -sf "$(find /usr/share/tesseract-ocr -type d -name tessdata 2>/dev/null | head -1)" /opt/tessdata

ENV TESSDATA_PREFIX=/opt/tessdata

COPY requirements.txt ./
RUN pip install --retries 8 --timeout 120 --prefer-binary \
    -i ${PIP_INDEX_URL} --trusted-host ${PIP_TRUSTED_HOST} \
    -r requirements.txt

COPY . .

EXPOSE 16897

CMD ["python", "run_prod.py"]
