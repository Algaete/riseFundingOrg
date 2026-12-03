FROM debian:bookworm-slim@sha256:e67eeead736ff7bbe258ef088bff683635c561b1fcfefad0806c1df4ab49ce0e
RUN apt-get update \
    && apt-get install --no-install-recommends -y python3 poppler-utils tesseract-ocr tesseract-ocr-eng tesseract-ocr-spa \
    && rm -rf /var/lib/apt/lists/*
ENV OMP_THREAD_LIMIT=2 LC_ALL=C.UTF-8 PYTHONDONTWRITEBYTECODE=1
COPY ocr_document.py /tool/ocr_document.py
ENTRYPOINT ["python3", "/tool/ocr_document.py"]
