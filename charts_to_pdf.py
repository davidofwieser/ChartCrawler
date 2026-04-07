from pathlib import Path
from typing import List

from PIL import Image as PILImage
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Image, Paragraph, Spacer, PageBreak
from pypdf import PdfWriter


ROOT_FOLDER = Path("yahoo_finance_charts")
OUTPUT_FOLDER = ROOT_FOLDER / "_pdfs"

VALID_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}



ALLOWED_KEYWORDS = [
    "1mo",
    "6mo",
    "1y"
]


def find_images(folder: Path) -> List[Path]:
    return sorted(
        [
            p for p in folder.iterdir()
            if (
                p.is_file()
                and p.suffix.lower() in VALID_EXTENSIONS
                and any(keyword in p.name.lower() for keyword in ALLOWED_KEYWORDS)
            )
        ],
        key=lambda p: p.name.lower()
    )


def find_ticker_folders(root: Path) -> List[Path]:
    return sorted(
        [
            p for p in root.iterdir()
            if p.is_dir() and p.name != "_pdfs"
        ],
        key=lambda p: p.name
    )

"""
def find_images(folder: Path) -> List[Path]:
    return sorted(
        [
            p for p in folder.iterdir()
            if p.is_file() and p.suffix.lower() in VALID_EXTENSIONS
        ],
        key=lambda p: p.name.lower()
    )
"""


def build_pdf_for_images(image_files: List[Path], output_pdf: Path, title_prefix: str = "") -> None:
    if not image_files:
        print(f"[WARN] Keine Bilder für PDF: {output_pdf}")
        return

    output_pdf.parent.mkdir(parents=True, exist_ok=True)

    doc = SimpleDocTemplate(
        str(output_pdf),
        pagesize=A4,
        leftMargin=1.5 * cm,
        rightMargin=1.5 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm,
    )

    styles = getSampleStyleSheet()
    elements = []

    max_width = 18 * cm
    max_height = 22 * cm

    for i, img_path in enumerate(image_files):
        display_name = img_path.name
        if title_prefix:
            display_name = f"{title_prefix} - {img_path.name}"

        elements.append(Paragraph(f"<b>{display_name}</b>", styles["Title"]))
        elements.append(Spacer(1, 0.5 * cm))

        with PILImage.open(img_path) as pil_img:
            width_px, height_px = pil_img.size

        scale = min(max_width / width_px, max_height / height_px)

        img = Image(str(img_path))
        img.drawWidth = width_px * scale
        img.drawHeight = height_px * scale

        elements.append(img)

        if i < len(image_files) - 1:
            elements.append(PageBreak())

    doc.build(elements)
    print(f"[OK] PDF erstellt: {output_pdf}")


def merge_pdfs(pdf_files: List[Path], merged_output: Path) -> None:
    if not pdf_files:
        print("[WARN] Keine PDFs zum Mergen gefunden")
        return

    writer = PdfWriter()

    for pdf_path in pdf_files:
        try:
            writer.append(str(pdf_path))
            print(f"[INFO] Hinzugefügt: {pdf_path.name}")
        except Exception as e:
            print(f"[WARN] Konnte PDF nicht hinzufügen: {pdf_path} | {e}")

    merged_output.parent.mkdir(parents=True, exist_ok=True)
    with open(merged_output, "wb") as f:
        writer.write(f)

    writer.close()
    print(f"[OK] Gesamt-PDF erstellt: {merged_output}")


def main() -> None:
    if not ROOT_FOLDER.exists():
        print(f"[ERROR] Ordner nicht gefunden: {ROOT_FOLDER.resolve()}")
        return

    OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)

    ticker_folders = find_ticker_folders(ROOT_FOLDER)
    if not ticker_folders:
        print(f"[WARN] Keine Ticker-Unterordner gefunden in: {ROOT_FOLDER.resolve()}")
        return

    created_pdfs: List[Path] = []

    for ticker_folder in ticker_folders:
        ticker = ticker_folder.name
        image_files = find_images(ticker_folder)

        if not image_files:
            print(f"[WARN] Keine Bilder in {ticker_folder}")
            continue

        ticker_pdf = OUTPUT_FOLDER / f"{ticker}.pdf"
        build_pdf_for_images(
            image_files=image_files,
            output_pdf=ticker_pdf,
            title_prefix=ticker
        )
        created_pdfs.append(ticker_pdf)

    if not created_pdfs:
        print("[WARN] Es wurden keine Einzel-PDFs erzeugt")
        return

    merged_pdf = OUTPUT_FOLDER / "ALL_DOW_CHARTS.pdf"
    merge_pdfs(created_pdfs, merged_pdf)


if __name__ == "__main__":
    main()