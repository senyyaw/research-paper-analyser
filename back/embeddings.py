import subprocess
from sentence_transformers import SentenceTransformer
from pypdf import PdfReader

model = SentenceTransformer("all-MiniLM-L6-v2")


def extract_text(pdf_path: str) -> list[dict]:
    """extract text from pdf, falls back to OCR if no text found"""
    reader = PdfReader(pdf_path)
    pages = []

    for i, page in enumerate(reader.pages):
        text = page.extract_text()
        if text and text.strip():
            pages.append({"text": text, "page": i + 1})

    # if no text extracted, try ocr
    if not pages:
        pages = _ocr_extract(pdf_path)

    return pages


def _ocr_extract(pdf_path: str) -> list[dict]:
    """use tesseract for scanned pdfs"""
    try:
        #convert pdf to images then ocr
        result = subprocess.run(
            ["python", "-c", f"""
import pytesseract
from pdf2image import convert_from_path
images = convert_from_path('{pdf_path}')
for i, img in enumerate(images):
    text = pytesseract.image_to_string(img)
    if text.strip():
        print(f"---PAGE {{i+1}}---")
        print(text)
"""],
            capture_output=True, text=True, timeout=120
        )

        pages = []
        if result.stdout:
            parts = result.stdout.split("---PAGE ")
            for part in parts:
                if part.strip():
                    lines = part.strip().split("\n", 1)
                    page_num = int(lines[0].replace("---", ""))
                    text = lines[1] if len(lines) > 1 else ""
                    if text.strip():
                        pages.append({"text": text, "page": page_num})
        return pages

    except Exception:
        return []


def chunk_text(pages: list[dict], chunk_size: int = 800, overlap: int = 250) -> list[dict]:
    """split pages into overlaping chunks, keeping track of page numbers"""
    chunks = []

    for page_data in pages:
        words = page_data["text"].split()
        page_num = page_data["page"]

        for i in range(0, len(words), chunk_size - overlap):
            chunk = " ".join(words[i:i + chunk_size])
            if chunk.strip():
                chunks.append({"content": chunk, "page": page_num})

    return chunks


def embed_texts(texts: list[str]) -> list[list[float]]:
    embeddings = model.encode(texts)
    return [e.tolist() for e in embeddings]


def embed_query(query: str) -> list[float]:
    return model.encode([query])[0].tolist()
