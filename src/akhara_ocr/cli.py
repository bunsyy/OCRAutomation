"""
Command-line interface.

Examples
--------
Scan one or more images and print the results to stdout:

    akhara-ocr photo1.jpg photo2.png

Scan a whole folder and save each result as a .txt file:

    akhara-ocr --glob "photos/*.jpg" --output-dir results/

Run with a visible browser window (useful for debugging selectors):

    akhara-ocr photo1.jpg --headed --slow-mo 250
"""

from __future__ import annotations

import argparse
import asyncio
import glob
import logging
import sys
from pathlib import Path

from .automation import AkharaOCRClient, AkharaOCRError
from .config import SETTINGS

logger = logging.getLogger("akhara_ocr")


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="akhara-ocr",
        description="Automate OCR scanning of images via akhara.online (guest mode).",
    )
    parser.add_argument("images", nargs="*", help="Path(s) to image file(s) to OCR.")
    parser.add_argument("--glob", dest="glob_pattern", help="Glob pattern, e.g. 'photos/*.jpg'.")
    parser.add_argument(
        "--output-dir",
        default=SETTINGS.output_dir,
        help=f"Directory to save one .txt file per image (default: {SETTINGS.output_dir}).",
    )
    parser.add_argument(
        "--no-save", action="store_true", help="Print only, don't write .txt files."
    )
    parser.add_argument("--headed", action="store_true", help="Show the browser window.")
    parser.add_argument(
        "--slow-mo", type=int, default=SETTINGS.slow_mo_ms, help="Slow down each action (ms)."
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=SETTINGS.ocr_timeout_ms,
        help=f"Max ms to wait for OCR per image (default: {SETTINGS.ocr_timeout_ms}).",
    )
    parser.add_argument(
        "--nav-timeout",
        type=int,
        default=SETTINGS.navigation_timeout_ms,
        help=f"Max ms to wait for page navigation (default: {SETTINGS.navigation_timeout_ms}).",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Enable debug logging.")
    return parser


def collect_image_paths(args: argparse.Namespace) -> list[Path]:
    paths: list[Path] = [Path(p) for p in args.images]

    if args.glob_pattern:
        matched = sorted(glob.glob(args.glob_pattern))
        if not matched:
            logger.warning("Glob pattern matched no files: %s", args.glob_pattern)
        paths.extend(Path(p) for p in matched)

    seen: set[Path] = set()
    unique_paths = []
    for p in paths:
        if p not in seen:
            seen.add(p)
            unique_paths.append(p)

    for missing in (p for p in unique_paths if not p.exists()):
        logger.error("File not found, skipping: %s", missing)

    return [p for p in unique_paths if p.exists()]


async def run(args: argparse.Namespace) -> int:
    image_paths = collect_image_paths(args)
    if not image_paths:
        logger.error("No valid image paths given. Pass images as arguments or use --glob.")
        return 1

    output_dir = None
    if not args.no_save:
        output_dir = Path(args.output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

    exit_code = 0
    async with AkharaOCRClient(
        headless=not args.headed,
        ocr_timeout_ms=args.timeout,
        slow_mo_ms=args.slow_mo,
        navigation_timeout_ms=args.nav_timeout,
    ) as client:
        for i, path in enumerate(image_paths, start=1):
            logger.info("[%d/%d] Processing %s", i, len(image_paths), path.name)
            try:
                text = await client.scan_image(path)
            except AkharaOCRError as e:
                logger.error("Failed on %s: %s", path.name, e)
                exit_code = 1
                continue

            print(f"\n===== {path.name} =====")
            print(text)

            if output_dir is not None:
                out_file = output_dir / (path.stem + ".txt")
                out_file.write_text(text, encoding="utf-8")
                logger.info("Saved -> %s", out_file)

    return exit_code


def main() -> None:
    parser = build_arg_parser()
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
    )

    sys.exit(asyncio.run(run(args)))


if __name__ == "__main__":
    main()
