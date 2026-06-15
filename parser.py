"""Утилиты для извлечения и очистки текста резюме."""

import io
import logging
import re

import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect
from pdfminer.pdfparser import PDFSyntaxError

MAX_TEXT_LENGTH = 6000


def extract_text_from_pdf(binary_data: bytes) -> str:
    """Извлекает текст из PDF и возвращает его как строку."""

    try:
        with pdfplumber.open(io.BytesIO(binary_data)) as pdf:
            text_chunks = [page.extract_text() or "" for page in pdf.pages]

    except (PDFSyntaxError, PDFPasswordIncorrect, OSError, ValueError) as error:
        logging.exception("PDF parsing failed: %s", error)
        return ""

    return "\n".join(text_chunks)


def clean_text(text: str) -> str:
    """Нормализует пробельные символы и укорачивает текст."""

    cleaned = re.sub(r"\s+", " ", text).strip()
    return cleaned[:MAX_TEXT_LENGTH]


def parse_resume(uploaded_file: bytes | None, fallback_text: str | None) -> str:
    """Выбирает источник текста и возвращает очищенную строку."""

    if uploaded_file:
        text = extract_text_from_pdf(uploaded_file)
    else:
        text = fallback_text or ""

    if not text:
        return ""

    return clean_text(text)
