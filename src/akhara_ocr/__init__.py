"""akhara_ocr: automation for scanning images through akhara.online's OCR tool."""

from .automation import AkharaOCRClient, AkharaOCRError

__version__ = "0.1.0"
__all__ = ["AkharaOCRClient", "AkharaOCRError", "__version__"]
