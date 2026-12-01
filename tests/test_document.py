import unittest

import pymupdf

from src.ocr import OcrError, recognize_document


class DocumentTests(unittest.TestCase):
    def test_text_pdf_is_split_without_ocr(self):
        document = pymupdf.open()
        page = document.new_page()
        page.insert_text(
            (72, 72),
            "1. Find the eigenvalues of matrix A.\n2. Prove that the sequence converges.",
        )
        content = document.tobytes()
        document.close()
        result = recognize_document(content, "application/pdf")
        self.assertEqual(len(result["questions"]), 2)
        self.assertIn("eigenvalues", result["questions"][0])
        self.assertIn("converges", result["questions"][1])

    def test_invalid_image_has_clear_error(self):
        with self.assertRaises(OcrError):
            recognize_document(b"not an image", "image/png")

    def test_unsupported_media_type_is_rejected(self):
        with self.assertRaises(OcrError):
            recognize_document(b"content", "text/plain")


if __name__ == "__main__":
    unittest.main()
