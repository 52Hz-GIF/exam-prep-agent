import json
import random
import re
import anthropic
from config import (
    get_api_key, get_base_url, ANTHROPIC_MODEL,
    MAX_TOKENS_GENERATE, TEMPERATURE_QUIZ
)


def _get_text(response) -> str:
    """Extract text from response, skipping thinking blocks."""
    for block in response.content:
        if block.type == "text":
            return block.text
    return response.content[0].text


class QuizAgent:
    """Agent 3: 抽查自测 — 基于题库的互动式复习导师。"""

    def __init__(self, qa_pairs: list[dict]):
        if not qa_pairs:
            raise ValueError("题库为空，无法启动自测模式")
        self.qa_pairs = qa_pairs
        kwargs = {"api_key": get_api_key()}
        base_url = get_base_url()
        if base_url:
            kwargs["base_url"] = base_url
        self.client = anthropic.Anthropic(**kwargs)
        with open("prompts/quiz.txt", "r", encoding="utf-8") as f:
            self.system_prompt = f.read()

        # Track performance
        self.stats = {"correct": 0, "partial": 0, "incorrect": 0, "total": 0}
        self.weak_topics = {}  # topic -> error count
        self.history = []  # list of (qa_pair, result)

    def run(self):
        """Run interactive quiz session."""
        remaining = list(self.qa_pairs)
        random.shuffle(remaining)

        print(f"\n{'='*60}")
        print(f"[Agent 3] 抽查自测模式")
        print(f"  题库共 {len(self.qa_pairs)} 题")
        print(f"  输入 'quit' 退出, 'skip' 跳过, 'stats' 查看统计")
        print(f"{'='*60}")

        while True:
            if not remaining:
                print("\n[*] 题库已全部刷完！重新洗牌...")
                remaining = list(self.qa_pairs)
                random.shuffle(remaining)

            # Prioritize weak topics occasionally
            if self.weak_topics and random.random() < 0.3:
                weak_topic = random.choice(list(self.weak_topics.keys()))
                weak_candidates = [q for q in remaining if q.get("Topic", "") == weak_topic]
                if weak_candidates:
                    qa = random.choice(weak_candidates)
                    remaining.remove(qa)
                else:
                    qa = remaining.pop()
            else:
                qa = remaining.pop()

            self._ask_question(qa)

            user_input = input("\n你的答案: ").strip()

            if user_input.lower() == 'quit':
                break
            elif user_input.lower() == 'skip':
                print(f"  正确答案: {qa.get('Answer', 'N/A')}")
                continue
            elif user_input.lower() == 'stats':
                self._show_stats()
                remaining.insert(0, qa)  # Put back
                continue
            elif not user_input:
                print("  [提示] 请输入你的答案")
                remaining.insert(0, qa)
                continue

            # Evaluate with Claude
            evaluation = self._evaluate(qa, user_input)
            self._record_result(qa, evaluation)
            self._show_feedback(evaluation)

        self._show_final_report()

    def _ask_question(self, qa: dict):
        """Display a question to the user."""
        topic = qa.get("Topic", "未分类")
        difficulty = qa.get("Difficulty", "medium")
        difficulty_label = {"easy": "基础", "medium": "中等", "hard": "困难"}.get(difficulty, "中等")
        question_num = self.stats["total"] + 1

        print(f"\n--- 第 {question_num} 题 ---")
        print(f"[{topic}] [{difficulty_label}]")
        print(f"Q: {qa.get('Question', 'N/A')}")

    def _evaluate(self, qa: dict, user_answer: str) -> dict:
        """Use Claude to evaluate the user's answer."""
        user_message = f"""请评估学生对以下问题的回答。

题目 ({qa.get('Topic', '')}): {qa.get('Question', '')}
正确答案: {qa.get('Answer', '')}

学生的回答: {user_answer}

请评估学生的回答。"""

        response = self.client.messages.create(
            model=ANTHROPIC_MODEL,
            max_tokens=1024,
            temperature=TEMPERATURE_QUIZ,
            system=self.system_prompt,
            messages=[{"role": "user", "content": user_message}]
        )

        result_text = _get_text(response).strip()
        # Parse JSON from response
        if result_text.startswith("```json"):
            result_text = result_text[7:]
        if result_text.startswith("```"):
            result_text = result_text[3:]
        if result_text.endswith("```"):
            result_text = result_text[:-3]
        result_text = result_text.strip()

        try:
            return json.loads(result_text)
        except json.JSONDecodeError:
            # Fallback: try to find JSON in the response
            match = re.search(r'\{[\s\S]*\}', result_text)
            if match:
                return json.loads(match.group())
            return {
                "result": "partial",
                "feedback": "评估解析失败，但这不一定是你的问题。",
                "correct_answer": qa.get("Answer", "")
            }

    def _record_result(self, qa: dict, evaluation: dict):
        """Record the quiz result for tracking."""
        result = evaluation.get("result", "partial")
        self.stats["total"] += 1
        if result in self.stats:
            self.stats[result] += 1

        if result in ("partial", "incorrect"):
            topic = qa.get("Topic", "未分类")
            self.weak_topics[topic] = self.weak_topics.get(topic, 0) + 1

        self.history.append({
            "question": qa.get("Question", ""),
            "correct_answer": qa.get("Answer", ""),
            "user_answer": evaluation.get("feedback", ""),
            "result": result
        })

    def _show_feedback(self, evaluation: dict):
        """Display evaluation feedback."""
        result = evaluation.get("result", "partial")
        feedback = evaluation.get("feedback", "")
        correct = evaluation.get("correct_answer", "")

        icons = {"correct": "[OK]", "partial": "[~]", "incorrect": "[X]"}
        labels = {"correct": "回答正确！", "partial": "部分正确", "incorrect": "回答有误"}

        print(f"\n{icons.get(result, '[?]')} {labels.get(result, '未知')}")
        print(f"反馈: {feedback}")
        if result != "correct":
            print(f"正确答案: {correct}")

    def _show_stats(self):
        """Display current quiz statistics."""
        total = self.stats["total"]
        if total == 0:
            print("\n  暂无统计数据")
            return

        accuracy = self.stats["correct"] / total * 100
        print(f"\n{'='*40}")
        print(f"  答题统计: {total} 题")
        print(f"  [OK] 正确: {self.stats['correct']} ({accuracy:.1f}%)")
        print(f"  [~]  部分正确: {self.stats['partial']}")
        print(f"  [X]  错误: {self.stats['incorrect']}")
        if self.weak_topics:
            sorted_weak = sorted(self.weak_topics.items(), key=lambda x: x[1], reverse=True)
            print(f"\n  薄弱章节:")
            for topic, count in sorted_weak[:5]:
                print(f"    - {topic}: {count} 次出错")
        print(f"{'='*40}")

    def _show_final_report(self):
        """Display final quiz report."""
        print(f"\n{'='*60}")
        print(f"  自测结束！最终成绩报告")
        print(f"{'='*60}")
        self._show_stats()
        print(f"\n  继续加油，期末必过！")
