import os
import glob as globmod
from typing import List, Tuple


class FileHandler:
    """Handle reading and combining multiple file formats."""

    SUPPORTED_EXTENSIONS = {'.txt', '.md', '.pdf', '.docx', '.pptx'}

    @classmethod
    def read_files(cls, paths: List[str]) -> Tuple[str, dict]:
        """Read multiple files and return combined text with metadata.

        Returns:
            (combined_text, metadata_dict) where metadata_dict maps
            filename -> char_count for reporting.
        """
        all_text_parts = []
        metadata = {}
        total_chars = 0

        for path in paths:
            resolved = cls._resolve_path(path)
            for filepath in resolved:
                if not os.path.isfile(filepath):
                    print(f"  [警告] 文件不存在，跳过: {filepath}")
                    continue

                ext = os.path.splitext(filepath)[1].lower()
                if ext not in cls.SUPPORTED_EXTENSIONS:
                    print(f"  [警告] 不支持的文件格式 ({ext})，跳过: {filepath}")
                    continue

                try:
                    text = cls._read_single(filepath, ext)
                    filename = os.path.basename(filepath)
                    source_label = f"\n\n--- 文件: {filename} ---\n\n"
                    all_text_parts.append(source_label + text)
                    metadata[filename] = len(text)
                    total_chars += len(text)
                    print(f"  [OK] 已读取: {filename} ({len(text)} 字符)")
                except Exception as e:
                    print(f"  [错误] 读取失败 {filepath}: {e}")

        combined = "\n".join(all_text_parts)
        return combined, metadata

    @staticmethod
    def _resolve_path(path: str) -> List[str]:
        """Resolve a path that may contain wildcards."""
        if '*' in path or '?' in path:
            return sorted(globmod.glob(path))
        return [path]

    @classmethod
    def _read_single(cls, filepath: str, ext: str) -> str:
        if ext == '.txt' or ext == '.md':
            return cls._read_txt(filepath)
        elif ext == '.pdf':
            return cls._read_pdf(filepath)
        elif ext == '.docx':
            return cls._read_docx(filepath)
        elif ext == '.pptx':
            return cls._read_pptx(filepath)
        else:
            raise ValueError(f"Unsupported extension: {ext}")

    @staticmethod
    def _read_txt(filepath: str) -> str:
        encodings = ['utf-8', 'gbk', 'gb2312', 'latin-1']
        for enc in encodings:
            try:
                with open(filepath, 'r', encoding=enc) as f:
                    return f.read()
            except (UnicodeDecodeError, UnicodeError):
                continue
        raise ValueError(f"Cannot decode file with any encoding: {filepath}")

    @staticmethod
    def _read_pdf(filepath: str) -> str:
        try:
            from PyPDF2 import PdfReader
        except ImportError:
            raise ImportError("请安装 PyPDF2: pip install PyPDF2")

        reader = PdfReader(filepath)
        texts = []
        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                texts.append(page_text)
        if not texts:
            raise ValueError(f"No extractable text in PDF: {filepath}")
        return "\n".join(texts)

    @staticmethod
    def _read_docx(filepath: str) -> str:
        try:
            from docx import Document
        except ImportError:
            raise ImportError("请安装 python-docx: pip install python-docx")

        doc = Document(filepath)
        texts = [p.text for p in doc.paragraphs if p.text.strip()]
        if not texts:
            raise ValueError(f"No text content in DOCX: {filepath}")
        return "\n".join(texts)

    @staticmethod
    def _read_pptx(filepath: str) -> str:
        try:
            from pptx import Presentation
        except ImportError:
            raise ImportError("请安装 python-pptx: pip install python-pptx")

        prs = Presentation(filepath)
        texts = []
        for slide_num, slide in enumerate(prs.slides, 1):
            slide_texts = []
            for shape in slide.shapes:
                if shape.has_text_frame:
                    for para in shape.text_frame.paragraphs:
                        t = para.text.strip()
                        if t:
                            slide_texts.append(t)
                if shape.has_table:
                    table = shape.table
                    for row in table.rows:
                        row_texts = [cell.text.strip() for cell in row.cells]
                        slide_texts.append(" | ".join(row_texts))
            if slide_texts:
                texts.append(f"[幻灯片 {slide_num}]\n" + "\n".join(slide_texts))

        if not texts:
            raise ValueError(f"No text content in PPTX: {filepath}")
        return "\n\n".join(texts)

    @classmethod
    def estimate_tokens(cls, text: str) -> int:
        """Rough estimate: Chinese ~1.5 chars/token, English ~4 chars/token."""
        chinese_chars = sum(1 for c in text if '一' <= c <= '鿿')
        other_chars = len(text) - chinese_chars
        return int(chinese_chars / 1.5 + other_chars / 4)
