#!/usr/bin/env python3
"""Bounded, local PDF-to-OCR capture. Run inside the documented network-disabled container."""
import argparse
import csv
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
import time

MAX_BYTES = 10_485_760
MAX_PAGES = 25
MAX_CHARACTERS = 500_000
MAX_DIMENSION = 3500
TESSDATA = Path("/usr/share/tesseract-ocr/5/tessdata")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def run(command, timeout=90):
    # Neither subprocess invokes a shell nor does the PDF provide command arguments.
    result = subprocess.run(command, capture_output=True, timeout=timeout, check=False)
    if result.returncode or len(result.stdout) > 8_000_000 or len(result.stderr) > 1_000_000:
        raise ValueError("Local OCR dependency failed or exceeded its output limit")
    return result.stdout.decode("utf-8", errors="strict")


def parse_tsv(tsv, width, height):
    words, text, previous = [], "", None
    reader = csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE)
    expected = {"level", "page_num", "block_num", "par_num", "line_num", "word_num",
                "left", "top", "width", "height", "conf", "text"}
    if set(reader.fieldnames or []) != expected:
        raise ValueError("Invalid OCR TSV header")
    for row in reader:
        if None in row or any(v is None for v in row.values()):
            raise ValueError("Invalid OCR TSV row")
        if row["level"] != "5" or not row["text"].strip():
            continue
        word = row["text"]
        if len(word) > 500 or any(ord(c) < 32 for c in word):
            raise ValueError("Invalid OCR token")
        confidence = float(row["conf"])
        x, y, w, h = (int(row[k]) for k in ("left", "top", "width", "height"))
        if (not math.isfinite(confidence) or not 0 <= confidence <= 100 or
                min(x, y, w, h) < 0 or w == 0 or h == 0 or x + w > width or y + h > height):
            raise ValueError("Invalid OCR coordinates or confidence")
        line = tuple(int(row[k]) for k in ("block_num", "par_num", "line_num"))
        if words:
            text += " " if line == previous else "\n"
        words.append({"text": word, "start": len(text), "confidence": confidence,
                      "box": [x, y, w, h]})
        text += word
        previous = line
        if len(text) > MAX_CHARACTERS:
            raise ValueError("OCR character limit exceeded")
    return text, words


def pdf_pages(info):
    match = re.search(r"^Pages:\s+(\d+)\s*$", info, re.MULTILINE)
    if not match or not 1 <= int(match[1]) <= MAX_PAGES:
        raise ValueError("PDF page count outside the local evaluation limit")
    if re.search(r"^Encrypted:\s+yes", info, re.MULTILINE):
        raise ValueError("Encrypted PDFs are not supported by this evaluation")
    return int(match[1])


def capture(source, expected_sha, destination, language, page_segmentation_mode=3):
    started = time.monotonic()
    if language not in {"spa", "eng"} or page_segmentation_mode not in {3, 6, 11} or not re.fullmatch(r"[0-9a-f]{64}", expected_sha):
        raise ValueError("Unsupported language or snapshot hash")
    if not source.is_file() or not 1 <= source.stat().st_size <= MAX_BYTES:
        raise ValueError("Missing or oversized source PDF")
    raw = source.read_bytes()
    if len(raw) > MAX_BYTES or sha(raw) != expected_sha:
        raise ValueError("PDF snapshot hash mismatch")
    if destination.exists():
        raise ValueError("Output already exists; preserve the previous observation")
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".ocr-", dir=destination.parent))
    try:
        # Work on the bytes we verified, even if a mounted source subsequently changes.
        local_pdf = staging / "source.pdf"
        local_pdf.write_bytes(raw)
        count = pdf_pages(run(["pdfinfo", str(local_pdf)], timeout=30))
        version = run(["tesseract", "--version"], timeout=15).splitlines()[0]
        packages = run(["dpkg-query", "-W", "-f=${Package}=${Version}\n", "poppler-utils",
                        "tesseract-ocr", "tesseract-ocr-eng", "tesseract-ocr-spa"], timeout=15)
        language_hash = sha((TESSDATA / (language + ".traineddata")).read_bytes())
        pages, document_text = [], ""
        for number in range(1, count + 1):
            prefix = staging / ("page-%03d" % number)
            run(["pdftoppm", "-f", str(number), "-l", str(number), "-singlefile", "-png",
                 "-r", "300", "-scale-to", str(MAX_DIMENSION), str(local_pdf), str(prefix)])
            png = prefix.with_suffix(".png").read_bytes()
            if len(png) < 24 or len(png) > 30_000_000 or png[:8] != b"\x89PNG\r\n\x1a\n" or png[12:16] != b"IHDR":
                raise ValueError("Invalid or oversized page image")
            width, height = struct.unpack(">II", png[16:24])
            if min(width, height) < 1 or max(width, height) > MAX_DIMENSION:
                raise ValueError("Page raster exceeds the configured pixel limit")
            tsv = run(["tesseract", str(prefix.with_suffix(".png")), "stdout", "-l", language,
                       "--oem", "1", "--psm", str(page_segmentation_mode), "tsv"])
            prefix.with_suffix(".tsv").write_text(tsv, encoding="utf-8")
            text, words = parse_tsv(tsv, width, height)
            if pages:
                document_text += "\n\n"
            offset = len(document_text)
            document_text += text
            if len(document_text) > MAX_CHARACTERS:
                raise ValueError("OCR document character limit exceeded")
            page = {"number": number, "text": text, "start": offset,
                    "textSha256": sha(text.encode("utf-8")), "imageFile": prefix.name + ".png",
                    "imageSha256": sha(png), "tsvSha256": sha(tsv.encode("utf-8")),
                    "width": width, "height": height, "words": words,
                    "meaningfulCharacters": sum(c.isalnum() for c in text),
                    "meanWordConfidence": round(sum(w["confidence"] for w in words) / len(words), 3) if words else None,
                    "lowConfidenceWords": sum(w["confidence"] < 80 for w in words)}
            pages.append(page)
            if sum(len(p["words"]) for p in pages) > 30_000:
                raise ValueError("OCR word limit exceeded")
            print(json.dumps({"page": number, "of": count, "characters": len(text)}), flush=True)
        result = {"schemaVersion": "local-pdf-ocr-v1", "sourceSha256": expected_sha,
                  "engine": version, "packages": packages.strip().splitlines(),
                  "language": language, "languageDataSha256": language_hash,
                  "settings": {"requestedDpi": 300, "maximumDimension": MAX_DIMENSION,
                               "pageSegmentationMode": page_segmentation_mode, "ocrEngineMode": 1},
                  "pageCount": count, "text": document_text,
                  "textSha256": sha(document_text.encode("utf-8")), "pages": pages,
                  "elapsedSeconds": round(time.monotonic() - started, 3),
                  "editorialReviewRequired": True, "liveLanguageModelEvaluated": False,
                  "deploymentAuthorized": False}
        encoded = (json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        if len(encoded) > 8_000_000:
            raise ValueError("OCR evidence size limit exceeded")
        (staging / "ocr.json").write_bytes(encoded)
        # PDF remains in the source archive; output contains derived evidence only.
        local_pdf.unlink()
        os.rename(staging, destination)
        return result
    except BaseException:
        shutil.rmtree(staging)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--language", choices=["spa", "eng"], required=True)
    parser.add_argument("--psm", type=int, choices=[3, 6, 11], default=3)
    args = parser.parse_args()
    try:
        result = capture(args.input, args.sha256, args.output, args.language, args.psm)
        print(json.dumps({"complete": True, "pages": result["pageCount"],
                          "textSha256": result["textSha256"], "editorialReviewRequired": True}))
        return 0
    except (ValueError, OSError, subprocess.TimeoutExpired):
        print(json.dumps({"complete": False, "error": "Local OCR failed; no approved output produced"}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
