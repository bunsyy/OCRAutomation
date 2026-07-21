import asyncio
import json
import logging
import shutil
from pathlib import Path

import gradio as gr

from .automation import AkharaOCRClient, AkharaOCRError
from .chatgpt import ChatGPTClient, ChatGPTError
from .config import CONFIG, DOCUMENT_TYPES, PATHS

logger = logging.getLogger("akhara_ocr.app")

# The root directory of the project, used to resolve prompt files
ROOT_DIR = Path(__file__).resolve().parent.parent.parent


async def process_document(image_path: str, doc_type: str, show_browser: bool, slow_mo_ms: int, progress=gr.Progress()) -> tuple[str, str, str]:
    """
    Core function that runs the OCR and ChatGPT pipeline.
    Returns (raw_ocr_text, chatgpt_markdown, chatgpt_json)
    """
    progress(0.0, desc="Initializing...")
    if not image_path:
        return ("Error: Please upload an image first.", "", {"error": "No image"})

    if not doc_type:
        return ("Error: Please select a document type.", "", {"error": "No type"})

    doc_cfg = DOCUMENT_TYPES.get(doc_type)
    if not doc_cfg:
        return (f"Error: Unknown document type '{doc_type}'", "", {"error": "Unknown type"})

    prompt_file = ROOT_DIR / doc_cfg.prompt
    if not prompt_file.exists():
        return (f"Error: Prompt file not found at {prompt_file}", "", {"error": "Missing prompt"})

    prompt_text = prompt_file.read_text(encoding="utf-8")

    # We use new isolated clients per request.
    stem = Path(image_path).stem

    try:
        progress(0.2, desc="Opening browser and running OCR...")
        # Use per-type timeout if configured, otherwise fall back to global setting
        ocr_timeout_ms = doc_cfg.timeouts.get("ocr", CONFIG.settings.ocr_timeout_ms)
        logger.info(f"Using OCR timeout: {ocr_timeout_ms}ms for '{doc_type}'")
        async with AkharaOCRClient(
            headless=not show_browser,
            slow_mo_ms=slow_mo_ms,
            ocr_timeout_ms=ocr_timeout_ms,
        ) as ocr_client:
            ocr_text = await ocr_client.scan_image(image_path)
            
            progress(0.5, desc="OCR complete, moving to ChatGPT...")
    except AkharaOCRError as e:
        logger.error(f"OCR Error: {e}")
        return (f"OCR Error: {e}", "", {"error": str(e)})
    except Exception as e:
        if "TargetClosed" in type(e).__name__ or "Connection closed" in str(e):
            logger.info("Process aborted or browser closed manually.")
            return ("Process aborted.", "", {"status": "aborted"})
        logger.error(f"Unexpected error: {e}", exc_info=True)
        return (f"Unexpected error: {e}", "", {"error": str(e)})

    try:
        progress(0.6, desc="Passing OCR text to ChatGPT...")
        # Use per-type timeout if configured, otherwise fall back to global setting
        chatgpt_response_timeout_ms = doc_cfg.timeouts.get(
            "chatgpt_response", CONFIG.settings.chatgpt_response_timeout_ms
        )
        logger.info(f"Using ChatGPT response timeout: {chatgpt_response_timeout_ms}ms for '{doc_type}'")
        async with ChatGPTClient(
            headless=not show_browser,
            slow_mo_ms=slow_mo_ms,
            response_timeout_ms=chatgpt_response_timeout_ms,
        ) as chatgpt_client:
            result = await chatgpt_client.ask(prompt_text, ocr_text)
            
            progress(0.9, desc="Saving final results...")
            
            # Determine group date
            group_date = "unknown_date"
            try:
                import json
                data = json.loads(result["json"])
                if "effectiveStart" in data and data["effectiveStart"]:
                    group_date = data["effectiveStart"]
            except Exception:
                pass
            
            output_dir = ROOT_DIR / PATHS.ocr_results / doc_cfg.output_subdir / group_date
            output_dir.mkdir(parents=True, exist_ok=True)
            
            ocr_file = output_dir / f"{stem}.txt"
            ocr_file.write_text(ocr_text, encoding="utf-8")
            logger.info(f"Saved OCR result -> {ocr_file}")

            md_file = output_dir / f"{stem}.md"
            md_file.write_text(result["markdown"], encoding="utf-8")
            logger.info(f"Saved markdown -> {md_file}")

            json_file = output_dir / f"{stem}.json"
            json_file.write_text(result["json"], encoding="utf-8")
            logger.info(f"Saved json -> {json_file}")
            
            # Save original photo named as the date (YYYYMMDD without dashes)
            photo_dir = ROOT_DIR / PATHS.photos / doc_cfg.photo_subdir
            photo_dir.mkdir(parents=True, exist_ok=True)
            photo_ext = Path(image_path).suffix
            photo_name_date = group_date.replace("-", "")
            photo_path = photo_dir / f"{photo_name_date}{photo_ext}"
            shutil.copy2(image_path, photo_path)
            logger.info(f"Saved original photo -> {photo_path}")
            
            progress(1.0, desc="Done!")
            return (ocr_text, result["markdown"], result["json"])
    except ChatGPTError as e:
        logger.error(f"ChatGPT Error: {e}")
        return (ocr_text, f"ChatGPT Error: {e}", {"error": str(e)})
    except asyncio.CancelledError:
        logger.info("Process aborted by user.")
        return ("Process aborted.", "", {"status": "aborted"})
    except Exception as e:
        if "TargetClosed" in type(e).__name__ or "Connection closed" in str(e):
            logger.info("Process aborted or browser closed manually.")
            return ("Process aborted.", "", {"status": "aborted"})
        logger.error(f"Unexpected error: {e}", exc_info=True)
        return (f"Unexpected error: {e}", "", {"error": str(e)})


def build_app() -> gr.Blocks:
    with gr.Blocks(title="Akhara OCR Automation") as app:
        gr.Markdown("# Akhara OCR Automation UI")
        gr.Markdown(
            "Upload a document (e.g., gasoline price announcement), select the "
            "document type, and submit to run OCR and ChatGPT processing."
        )

        with gr.Row():
            with gr.Column(scale=1):
                image_input = gr.Image(type="filepath", label="Upload Document")
                filename_display = gr.Textbox(label="Uploaded Filename", interactive=False)
                type_dropdown = gr.Dropdown(
                    choices=[(v.label, k) for k, v in DOCUMENT_TYPES.items()],
                    value=next(iter(DOCUMENT_TYPES), None),
                    label="Document Type",
                )
                show_browser_checkbox = gr.Checkbox(label="Show Browser (Headed Mode)", value=True)
                slow_mo_slider = gr.Slider(minimum=0, maximum=1000, step=50, value=300, label="Slow Motion (ms)")
                
                with gr.Row():
                    submit_btn = gr.Button("Scan & Process", variant="primary")
                    abort_btn = gr.Button("Abort", variant="stop")
                
                # Update filename text when image is uploaded
                def update_filename(file_path):
                    if file_path:
                        return Path(file_path).name
                    return ""
                
                image_input.change(
                    fn=update_filename,
                    inputs=[image_input],
                    outputs=[filename_display]
                )

            with gr.Column(scale=2):
                with gr.Tabs():
                    with gr.TabItem("Structured (Markdown)"):
                        markdown_output = gr.Markdown(label="ChatGPT Markdown Result")
                    with gr.TabItem("Data (JSON)"):
                        json_output = gr.JSON(label="ChatGPT JSON Result")
                    with gr.TabItem("Raw OCR"):
                        ocr_output = gr.Textbox(
                            label="Raw OCR Text", lines=20
                        )

        # Connect the UI
        start_event = submit_btn.click(
            fn=lambda: gr.Button(interactive=False, value="Processing..."),
            outputs=[submit_btn],
        )
        process_event = start_event.then(
            fn=process_document,
            inputs=[image_input, type_dropdown, show_browser_checkbox, slow_mo_slider],
            outputs=[ocr_output, markdown_output, json_output],
        )
        process_event.then(
            fn=lambda: gr.Button(interactive=True, value="Scan & Process"),
            outputs=[submit_btn],
        )
        
        # Abort cancels the process event and resets button
        abort_btn.click(
            fn=lambda: gr.Button(interactive=True, value="Scan & Process"),
            outputs=[submit_btn],
            cancels=[process_event]
        )

    return app


def main():
    log_dir = ROOT_DIR / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[
            logging.FileHandler(log_dir / "akhara-ocr.log"),
            logging.StreamHandler()
        ]
    )
    app = build_app()
    # Share=False for local usage, True to create a public link
    app.launch(server_name="127.0.0.1", server_port=7860, share=False)


if __name__ == "__main__":
    main()
