import os
import pandas as pd
from pypdf import PdfReader
from docx import Document


def chunk_text(text: str, chunk_size: int = 900, overlap: int = 150) -> list[str]:
    text = " ".join(text.split())
    if len(text) <= chunk_size:
        return [text] if text else []
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end])
        start += chunk_size - overlap
    return chunks


def read_csv_smart(filepath: str) -> pd.DataFrame:
    """Читает CSV с любой кодировкой (UTF-8 или Windows-1251) и любым разделителем (, или ;)."""
    for enc in ("utf-8", "cp1251", "utf-8-sig"):
        try:
            return pd.read_csv(filepath, encoding=enc, sep=None, engine="python", on_bad_lines="skip")
        except Exception:
            continue
    return pd.DataFrame()


def load_all_documents(data_dir: str = "data") -> list[dict]:
    os.makedirs(data_dir, exist_ok=True)
    documents = []

    for filename in os.listdir(data_dir):
        filepath = os.path.join(data_dir, filename)
        if not os.path.isfile(filepath):
            continue

        ext = os.path.splitext(filename)[1].lower()

        try:
            if ext == ".pdf":
                reader = PdfReader(filepath)
                for page_num, page in enumerate(reader.pages, start=1):
                    text = page.extract_text() or ""
                    for chunk in chunk_text(text):
                        documents.append({
                            "source": f"{filename} (стр. {page_num})",
                            "text": chunk,
                            "lower_text": chunk.lower(),
                        })

            elif ext == ".docx":
                doc = Document(filepath)
                full_text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
                for table in doc.tables:
                    for row in table.rows:
                        row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                        if row_text:
                            full_text += "\n" + row_text
                for chunk in chunk_text(full_text):
                    documents.append({
                        "source": filename,
                        "text": chunk,
                        "lower_text": chunk.lower(),
                    })

            elif ext in (".xlsx", ".xls", ".csv"):
                df = read_csv_smart(filepath) if ext == ".csv" else pd.read_excel(filepath)
                df = df.fillna("")
                for row_idx, row in df.iterrows():
                    parts = [f"{col}: {val}" for col, val in row.items() if str(val).strip() != ""]
                    row_str = " | ".join(parts)
                    if len(row_str) > 5:
                        documents.append({
                            "source": f"{filename} (строка {row_idx + 2})",
                            "text": row_str[:1200],
                            "lower_text": row_str[:1200].lower(),
                        })

            elif ext in (".txt", ".md"):
                for enc in ("utf-8", "cp1251"):
                    try:
                        with open(filepath, "r", encoding=enc) as f:
                            text = f.read()
                        break
                    except Exception:
                        text = ""
                for chunk in chunk_text(text):
                    documents.append({
                        "source": filename,
                        "text": chunk,
                        "lower_text": chunk.lower(),
                    })

        except Exception as e:
            print(f"[Loader] Ошибка чтения файла {filename}: {e}")

    return documents
