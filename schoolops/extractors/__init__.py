"""Text extractors for PDF, DOCX, XLSX, and TXT school documents.

Each extractor returns plain text and never raises on a single bad file;
the folder loader collects failures so the app stays alive. Scanned PDFs
fall back to local OCR when the optional OCR stack is installed.
"""
from .folder_loader import ExtractResult, extract_file, load_folder, load_sample_data
from .ocr_extractor import is_available as ocr_is_available
from .ocr_extractor import ocr_availability

__all__ = [
    "ExtractResult", "extract_file", "load_folder", "load_sample_data",
    "ocr_availability", "ocr_is_available",
]
