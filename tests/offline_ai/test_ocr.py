import copy
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/offline_ai"))
import ocr_review as review_tool
import run_ocr
from ocr import ocr_document as ocr

HEADER = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"


def tsv(words):
    return HEADER + "".join(f"5\t1\t1\t1\t1\t{n}\t{n * 60}\t10\t50\t20\t95.5\t{word}\n"
                            for n, word in enumerate(words, 1))


def png():
    def chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1000, 50, 8, 0, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress((b"\0" + b"\xff" * 1000) * 50)) + chunk(b"IEND", b""))


class OcrBoundaryTests(unittest.TestCase):
    def test_literal_quotes_and_unicode_offsets_are_preserved(self):
        text, words = ocr.parse_tsv(tsv(["📄", '"Local"', "evidence"]), 1000, 50)
        self.assertEqual('📄 "Local" evidence', text)
        self.assertEqual(2, words[1]["start"])

    def test_invalid_confidence_and_coordinates_are_rejected(self):
        original = tsv(["evidence"])
        for value in [original.replace("95.5", "NaN"), original.replace("95.5", "101"),
                      original.replace("\t60\t10\t", "\t-1\t10\t"),
                      original.replace("\t60\t10\t", "\t999\t10\t")]:
            with self.assertRaises(ValueError):
                ocr.parse_tsv(value, 1000, 50)

    def test_malformed_tsv_and_empty_pages_are_distinguished(self):
        self.assertEqual(("", []), ocr.parse_tsv(HEADER, 1000, 50))
        with self.assertRaises(ValueError):
            ocr.parse_tsv("not tsv", 1000, 50)
        with self.assertRaises(ValueError):
            ocr.parse_tsv(tsv(["word"]).rstrip("\n") + "\textra\n", 1000, 50)

    def test_page_limits_and_encryption_are_enforced(self):
        self.assertEqual(20, ocr.pdf_pages("Pages: 20\nEncrypted: no\n"))
        for info in ["Pages: 0\n", "Pages: 26\n", "Pages: 2\nEncrypted: yes\n", "Pages: no\n"]:
            with self.assertRaises(ValueError):
                ocr.pdf_pages(info)

    def test_wrong_pdf_hash_stops_before_ocr(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "test.pdf")
            path.write_bytes(b"not the approved snapshot")
            with patch.object(ocr, "run") as run:
                with self.assertRaises(ValueError):
                    ocr.capture(path, "0" * 64, Path(directory, "result"), "spa")
                run.assert_not_called()

    def test_container_has_no_network_or_writable_source_mount(self):
        case = {"id": "fondave-2027-pdf", "file": "fondave.pdf", "sourceSha256": "a" * 64}
        command = run_ocr.container_command("sha256:" + "b" * 64, "test", "/sources path", "/output path", case)
        self.assertEqual("none", command[command.index("--network") + 1])
        self.assertIn("--read-only", command)
        self.assertIn("type=bind,source=/sources path,target=/sources,readonly", command)
        self.assertEqual("1g", command[command.index("--memory") + 1])
        self.assertEqual("ALL", command[command.index("--cap-drop") + 1])
        with self.assertRaises(ValueError):
            run_ocr.container_command("mutable:latest", "test", "/s", "/o", case)


class OcrReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self.case = {"id": "amphibian-emergency-pdf", "sourceSha256": "a" * 64,
                     "pageCount": 2, "sourceUrl": "https://example.org/public.pdf"}
        pages, combined = [], ""
        for number in [1, 2]:
            raw_tsv = tsv(["Budget", "<1", "page"])
            text, words = ocr.parse_tsv(raw_tsv, 1000, 50)
            image = png()
            filename = "page-%03d.png" % number
            (self.directory / filename).write_bytes(image)
            (self.directory / ("page-%03d.tsv" % number)).write_text(raw_tsv)
            if number > 1:
                combined += "\n\n"
            pages.append({"number": number, "imageFile": filename, "imageSha256": ocr.sha(image),
                          "tsvSha256": ocr.sha(raw_tsv.encode()), "text": text,
                          "textSha256": ocr.sha(text.encode()), "start": len(combined),
                          "width": 1000, "height": 50, "words": words,
                          "meaningfulCharacters": sum(c.isalnum() for c in text),
                          "meanWordConfidence": 95.5, "lowConfidenceWords": 0})
            combined += text
        self.capture = {"schemaVersion": "local-pdf-ocr-v1", "sourceSha256": "a" * 64,
                        "pageCount": 2, "pages": pages, "text": combined, "textSha256": ocr.sha(combined.encode()),
                        "editorialReviewRequired": True, "deploymentAuthorized": False,
                        "liveLanguageModelEvaluated": False, "engine": "synthetic-test-fixture", "language": "eng"}
        self.review = {"caseId": self.case["id"], "sourceSha256": self.case["sourceSha256"],
                       "textSha256": self.capture["textSha256"], "reviewedOn": "2026-12-03",
                       "reviewerKind": "assistant-visual-inspection", "pages": []}
        for page in pages:
            self.review["pages"].append({"number": page["number"], "imageSha256": page["imageSha256"],
                                         "decision": "accept-for-evaluation", "notes": "Synthetic fixture, not a source review.",
                                         "corrections": [], "checks": []})
        self.review["pages"][0]["checks"] = [{"id": id, "start": 0, "quote": "Budget <1 page"}
                                            for id in sorted(review_tool.REQUIRED_CHECKS[self.case["id"]])]

    def tearDown(self):
        self.temp.cleanup()

    def audit(self):
        return review_tool.audit(self.case, self.capture, self.directory, self.review)

    def test_review_does_not_claim_human_approval_or_model_accuracy(self):
        result = self.audit()
        self.assertTrue(result["readyForModelEvaluation"])
        self.assertTrue(result["editorialHumanReviewRequired"])
        self.assertFalse(result["deploymentAuthorized"])
        self.assertFalse(result["liveLanguageModelEvaluated"])
        self.assertFalse(result["ocrConfidenceIsAccuracy"])

    def test_missing_page_or_missing_visual_decision_is_rejected(self):
        for which in ["capture", "review"]:
            with self.subTest(which=which):
                value = getattr(self, which)
                removed = value["pages"].pop()
                with self.assertRaises(ValueError):
                    self.audit()
                value["pages"].append(removed)

    def test_changed_image_tsv_text_or_confidence_is_rejected(self):
        for field in ["textSha256", "sourceSha256"]:
            before = self.capture[field]
            self.capture[field] = "0" * 64
            with self.assertRaises(ValueError):
                self.audit()
            self.capture[field] = before
        self.capture["pages"][0]["meanWordConfidence"] = 100
        with self.assertRaises(ValueError):
            self.audit()
        self.capture["pages"][0]["meanWordConfidence"] = 95.5
        for file in ["page-001.png", "page-001.tsv"]:
            path = self.directory / file
            before = path.read_bytes()
            path.write_bytes(before + b"tampered")
            with self.assertRaises(ValueError):
                self.audit()
            path.write_bytes(before)

    def test_one_held_page_prevents_export(self):
        self.review["pages"][1]["decision"] = "hold"
        self.assertFalse(self.audit()["readyForModelEvaluation"])
        with self.assertRaises(ValueError):
            review_tool.export(self.case, self.capture, self.directory, self.review)

    def test_missing_or_invented_critical_citation_is_rejected(self):
        before = copy.deepcopy(self.review["pages"][0]["checks"])
        self.review["pages"][0]["checks"].pop()
        with self.assertRaises(ValueError):
            self.audit()
        self.review["pages"][0]["checks"] = before
        self.review["pages"][0]["checks"][0]["quote"] = "invented evidence"
        with self.assertRaises(ValueError):
            self.audit()

    def test_corrections_preserve_raw_ocr_and_are_disclosed_in_export(self):
        decision = self.review["pages"][1]
        decision["corrections"] = [{"start": 7, "before": "<", "after": "≤", "reason": "Synthetic visual correction"}]
        original = copy.deepcopy(self.capture)
        result = review_tool.export(self.case, self.capture, self.directory, self.review)
        self.assertEqual(original, self.capture)
        self.assertEqual("Budget ≤1 page", result["pages"][1]["text"])
        self.assertEqual(1, result["correctionCount"])
        self.assertNotEqual(result["rawOcrTextSha256"], result["textSha256"])
        self.assertNotIn("checks", str(result))
        self.assertNotIn("Synthetic visual correction", str(result))

    def test_wrong_or_overlapping_corrections_fail(self):
        decision = self.review["pages"][1]
        for edits in [[{"start": 7, "before": ">", "after": "≤", "reason": "test"}],
                      [{"start": 7, "before": "<1", "after": "≤1", "reason": "test"},
                       {"start": 8, "before": "1", "after": "2", "reason": "test"}]]:
            decision["corrections"] = edits
            with self.assertRaises(ValueError):
                self.audit()


if __name__ == "__main__":
    unittest.main()
