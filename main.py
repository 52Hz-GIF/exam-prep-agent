#!/usr/bin/env python3
"""
期末备考知识库萃取与复习资料自动生成 Agent

三层 Agent 协作：
  1. ParseDenoiseAgent  -- 解析降噪，从非结构化文本提取知识点
  2. ReconstructGenerateAgent -- 重构生成，输出 Markdown 大纲 + Anki 题库
  3. QuizAgent -- 抽查自测，互动式复习导师

用法:
  python main.py full --course "软件技术基础" --files ./materials/*.pdf ./notes.txt
  python main.py parse --course "软件技术基础" --files ./materials/*.pdf
  python main.py generate --course "软件技术基础" --input extraction.json
  python main.py quiz --qa-file ./output/软件技术基础_题库.csv
"""

import argparse
import sys
import os
import time

from config import OUTPUT_DIR
from utils.file_handler import FileHandler
from utils.exporters import Exporter


def cmd_full(args):
    """Complete pipeline: parse -> reconstruct -> save."""
    start_time = time.time()

    # Step 1: Read files
    print(f"\n{'='*60}")
    print(f"[Step 1/4] 读取原始资料")
    print(f"{'='*60}")
    raw_text, file_meta = FileHandler.read_files(args.files)
    if not raw_text.strip():
        print("[ERROR] 未读取到任何有效内容，请检查文件路径和格式")
        sys.exit(1)

    # Step 2: Parse & Denoise
    from agents.parse_denoise import ParseDenoiseAgent
    parser_agent = ParseDenoiseAgent()
    extraction = parser_agent.process(raw_text, args.course)

    key_points_count = sum(
        len(t.get("key_points", [])) for t in extraction.get("topics", [])
    )
    course_name = extraction.get("course_name", args.course)
    print(f"  [OK] 提取完成: {len(extraction.get('topics', []))} 个章节, "
          f"{key_points_count} 个知识点")

    # Save extraction JSON
    exporter = Exporter(OUTPUT_DIR)
    extraction_path = exporter.save_extraction_json(extraction, course_name)
    print(f"  [OK] 知识点 JSON 已保存: {extraction_path}")

    # Step 3: Reconstruct & Generate
    from agents.reconstruct_generate import ReconstructGenerateAgent
    gen_agent = ReconstructGenerateAgent()
    outline, qa_csv = gen_agent.process(extraction)

    # Step 4: Save outputs
    print(f"\n{'='*60}")
    print(f"[Step 4/4] 保存输出文件")
    print(f"{'='*60}")

    outline_path = exporter.save_outline_markdown(outline, course_name)
    print(f"  [OK] 复习大纲: {outline_path}")

    qa_path = exporter.save_qa_csv(qa_csv, course_name)
    qa_count = qa_csv.count('\n') - 1
    print(f"  [OK] 题库 ({qa_count} 题): {qa_path}")

    # Save combined report
    report_path = exporter.save_full_report(
        outline, qa_csv, extraction, course_name,
        stats={
            "estimated_tokens": FileHandler.estimate_tokens(raw_text),
            "key_points_count": key_points_count,
            "qa_count": qa_count
        }
    )
    print(f"  [OK] 完整报告: {report_path}")

    elapsed = time.time() - start_time
    print(f"\n{'='*60}")
    print(f"[DONE] 总耗时: {elapsed:.1f} 秒")
    print(f"   处理资料: {len(file_meta)} 个文件")
    print(f"   提取知识点: {key_points_count} 个")
    print(f"   生成题目: {qa_count} 题")
    print(f"   输出目录: {os.path.abspath(OUTPUT_DIR)}")
    print(f"{'='*60}")


def cmd_parse(args):
    """Parse & denoise only, save extraction as JSON."""
    print(f"\n{'='*60}")
    print(f"[Step 1/2] 读取原始资料...")
    print(f"{'='*60}")
    raw_text, file_meta = FileHandler.read_files(args.files)
    if not raw_text.strip():
        print("[ERROR] 未读取到任何有效内容")
        sys.exit(1)

    from agents.parse_denoise import ParseDenoiseAgent
    agent = ParseDenoiseAgent()
    extraction = agent.process(raw_text, args.course)

    course_name = extraction.get("course_name", args.course)
    exporter = Exporter(OUTPUT_DIR)
    path = exporter.save_extraction_json(extraction, course_name)
    print(f"\n[OK] 知识点 JSON 已保存: {path}")

    key_points_count = sum(
        len(t.get("key_points", [])) for t in extraction.get("topics", [])
    )
    print(f"[OK] 提取: {len(extraction.get('topics', []))} 个章节, "
          f"{key_points_count} 个知识点")


def cmd_generate(args):
    """Generate outline and QA from a saved extraction JSON."""
    exporter = Exporter(OUTPUT_DIR)
    extraction = exporter.load_extraction_json(args.input)

    course_name = extraction.get("course_name", args.course)
    from agents.reconstruct_generate import ReconstructGenerateAgent
    agent = ReconstructGenerateAgent()
    outline, qa_csv = agent.process(extraction)

    outline_path = exporter.save_outline_markdown(outline, course_name)
    qa_path = exporter.save_qa_csv(qa_csv, course_name)
    qa_count = qa_csv.count('\n') - 1

    print(f"\n[OK] 复习大纲: {outline_path}")
    print(f"[OK] 题库 ({qa_count} 题): {qa_path}")


def cmd_quiz(args):
    """Interactive quiz mode."""
    exporter = Exporter(OUTPUT_DIR)
    qa_pairs = exporter.load_qa_csv(args.qa_file)

    if not qa_pairs:
        print("[ERROR] 题库为空")
        sys.exit(1)

    from agents.quiz import QuizAgent
    quiz = QuizAgent(qa_pairs)
    quiz.run()


def main():
    parser = argparse.ArgumentParser(
        description="期末备考知识库萃取与复习资料自动生成 Agent",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python main.py full --course "软件技术基础" --files ./materials/*.pdf
  python main.py parse --course "数据库原理" --files ./notes.txt ./slides.pdf
  python main.py generate --course "数据库原理" --input ./output/extraction.json
  python main.py quiz --qa-file ./output/软件技术基础_题库.csv
        """
    )

    subparsers = parser.add_subparsers(dest="command", help="可用命令")

    full_parser = subparsers.add_parser("full", help="完整流程: 解析->生成")
    full_parser.add_argument("--course", required=True, help="课程名称")
    full_parser.add_argument("--files", nargs="+", required=True,
                             help="输入文件路径（支持通配符）")

    parse_parser = subparsers.add_parser("parse", help="仅解析降噪")
    parse_parser.add_argument("--course", required=True, help="课程名称")
    parse_parser.add_argument("--files", nargs="+", required=True,
                              help="输入文件路径（支持通配符）")

    gen_parser = subparsers.add_parser("generate", help="仅重构生成（需已有提取 JSON）")
    gen_parser.add_argument("--course", required=True, help="课程名称")
    gen_parser.add_argument("--input", required=True, help="知识点提取 JSON 文件路径")

    quiz_parser = subparsers.add_parser("quiz", help="互动自测")
    quiz_parser.add_argument("--qa-file", required=True, help="题库 CSV 文件路径")

    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        sys.exit(1)

    # Change to the project directory so relative paths work
    project_dir = os.path.dirname(os.path.abspath(__file__))
    os.chdir(project_dir)

    try:
        if args.command == "full":
            cmd_full(args)
        elif args.command == "parse":
            cmd_parse(args)
        elif args.command == "generate":
            cmd_generate(args)
        elif args.command == "quiz":
            cmd_quiz(args)
    except KeyboardInterrupt:
        print("\n\n[!] 用户中断")
        sys.exit(0)
    except Exception as e:
        print(f"\n[ERROR] 运行错误: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
