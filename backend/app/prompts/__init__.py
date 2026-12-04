"""Gemini prompt builders and untrusted-input delimiters."""

from app.prompts.call1 import (
    CALL1_SYSTEM_INSTRUCTION,
    build_call1_prompt,
    delimit_untrusted_client_text,
)
from app.prompts.call2 import (
    CALL2_SYSTEM_INSTRUCTION,
    build_call2_prompt,
)

__all__ = [
    "CALL1_SYSTEM_INSTRUCTION",
    "CALL2_SYSTEM_INSTRUCTION",
    "build_call1_prompt",
    "build_call2_prompt",
    "delimit_untrusted_client_text",
]
