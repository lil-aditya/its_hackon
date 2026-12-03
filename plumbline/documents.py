"""Load project documents into page/row-anchored text.

Every chunk of text carries a locator ("p3", "Bids!R12", "para 14", "L5-9"). Prompts show the
locators to the model, the model must cite them, and `verify.py` checks every quote against the
chunk it names. That is what lets every answer point back to a page or row.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from .schemas import DocumentInfo

PDF_EXT = {".pdf"}
SHEET_EXT = {".xlsx", ".xlsm"}
CSV_EXT = {".csv", ".tsv"}
DOCX_EXT = {".docx"}
TEXT_EXT = {".txt", ".md", ".eml", ".json", ".log"}
SUPPORTED_EXT = PDF_EXT | SHEET_EXT | CSV_EXT | DOCX_EXT | TEXT_EXT


@dataclass
class Chunk:
    loc: str
    text: str
    page: int | None = None
    sheet: str | None = None
    row: int | None = None
    needs_ocr: bool = False
    ocr: bool = False
    alt_text: str = ""  # a second rendering of the same chunk, used only to verify quotes
    cells: dict[str, str] | None = None  # for spreadsheet / CSV rows: column header -> value


@dataclass
class Document:
    doc_id: str
    file: str
    kind: str
    sha256: str
    chunks: list[Chunk]
    path: Path | None = None
    raw: bytes | None = None
    warnings: list[str] = field(default_factory=list)

    def chunk(self, loc: str | None) -> Chunk | None:
        if not loc:
            return None
        wanted = _norm_loc(loc)
        for c in self.chunks:
            if _norm_loc(c.loc) == wanted:
                return c
        return None

    def to_prompt(self, max_chars: int | None = None) -> str:
        parts = [f'<document id="{self.doc_id}" file="{self.file}">']
        used = 0
        for c in self.chunks:
            block = f"[[{c.loc}]]\n{c.text.strip()}\n"
            if max_chars is not None and used + len(block) > max_chars:
                parts.append(f"[[...]] (truncated: {len(self.chunks)} chunks in total)")
                self.warnings.append("Document was truncated to fit the model context")
                break
            parts.append(block)
            used += len(block)
        parts.append("</document>")
        return "\n".join(parts)

    def info(self) -> DocumentInfo:
        return DocumentInfo(
            doc_id=self.doc_id,
            file=self.file,
            kind=self.kind,
            sha256=self.sha256,
            units=len(self.chunks),
            warnings=list(dict.fromkeys(self.warnings)),
        )

    @property
    def text_chars(self) -> int:
        return sum(len(c.text) for c in self.chunks)


def _norm_loc(loc: str) -> str:
    s = loc.strip().strip("[]").lower().replace(" ", "")
    s = re.sub(r"^page", "p", s)
    return s


def _slug(name: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", Path(name).stem).strip("-").lower()
    return s[:48] or "doc"


# --------------------------------------------------------------------------- loaders


def load_document(source: str | Path | tuple[str, bytes], doc_id: str | None = None) -> Document:
    """Load a document from a path, or from a (filename, bytes) pair."""
    if isinstance(source, tuple):
        filename, data = source
        path = None
    else:
        path = Path(source)
        filename, data = path.name, path.read_bytes()
    ext = Path(filename).suffix.lower()
    sha = hashlib.sha256(data).hexdigest()
    doc_id = doc_id or _slug(filename)

    if ext in PDF_EXT:
        chunks, warnings = _load_pdf(data)
        kind = "pdf"
    elif ext in SHEET_EXT:
        chunks, warnings = _load_xlsx(data)
        kind = "spreadsheet"
    elif ext in CSV_EXT:
        chunks, warnings = _load_csv(data, delimiter="\t" if ext == ".tsv" else ",")
        kind = "csv"
    elif ext in DOCX_EXT:
        chunks, warnings = _load_docx(data)
        kind = "docx"
    elif ext in TEXT_EXT or not ext:
        chunks, warnings = _load_text(data)
        kind = "text"
    else:
        raise ValueError(f"Unsupported file type '{ext}' for {filename}. Supported: {sorted(SUPPORTED_EXT)}")

    if not chunks:
        warnings.append("No readable text found")
    return Document(doc_id=doc_id, file=filename, kind=kind, sha256=sha, chunks=chunks, path=path, raw=data, warnings=warnings)


def load_documents(sources: list[str | Path | tuple[str, bytes]]) -> list[Document]:
    docs: list[Document] = []
    seen: dict[str, int] = {}
    for src in sources:
        doc = load_document(src)
        base = doc.doc_id
        if base in seen:
            seen[base] += 1
            doc.doc_id = f"{base}-{seen[base]}"
        else:
            seen[base] = 1
        docs.append(doc)
    return docs


def _load_pdf(data: bytes) -> tuple[list[Chunk], list[str]]:
    import pymupdf

    chunks: list[Chunk] = []
    warnings: list[str] = []
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        for i, page in enumerate(pdf, start=1):
            text = _layout_text(page)
            needs_ocr = len(text.strip()) < 25 and bool(page.get_images())
            if needs_ocr:
                warnings.append(f"Page {i} looks scanned (no text layer); it will be read with OCR")
            chunks.append(Chunk(loc=f"p{i}", text=text, page=i, needs_ocr=needs_ocr, alt_text=page.get_text("text")))
    return chunks, warnings


def _layout_text(page) -> str:
    """Rebuild lines from word positions so table rows stay on one line, with ' | ' between
    cells. Plain text extraction often splits a table row into one line per cell, which breaks
    the link between a line item and its price."""
    words = page.get_text("words", sort=True)
    if not words:
        return ""
    rows: list[list[tuple[float, float, str]]] = []
    row_y: list[float] = []
    for x0, y0, x1, y1, w, *_ in words:
        yc = (y0 + y1) / 2
        height = max(y1 - y0, 1.0)
        for idx, ry in enumerate(row_y):
            if abs(ry - yc) <= height * 0.45:
                rows[idx].append((x0, x1, w))
                break
        else:
            row_y.append(yc)
            rows.append([(x0, x1, w)])
    order = sorted(range(len(rows)), key=lambda k: row_y[k])
    lines: list[str] = []
    for k in order:
        cells = sorted(rows[k])
        out = cells[0][2]
        for (px0, px1, _), (x0, x1, w) in zip(cells, cells[1:]):
            gap = x0 - px1
            out += (" | " if gap > 14 else " ") + w
        lines.append(out)
    return "\n".join(lines)


def _fmt_cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.date().isoformat() if v.time() == datetime.min.time() else v.isoformat(sep=" ")
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, float):
        return f"{v:.2f}".rstrip("0").rstrip(".") if v != int(v) else str(int(v))
    return str(v).strip()


def _find_header_row(rows: list[list[str]]) -> int | None:
    """Index of the most header-like row among the first 15: the first row with the most
    non-empty, non-numeric cells (at least 2)."""
    best_idx, best_score = None, 1
    for i, cells in enumerate(rows[:15]):
        filled = [c for c in cells if c]
        if not filled or any(_is_number(c) for c in filled):
            continue
        if len(filled) > best_score:
            best_idx, best_score = i, len(filled)
    return best_idx


def _rows_to_chunks(rows: list[list[str]], loc_prefix: str, sheet: str | None) -> list[Chunk]:
    chunks: list[Chunk] = []
    header: list[str] | None = None
    header_idx = _find_header_row(rows)
    for r_idx, cells in enumerate(rows, start=1):
        if not any(cells):
            continue
        filled = [c for c in cells if c]
        if header_idx is not None and r_idx - 1 == header_idx:
            header = cells
            chunks.append(Chunk(loc=f"{loc_prefix}R{r_idx}", text="HEADER: " + " | ".join(filled), sheet=sheet, row=r_idx))
            continue
        cell_map = None
        if header:
            names = [(header[i] if i < len(header) and header[i] else f"col{i + 1}") for i in range(len(cells))]
            pairs = [f"{names[i]}: {c}" for i, c in enumerate(cells) if c]
            cell_map = {names[i]: c for i, c in enumerate(cells) if c}
        else:
            pairs = filled
        chunks.append(Chunk(loc=f"{loc_prefix}R{r_idx}", text=" | ".join(pairs), sheet=sheet, row=r_idx, cells=cell_map))
    return chunks


def _is_number(s: str) -> bool:
    try:
        float(s.replace(",", "").replace("$", ""))
        return True
    except ValueError:
        return False


def _load_xlsx(data: bytes) -> tuple[list[Chunk], list[str]]:
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    chunks: list[Chunk] = []
    for ws in wb.worksheets:
        rows = [[_fmt_cell(v) for v in row] for row in ws.iter_rows(values_only=True)]
        chunks.extend(_rows_to_chunks(rows, f"{ws.title}!", ws.title))
    wb.close()
    return chunks, []


def _load_csv(data: bytes, delimiter: str) -> tuple[list[Chunk], list[str]]:
    text = data.decode("utf-8-sig", errors="replace")
    rows = [[c.strip() for c in row] for row in csv.reader(io.StringIO(text), delimiter=delimiter)]
    return _rows_to_chunks(rows, "", None), []


def _load_docx(data: bytes) -> tuple[list[Chunk], list[str]]:
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    d = docx.Document(io.BytesIO(data))
    chunks: list[Chunk] = []
    p_idx = t_idx = 0
    for child in d.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            p_idx += 1
            text = Paragraph(child, d).text.strip()
            if text:
                chunks.append(Chunk(loc=f"para{p_idx}", text=text))
        elif tag == "tbl":
            t_idx += 1
            table = Table(child, d)
            for r_idx, row in enumerate(table.rows, start=1):
                cells = [c.text.strip() for c in row.cells]
                if any(cells):
                    chunks.append(Chunk(loc=f"table{t_idx}R{r_idx}", text=" | ".join(dict.fromkeys(c for c in cells if c)), row=r_idx))
    return chunks, []


def _load_text(data: bytes) -> tuple[list[Chunk], list[str]]:
    text = data.decode("utf-8-sig", errors="replace").replace("\r\n", "\n")
    lines = text.split("\n")
    chunks: list[Chunk] = []
    start = None
    buf: list[str] = []
    for i, line in enumerate(lines + [""], start=1):
        if line.strip():
            if start is None:
                start = i
            buf.append(line)
        elif buf:
            end = i - 1
            loc = f"L{start}" if start == end else f"L{start}-{end}"
            chunks.append(Chunk(loc=loc, text="\n".join(buf)))
            buf, start = [], None
    return chunks, []


# --------------------------------------------------------------------------- OCR for scanned pages


def render_page_png(doc: Document, page: int, dpi: int = 150, highlight: str | None = None) -> bytes:
    """Render a PDF page to PNG, optionally highlighting every occurrence of `highlight`."""
    import pymupdf

    if doc.kind != "pdf" or doc.raw is None:
        raise ValueError("Only PDF pages can be rendered")
    with pymupdf.open(stream=doc.raw, filetype="pdf") as pdf:
        pg = pdf[page - 1]
        if highlight:
            for rect in _find_highlight_rects(pg, highlight):
                annot = pg.add_highlight_annot(rect)
                annot.set_colors(stroke=(1.0, 0.85, 0.1))
                annot.update()
        pix = pg.get_pixmap(dpi=dpi)
        return pix.tobytes("png")


def _find_highlight_rects(page, quote: str):
    """Find where a quote sits on the page. Tries the whole quote, then each line of it, then
    the longest fragments between table separators."""
    quote = re.sub(r"\s+", " ", quote.replace("|", " ")).strip()
    if not quote:
        return []
    rects = page.search_for(quote)
    if rects:
        return rects
    found = []
    for frag in sorted(re.split(r"\s{2,}|\s\|\s|;\s|\.\s", quote), key=len, reverse=True)[:4]:
        frag = frag.strip()
        if len(frag) >= 4:
            found.extend(page.search_for(frag))
    return found
