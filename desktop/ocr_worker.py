"""Offline OCR worker. Match the Apple Vision helper's JSON-lines protocol."""

import json
import sys

from PIL import Image, ImageOps


def read_page(recognize, path):
    # Normalize EXIF orientation, alpha and Unicode filenames before inference.
    with Image.open(path, formats=["PNG", "JPEG", "WEBP", "GIF", "AVIF"]) as image:
        if image.width * image.height > 30_000_000:
            return []
        image.thumbnail((2400, 2400))
        rgba = ImageOps.exif_transpose(image).convert("RGBA")
        canvas = Image.new("RGB", rgba.size, "white")
        canvas.paste(rgba, mask=rgba.getchannel("A"))
    rows, _ = recognize(canvas)
    return [text for _, text, score in rows or [] if score >= 0.5 and text.strip()]


def main():
    from rapidocr_onnxruntime import RapidOCR

    recognize = RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)
    for path in sys.argv[1:]:
        try:
            lines = read_page(recognize, path)
        except Exception as error:  # noqa: BLE001 - isolate page-level OCR failures
            # Keep one result per input even when a single picture cannot be read.
            print(type(error).__name__, file=sys.stderr)
            lines = []
        print(json.dumps(lines, ensure_ascii=True), flush=True)


if __name__ == "__main__":
    main()
