# # app/language_middleware.py

# import logging
# import time
# # from googletrans import Translator
# from app.Day_19_A import (
#     SUPPORTED_LANGUAGES,
#     DEFAULT_LANGUAGE,
#     LANGUAGE_FAIL_MESSAGE,
# )

# logging.basicConfig(level=logging.INFO)


# # class LanguageTranslator:
# #     """
# #     Translation middleware with reduced latency + graceful fallback.
# #     """

# #     def __init__(self):
# #         self.translator = Translator()
# #         self.supported = SUPPORTED_LANGUAGES
# #         self.default = DEFAULT_LANGUAGE

# #     # ---------------------------------------------------------
# #     def detect_language(self, text: str) -> str:
# #         try:
# #             cleaned = text.strip()
# #             if len(cleaned) < 3:
# #                 return self.default

# #             result = self.translator.detect(cleaned)
# #             code = (result.lang or "").lower()

# #             return code if code in self.supported else self.default

# #         except Exception:
# #             return self.default

# class LanguageTranslator:
#     def to_english(self, text):
#         return text, "en"

#     def from_english(self, text, lang):
#         return text

#     # ---------------------------------------------------------
#     # Translate → English
#     # ---------------------------------------------------------
#     def to_english(self, text: str):
#         src = self.detect_language(text)

#         if src == self.default:
#             return text, self.default

#         for _ in range(2):
#             try:
#                 out = self.translator.translate(text, src=src, dest="en")
#                 return out.text, src
#             except Exception:
#                 time.sleep(0.2)

#         # fallback
#         logging.error(f"[Translate→EN] Failed for {src}")
#         return text, f"ERROR-{src}"

#     # ---------------------------------------------------------
#     # Translate ← English
#     # ---------------------------------------------------------
#     def from_english(self, text: str, dest: str):
#         if not dest or dest == self.default:
#             return text

#         for _ in range(2):
#             try:
#                 out = self.translator.translate(text, dest=dest)
#                 return out.text
#             except Exception:
#                 time.sleep(0.2)

#         logging.error(f"[Translate←EN] Failed for {dest}")
#         return LANGUAGE_FAIL_MESSAGE

# app/language_middleware.py

import logging
from app.Day_19_A import (
    SUPPORTED_LANGUAGES,
    DEFAULT_LANGUAGE,
    LANGUAGE_FAIL_MESSAGE,
)

logging.basicConfig(level=logging.INFO)

class LanguageTranslator:
    """
    Safe production stub:
    - No googletrans
    - No external HTTP calls
    - Keeps full interface used by Day_19_C
    """

    def __init__(self):
        self.supported = SUPPORTED_LANGUAGES
        self.default = DEFAULT_LANGUAGE

    def detect_language(self, text: str) -> str:
        # Always assume default language safely
        return self.default

    def to_english(self, text: str):
        # No translation, passthrough
        return text, self.default

    def from_english(self, text: str, dest: str):
        # No translation, passthrough
        return text

