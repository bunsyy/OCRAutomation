import logging
from pathlib import Path

import gradio as gr

from .automation import AkharaOCRClient, AkharaOCRError
from .chatgpt import ChatGPTClient, ChatGPTError

logger = logging.getLogger("akhara_ocr.app")

# Hardcode or load from config (copied from cli.py / api/main.py logic)
TYPE_PROMPT_MAP = {
    "gasoline-price": "prompts/gasoline-accouncement-chatgpt-prompt.md",
}

# The root directory of the project, used to resolve prompt files
ROOT_DIR = Path(__file__).resolve().parent.parent.parent


async def process_document(image_path: str, doc_type: str) -> tuple[str, str, str]:
    """
    Core function that runs the OCR and ChatGPT pipeline.
    Returns (raw_ocr_text, chatgpt_markdown, chatgpt_json)
    """
    if not image_path:
        return ("Error: Please upload an image first.", "", "")

    if not doc_type:
        return ("Error: Please select a document type.", "", "")

    prompt_rel_path = TYPE_PROMPT_MAP.get(doc_type)
    if not prompt_rel_path:
        return (f"Error: Unknown document type '{doc_type}'", "", "")

    prompt_file = ROOT_DIR / prompt_rel_path
    if not prompt_file.exists():
        return (f"Error: Prompt file not found at {prompt_file}", "", "")

    prompt_text = prompt_file.read_text(encoding="utf-8")

    # We use new isolated clients per request.
    try:
        async with AkharaOCRClient() as ocr_client:
            ocr_text = await ocr_client.scan_image(image_path)
    except AkharaOCRError as e:
        logger.error(f"OCR Error: {e}")
        return (f"OCR Error: {e}", "", "")

    try:
        async with ChatGPTClient() as chatgpt_client:
            result = await chatgpt_client.ask(prompt_text, ocr_text)
            return (ocr_text, result["markdown"], result["json"])
    except ChatGPTError as e:
        logger.error(f"ChatGPT Error: {e}")
        return (ocr_text, f"ChatGPT Error: {e}", "")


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
                type_dropdown = gr.Dropdown(
                    choices=list(TYPE_PROMPT_MAP.keys()),
                    value="gasoline-price",
                    label="Document Type",
                )
                submit_btn = gr.Button("Scan & Process", variant="primary")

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
        submit_btn.click(
            fn=process_document,
            inputs=[image_input, type_dropdown],
            outputs=[ocr_output, markdown_output, json_output],
        )

    return app


def main():
    logging.basicConfig(level=logging.INFO)
    app = build_app()
    # Share=False for local usage, True to create a public link
    app.launch(server_name="127.0.0.1", server_port=7860, share=False)


if __name__ == "__main__":
    main()
