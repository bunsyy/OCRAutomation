"""
Minimal example: scan two images in one browser session and print results.

Run from the project root after installing the package:

    python examples/basic_usage.py path/to/image1.jpg path/to/image2.png
"""

import asyncio
import logging
import sys

from akhara_ocr import AkharaOCRClient, AkharaOCRError

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


async def main(image_paths: list[str]) -> None:
    async with AkharaOCRClient(headless=True) as client:
        for path in image_paths:
            try:
                text = await client.scan_image(path)
            except AkharaOCRError as e:
                print(f"Failed on {path}: {e}")
                continue

            print(f"\n===== {path} =====")
            print(text)


if __name__ == "__main__":
    paths = sys.argv[1:]
    if not paths:
        print("Usage: python examples/basic_usage.py <image1> [image2 ...]")
        sys.exit(1)
    asyncio.run(main(paths))
