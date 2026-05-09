import json
import anthropic
from config import (
    get_api_key, get_base_url, ANTHROPIC_MODEL,
    MAX_TOKENS_GENERATE, TEMPERATURE_GENERATE
)


def _get_text(response) -> str:
    """Extract text from response, skipping thinking blocks."""
    for block in response.content:
        if block.type == "text":
            return block.text
    return response.content[0].text


class ReconstructGenerateAgent:
    """Agent 2: 重构与生成 — 将知识点转化为复习大纲和 Q&A 题库。"""

    def __init__(self):
        kwargs = {"api_key": get_api_key()}
        base_url = get_base_url()
        if base_url:
            kwargs["base_url"] = base_url
        self.client = anthropic.Anthropic(**kwargs)
        with open("prompts/reconstruct_outline.txt", "r", encoding="utf-8") as f:
            self.outline_prompt = f.read()
        with open("prompts/reconstruct_qa.txt", "r", encoding="utf-8") as f:
            self.qa_prompt = f.read()

    def process(self, extraction: dict) -> tuple[str, str]:
        """Generate both outline and Q&A pairs from extracted knowledge.

        Args:
            extraction: The parsed JSON from ParseDenoiseAgent.

        Returns:
            (outline_markdown, qa_csv) tuple.
        """
        course_name = extraction.get("course_name", "未命名课程")
        topics_count = len(extraction.get("topics", []))
        key_points_count = sum(
            len(t.get("key_points", []))
            for t in extraction.get("topics", [])
        )

        print(f"\n{'='*60}")
        print(f"[Agent 2] 重构与生成")
        print(f"  课程: {course_name}")
        print(f"  章节数: {topics_count}, 知识点总数: {key_points_count}")

        extraction_json = json.dumps(extraction, ensure_ascii=False, indent=2)

        # Generate outline
        print("  [2a] 正在生成复习大纲...")
        outline = self._generate_outline(extraction_json, course_name)

        # Generate Q&A pairs
        print("  [2b] 正在生成 Q&A 题库...")
        qa_csv = self._generate_qa(extraction_json, course_name)

        return outline, qa_csv

    def _generate_outline(self, extraction_json: str, course_name: str) -> str:
        """Generate structured Markdown review outline."""
        user_message = f"""请根据以下知识点提取结果，为《{course_name}》生成一份完整的 Markdown 复习大纲。

知识点数据：
{extraction_json}

请直接输出 Markdown 格式的复习大纲。"""

        response = self.client.messages.create(
            model=ANTHROPIC_MODEL,
            max_tokens=MAX_TOKENS_GENERATE,
            temperature=TEMPERATURE_GENERATE,
            system=self.outline_prompt,
            messages=[{"role": "user", "content": user_message}]
        )

        return _get_text(response).strip()

    def _generate_qa(self, extraction_json: str, course_name: str) -> str:
        """Generate Q&A pairs in CSV format for Anki import."""
        user_message = f"""请根据以下知识点提取结果，为《{course_name}》生成高质量的 Q&A 问答对。

知识点数据：
{extraction_json}

请直接输出 CSV 格式的题库内容。"""

        response = self.client.messages.create(
            model=ANTHROPIC_MODEL,
            max_tokens=MAX_TOKENS_GENERATE,
            temperature=TEMPERATURE_GENERATE,
            system=self.qa_prompt,
            messages=[{"role": "user", "content": user_message}]
        )

        return _get_text(response).strip()
