"""akhara_ocr: automation for scanning images through akhara.online's OCR tool,
optionally chained into ChatGPT for structured Markdown+JSON conversion."""

from .automation import AkharaOCRClient, AkharaOCRError
from .chatgpt import ChatGPTClient, ChatGPTError

__version__ = "0.2.0"
__all__ = [
    "AkharaOCRClient",
    "AkharaOCRError",
    "ChatGPTClient",
    "ChatGPTError",
    "__version__",
]
