import json
import anthropic
from config import (
    get_api_key, get_base_url, ANTHROPIC_MODEL,
    MAX_TOKENS_PARSE, TEMPERATURE_PARSE, MAX_CHUNK_SIZE
)
from utils.file_handler import FileHandler


def _get_text(response) -> str:
    """Extract text from response, skipping thinking blocks."""
    for block in response.content:
        if block.type == "text":
            return block.text
    return response.content[0].text


class ParseDenoiseAgent:
    """Agent 1: 解析与降噪 — 从非结构化文本中提取关键知识点。"""

    def __init__(self):
        kwargs = {"api_key": get_api_key()}
        base_url = get_base_url()
        if base_url:
            kwargs["base_url"] = base_url
        self.client = anthropic.Anthropic(**kwargs)
        with open("prompts/parse_denoise.txt", "r", encoding="utf-8") as f:
            self.system_prompt = f.read()

    def process(self, raw_text: str, course_hint: str = "") -> dict:
        """Process raw text and extract structured knowledge points.

        Args:
            raw_text: Combined raw text from all input files.
            course_hint: Optional course name hint.

        Returns:
            Parsed JSON dict with topics and key points.
        """
        total_chars = len(raw_text)
        estimated_tokens = FileHandler.estimate_tokens(raw_text)
        print(f"\n{'='*60}")
        print(f"[Agent 1] 解析与降噪")
        print(f"  输入: {total_chars} 字符, 约 {estimated_tokens} tokens")

        if total_chars > MAX_CHUNK_SIZE:
            print(f"  文本较长 ({total_chars} 字符)，启用分段处理...")
            return self._process_chunked(raw_text, course_hint)
        else:
            return self._process_single(raw_text, course_hint)

    def _process_single(self, text: str, course_hint: str) -> dict:
        """Process text in a single API call."""
        user_message = self._build_user_message(text, course_hint)

        print("  正在调用 Claude API...")
        response = self.client.messages.create(
            model=ANTHROPIC_MODEL,
            max_tokens=MAX_TOKENS_PARSE,
            temperature=TEMPERATURE_PARSE,
            system=self.system_prompt,
            messages=[{"role": "user", "content": user_message}]
        )

        result_text = _get_text(response)
        return self._parse_response(result_text)

    def _process_chunked(self, text: str, course_hint: str) -> dict:
        """Split large text into chunks, process each, then merge results."""
        chunks = self._split_text(text)
        print(f"  已分为 {len(chunks)} 个片段")

        all_results = []
        for i, chunk in enumerate(chunks):
            print(f"  处理片段 {i+1}/{len(chunks)} ({len(chunk)} 字符)...")
            result = self._process_single(chunk, course_hint)
            all_results.append(result)

        return self._merge_results(all_results, course_hint)

    def _split_text(self, text: str) -> list:
        """Split text on natural boundaries (file markers or double newlines)."""
        # First, try to split on file markers
        if "--- 文件:" in text:
            parts = text.split("--- 文件:")
            chunks = []
            current = ""
            for part in parts:
                if not part.strip():
                    continue
                candidate = ("--- 文件:" + part) if current else part
                if len(current) + len(candidate) > MAX_CHUNK_SIZE and current:
                    chunks.append(current.strip())
                    current = candidate
                else:
                    current += candidate
            if current.strip():
                chunks.append(current.strip())
            return chunks if chunks else [text]

        # Fallback: split on double newline boundaries
        paragraphs = text.split("\n\n")
        chunks = []
        current = ""
        for p in paragraphs:
            if len(current) + len(p) > MAX_CHUNK_SIZE and current:
                chunks.append(current.strip())
                current = p
            else:
                current += "\n\n" + p if current else p
        if current.strip():
            chunks.append(current.strip())
        return chunks if chunks else [text]

    def _merge_results(self, results: list, course_hint: str) -> dict:
        """Merge multiple chunk results into one coherent extraction."""
        # Use Claude to merge
        merge_prompt = f"""请将以下多组分段提取的知识点合并为一份完整的 JSON。

合并规则：
1. 相同 topic 的知识点合并到一起
2. 去重：相同或高度相似的知识点只保留一份
3. 保持原 JSON 结构
4. 重新统计 meta 数据

分段提取结果：
{json.dumps(results, ensure_ascii=False, indent=2)}

请输出合并后的完整 JSON。"""

        print("  正在合并各片段结果...")
        response = self.client.messages.create(
            model=ANTHROPIC_MODEL,
            max_tokens=MAX_TOKENS_PARSE,
            temperature=0.1,
            system="你是一个数据整理助手。请合并多组知识点 JSON，去重并整合。只输出合并后的 JSON，不要输出其他内容。",
            messages=[{"role": "user", "content": merge_prompt}]
        )

        return self._parse_response(_get_text(response))

    def _build_user_message(self, text: str, course_hint: str) -> str:
        """Construct the user message with text and optional hint."""
        hint_line = f"课程名称提示: {course_hint}\n\n" if course_hint else ""
        return f"{hint_line}以下是需要整理的非结构化课程资料:\n\n{text}"

    def _parse_response(self, text: str) -> dict:
        """Parse JSON from Claude's response, handling markdown code blocks."""
        text = text.strip()
        # Remove markdown code fences if present
        if text.startswith("```json"):
            text = text[7:]
        elif text.startswith("```"):
            text = text[3:]
        if text.endswith("```"):
            text = text[:-3]
        text = text.strip()

        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            # Try to find JSON in the text
            import re
            match = re.search(r'\{[\s\S]*\}', text)
            if match:
                return json.loads(match.group())
            raise ValueError(f"无法解析 Agent 返回的 JSON: {e}\n原始输出: {text[:500]}")
