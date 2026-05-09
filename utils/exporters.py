import os
import json
import csv
from datetime import datetime


class Exporter:
    """Export generated materials to various formats."""

    def __init__(self, output_dir: str):
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)

    def save_extraction_json(self, data: dict, course_name: str) -> str:
        """Save extracted knowledge points as JSON."""
        safe_name = self._safe_filename(course_name)
        path = os.path.join(self.output_dir, f"{safe_name}_extraction.json")
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return path

    def load_extraction_json(self, filepath: str) -> dict:
        """Load previously saved extraction JSON."""
        with open(filepath, 'r', encoding='utf-8') as f:
            return json.load(f)

    def save_outline_markdown(self, outline: str, course_name: str) -> str:
        """Save review outline as Markdown."""
        safe_name = self._safe_filename(course_name)
        path = os.path.join(self.output_dir, f"{safe_name}_复习大纲.md")
        with open(path, 'w', encoding='utf-8') as f:
            f.write(outline)
        return path

    def save_qa_csv(self, qa_csv: str, course_name: str) -> str:
        """Save Q&A pairs as CSV (Anki-compatible)."""
        safe_name = self._safe_filename(course_name)
        path = os.path.join(self.output_dir, f"{safe_name}_题库.csv")
        with open(path, 'w', encoding='utf-8-sig') as f:
            f.write(qa_csv)
        return path

    def load_qa_csv(self, filepath: str) -> list[dict]:
        """Load Q&A pairs from CSV."""
        qa_pairs = []
        with open(filepath, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row in reader:
                qa_pairs.append(row)
        return qa_pairs

    def save_full_report(self, outline: str, qa_csv: str,
                         extraction: dict, course_name: str,
                         stats: dict) -> str:
        """Save a combined report with all materials + stats."""
        safe_name = self._safe_filename(course_name)
        path = os.path.join(self.output_dir, f"{safe_name}_完整报告.md")

        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        report = f"""# 《{course_name}》期末复习完整报告

> 生成时间: {timestamp}
> 处理 Token 估算: {stats.get('estimated_tokens', 'N/A')}
> 提取知识点数: {stats.get('key_points_count', 'N/A')}
> 生成问答对数: {stats.get('qa_count', 'N/A')}

---

{outline}

---

# 附录: 知识点提取 JSON

```json
{json.dumps(extraction, ensure_ascii=False, indent=2)}
```
"""
        with open(path, 'w', encoding='utf-8') as f:
            f.write(report)
        return path

    @staticmethod
    def _safe_filename(name: str) -> str:
        """Sanitize course name for use in filenames."""
        unsafe = '<>:"/\\|?*'
        for c in unsafe:
            name = name.replace(c, '_')
        return name.strip() or "未命名课程"
