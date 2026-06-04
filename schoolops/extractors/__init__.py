"""Text extractors for PDF, DOCX, XLSX, and TXT school documents.

Each extractor returns plain text and never raises on a single bad file;
the folder loader collects failures so the app stays alive.
"""
from .folder_loader import ExtractResult, extract_file, load_folder, load_sample_data

__all__ = ["ExtractResult", "extract_file", "load_folder", "load_sample_data"]
