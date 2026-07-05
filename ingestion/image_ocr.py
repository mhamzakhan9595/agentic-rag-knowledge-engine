import os
import io

try:
    import pytesseract
    from PIL import Image
    TESSERACT_AVAILABLE = True
except ImportError:
    TESSERACT_AVAILABLE = False

# Only set the tesseract_cmd if the module is available
if TESSERACT_AVAILABLE:
    # Adjust this path if your Tesseract is installed elsewhere
    pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'

def ocr_image(image_bytes: bytes, lang='eng') -> str:
    """Convert image bytes to text using Tesseract OCR."""
    if not TESSERACT_AVAILABLE:
        print("⚠️ Tesseract not available – OCR skipped.")
        return ""
    try:
        img = Image.open(io.BytesIO(image_bytes))
        return pytesseract.image_to_string(img, lang=lang)
    except Exception as e:
        print(f"OCR failed: {e}")
        return ""

def ocr_pdf_page(pdf_path: str, page_num: int) -> str:
    """OCR a single page of a PDF (for scanned pages)."""
    if not TESSERACT_AVAILABLE:
        return ""
    try:
        from pdf2image import convert_from_path
        images = convert_from_path(pdf_path, first_page=page_num+1, last_page=page_num+1)
        if images:
            return pytesseract.image_to_string(images[0])
    except Exception as e:
        print(f"OCR failed for page {page_num}: {e}")
    return ""
