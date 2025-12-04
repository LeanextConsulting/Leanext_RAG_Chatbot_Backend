"""
Multilingual Middleware Module: Handles language detection and translation
for the RAG pipeline using googletrans.
"""

import logging
import time
from googletrans import Translator
from .Day_19_A import (
    SUPPORTED_LANGUAGES,
    DEFAULT_LANGUAGE,
    LANGUAGE_FAIL_MESSAGE,
    LANGUAGE_MAP,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")


class LanguageTranslator:
    """
    Handles translation between supported Indian languages and English for the RAG pipeline.
    Uses googletrans (best-effort fallback).
    """

    def __init__(self):
        self.translator = Translator()
        self.supported_codes = SUPPORTED_LANGUAGES
        self.default_code = DEFAULT_LANGUAGE

    # ---------------------------------------------------------
    # Language Detection
    # ---------------------------------------------------------
    def detect_language(self, text: str) -> str:
        try:
            cleaned = text.strip()
            if len(cleaned) < 5:
                return self.default_code

            detection = self.translator.detect(cleaned)
            detected_code = detection.lang

            if detected_code in self.supported_codes:
                return detected_code

            logging.warning(
                f"[LangDetect] Unsupported detected '{detected_code}'. Defaulting to English."
            )
            return self.default_code

        except Exception as e:
            logging.error(f"[LangDetect] Detection failed: {e}. Defaulting to English.")
            return self.default_code

    # ---------------------------------------------------------
    # Translate → English
    # ---------------------------------------------------------
    def to_english(self, text: str) -> tuple[str, str]:
        detected_lang_code = self.detect_language(text)

        if detected_lang_code == self.default_code:
            return text, self.default_code

        try:
            # Retry logic for googletrans instability
            for _ in range(2):
                try:
                    result = self.translator.translate(text, src=detected_lang_code, dest="en")
                    return result.text, detected_lang_code
                except Exception:
                    time.sleep(0.4)

            raise RuntimeError("Translation failed repeatedly.")

        except Exception as e:
            logging.error(f"[Translate→EN] Failed for '{detected_lang_code}': {e}")
            return text, f"ERROR-{detected_lang_code}"

    # ---------------------------------------------------------
    # Translate ← English
    # ---------------------------------------------------------
    def from_english(self, text: str, dest_lang: str) -> str:
        if not dest_lang or dest_lang == self.default_code:
            return text

        try:
            # Retry logic for stability
            for _ in range(2):
                try:
                    result = self.translator.translate(text, src="auto", dest=dest_lang)
                    return result.text
                except Exception:
                    time.sleep(0.4)

            raise RuntimeError("Translation failed.")

        except Exception as e:
            logging.error(f"[Translate←EN] Failed for '{dest_lang}': {e}")
            return LANGUAGE_FAIL_MESSAGE
