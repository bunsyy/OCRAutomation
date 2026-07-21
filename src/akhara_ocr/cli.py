"""
Command-line interface.

Examples
--------
Scan images with akhara OCR only (original behavior), print + save .txt:

    akhara-ocr photo1.jpg photo2.png

Full pipeline - OCR an image, then feed the result through the ChatGPT
prompt at prompts/prompt-chatgpt.md, and save the converted Markdown+JSON:

    akhara-ocr photo.jpg --to-chatgpt
    akhara-ocr --glob "photos/*.jpg" --to-chatgpt --output-dir results/

Run with a visible browser window (useful for debugging selectors):

    akhara-ocr photo1.jpg --headed --slow-mo 250
"""

from __future__ import annotations

import argparse
import asyncio
import glob
import json
import logging
import sys
from pathlib import Path

from .automation import AkharaOCRClient, AkharaOCRError
from .chatgpt import ChatGPTClient, ChatGPTError
from .config import CONFIG, DOCUMENT_TYPES, _ROOT_DIR
from .utils import validate_json_block

logger = logging.getLogger("akhara_ocr")


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="akhara-ocr",
        description="Automate OCR scanning of images via akhara.online (guest mode), "
        "optionally chained into ChatGPT for structured Markdown+JSON output.",
    )
    parser.add_argument("images", nargs="*", help="Path(s) to image file(s) to OCR.")
    parser.add_argument("--glob", dest="glob_pattern", help="Glob pattern, e.g. 'photos/*.jpg'.")
    parser.add_argument(
        "--output-dir",
        default=CONFIG.settings.output_dir,
        help=f"Directory to save output file(s) (default: {CONFIG.settings.output_dir}).",
    )
    parser.add_argument(
        "--no-save", action="store_true", help="Print only, don't write output files."
    )
    parser.add_argument("--headed", action="store_true", help="Show the browser window(s).")
    parser.add_argument(
        "--slow-mo", type=int, default=CONFIG.settings.slow_mo_ms, help="Slow down each action (ms)."
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=CONFIG.settings.ocr_timeout_ms,
        help=f"Max ms to wait for OCR per image (default: {CONFIG.settings.ocr_timeout_ms}).",
    )
    parser.add_argument(
        "--nav-timeout",
        type=int,
        default=CONFIG.settings.navigation_timeout_ms,
        help=f"Max ms to wait for page navigation (default: {CONFIG.settings.navigation_timeout_ms}).",
    )
    parser.add_argument(
        "--to-chatgpt",
        action="store_true",
        help="After OCR, paste the result into ChatGPT (logged-out, incognito-style) "
        "using the prompt file and save its Markdown+JSON reply instead of the raw "
        "OCR text.",
    )
    parser.add_argument(
        "--prompt-file",
        default=None,
        help="Prompt file to prepend before the OCR text. Required when using --to-chatgpt without --type.",
    )
    parser.add_argument(
        "--type",
        choices=list(DOCUMENT_TYPES.keys()),
        help=(
            f"Type of document (one of: {', '.join(DOCUMENT_TYPES.keys())}). "
            "Automatically selects the prompt file, enables ChatGPT processing, "
            "and applies per-type OCR/response timeouts."
        ),
    )
    parser.add_argument(
        "--chatgpt-timeout",
        type=int,
        default=CONFIG.settings.chatgpt_response_timeout_ms,
        help=(
            f"Max ms to wait for a ChatGPT reply "
            f"(default: {CONFIG.settings.chatgpt_response_timeout_ms})."
        ),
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


def load_prompt(prompt_file: str) -> str:
    path = Path(prompt_file)
    if not path.exists():
        raise AkharaOCRError(
            f"Prompt file not found: {path}. Pass --prompt-file to point at the right path."
        )
    return path.read_text(encoding="utf-8")


async def run(args: argparse.Namespace) -> int:
    image_paths = collect_image_paths(args)
    if not image_paths:
        logger.error("No valid image paths given. Pass images as arguments or use --glob.")
        return 1

    # Apply per-type settings when --type is given.
    if args.type:
        doc_cfg = DOCUMENT_TYPES[args.type]  # choices= already validated this
        args.to_chatgpt = True
        args.prompt_file = str(_ROOT_DIR / doc_cfg.prompt)
        # Override timeouts with per-type values when present
        if "ocr" in doc_cfg.timeouts:
            args.timeout = doc_cfg.timeouts["ocr"]
        if "chatgpt_response" in doc_cfg.timeouts:
            args.chatgpt_timeout = doc_cfg.timeouts["chatgpt_response"]

    prompt_text = None
    if args.to_chatgpt:
        if not args.prompt_file:
            logger.error(
                "--to-chatgpt requires --prompt-file or --type to specify a prompt template."
            )
            return 1
        try:
            prompt_text = load_prompt(args.prompt_file)
        except AkharaOCRError as e:
            logger.error(str(e))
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
    ) as ocr_client:
        # Don't open the ChatGPT tab until the first OCR result is actually
        # in hand - starting it eagerly meant it sat open (and, worse,
        # could start being interacted with) before OCR had even run.
        chatgpt_client: ChatGPTClient | None = None

        try:
            for i, path in enumerate(image_paths, start=1):
                logger.info("[%d/%d] Processing %s", i, len(image_paths), path.name)
                try:
                    ocr_text = await ocr_client.scan_image(path)
                except AkharaOCRError as e:
                    logger.error("OCR failed on %s: %s", path.name, e)
                    exit_code = 1
                    continue

                if output_dir is not None:
                    ocr_file = output_dir / (path.stem + ".txt")
                    ocr_file.write_text(ocr_text, encoding="utf-8")
                    logger.info("Saved OCR result -> %s", ocr_file)

                if not args.to_chatgpt:
                    print(f"\n===== {path.name} =====")
                    print(ocr_text)
                    continue

                if chatgpt_client is None:
                    chatgpt_client = ChatGPTClient(
                        headless=not args.headed,
                        response_timeout_ms=args.chatgpt_timeout,
                        slow_mo_ms=args.slow_mo,
                    )
                    await chatgpt_client.start()
                try:
                    result = await chatgpt_client.ask(prompt_text, ocr_text)
                except ChatGPTError as e:
                    logger.error("ChatGPT step failed on %s: %s", path.name, e)
                    exit_code = 1
                    continue

                markdown_text = result["markdown"]
                json_text = result["json"]

                # Validate the JSON block before saving it - if the model's
                # copy came back malformed, better to surface that now with
                # a clear error than silently write broken JSON to disk.
                if not validate_json_block(json_text, path.name):
                    exit_code = 1

                print(f"\n===== {path.name} =====")
                print(markdown_text)
                print(json_text)

                if output_dir is not None:
                    md_file = output_dir / (path.stem + ".md")
                    md_file.write_text(markdown_text, encoding="utf-8")
                    logger.info("Saved markdown -> %s", md_file)

                    json_file = output_dir / (path.stem + ".json")
                    json_file.write_text(json_text, encoding="utf-8")
                    logger.info("Saved json -> %s", json_file)
        finally:
            if chatgpt_client is not None:
                await chatgpt_client.close()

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
