#!/usr/bin/env python3
"""
Web 前端服务器 —— 期末备考 Agent 的浏览器界面。

启动: python server.py
访问: http://localhost:5000
"""

import os
import sys
import json
import uuid
import threading
import time
import traceback
from datetime import datetime

from flask import Flask, request, jsonify, send_from_directory, render_template

# Ensure project root is on path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import OUTPUT_DIR
from utils.file_handler import FileHandler
from utils.exporters import Exporter

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 100 * 1024 * 1024  # 100MB max upload
UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

# ── In-memory task store ────────────────────────────────────────────
tasks: dict[str, dict] = {}


def _update_task(task_id: str, **kwargs):
    """Thread-safe task status update."""
    if task_id in tasks:
        tasks[task_id].update(kwargs)
        tasks[task_id]["updated_at"] = time.time()


def _run_pipeline(task_id: str, file_paths: list[str], course_name: str):
    """Run the full pipeline in a background thread."""
    try:
        # Step 1: Read files
        _update_task(task_id, status="reading", progress=5,
                     message="正在读取文件...")
        raw_text, file_meta = FileHandler.read_files(file_paths)
        if not raw_text.strip():
            _update_task(task_id, status="error",
                         message="未读取到任何有效内容")
            return

        _update_task(task_id, status="reading", progress=10,
                     message=f"已读取 {len(file_meta)} 个文件, 共 {len(raw_text)} 字符",
                     file_meta={k: v for k, v in file_meta.items()})

        # Step 2: Parse & Denoise
        _update_task(task_id, status="parsing", progress=15,
                     message="[Agent 1] 正在提取知识点...")
        from agents.parse_denoise import ParseDenoiseAgent
        parser = ParseDenoiseAgent()
        extraction = parser.process(raw_text, course_name)

        key_points_count = sum(
            len(t.get("key_points", [])) for t in extraction.get("topics", [])
        )
        course_name_final = extraction.get("course_name", course_name)

        _update_task(task_id, status="parsing", progress=40,
                     message=f"提取完成: {len(extraction.get('topics', []))} 个章节, "
                             f"{key_points_count} 个知识点",
                     extraction=extraction)

        # Save extraction
        exporter = Exporter(OUTPUT_DIR)
        exporter.save_extraction_json(extraction, course_name_final)

        # Step 3a: Generate outline
        _update_task(task_id, status="generating_outline", progress=50,
                     message="[Agent 2a] 正在生成复习大纲...")
        from agents.reconstruct_generate import ReconstructGenerateAgent
        gen = ReconstructGenerateAgent()
        outline, qa_csv = gen.process(extraction)

        _update_task(task_id, status="generating_qa", progress=75,
                     message="[Agent 2b] 正在生成 Q&A 题库...")

        # Step 4: Save outputs
        _update_task(task_id, status="saving", progress=90,
                     message="正在保存输出文件...")

        outline_path = exporter.save_outline_markdown(outline, course_name_final)
        qa_path = exporter.save_qa_csv(qa_csv, course_name_final)
        qa_count = qa_csv.count('\n') - 1

        report_path = exporter.save_full_report(
            outline, qa_csv, extraction, course_name_final,
            stats={
                "estimated_tokens": FileHandler.estimate_tokens(raw_text),
                "key_points_count": key_points_count,
                "qa_count": qa_count
            }
        )

        _update_task(task_id, status="done", progress=100,
                     message="处理完成!",
                     result={
                         "course_name": course_name_final,
                         "outline": outline,
                         "outline_path": outline_path,
                         "qa_csv": qa_csv,
                         "qa_path": qa_path,
                         "qa_count": qa_count,
                         "report_path": report_path,
                         "extraction": extraction,
                         "key_points_count": key_points_count,
                         "file_count": len(file_meta),
                         "total_chars": len(raw_text),
                     })

    except Exception as e:
        _update_task(task_id, status="error",
                     message=f"处理失败: {str(e)}",
                     error=traceback.format_exc())


# ── Static & template routes ───────────────────────────────────────

@app.route('/')
def index():
    """Serve the main frontend page."""
    return render_template('index.html')


@app.route('/output/<path:filename>')
def serve_output(filename):
    """Serve generated output files for download."""
    return send_from_directory(
        os.path.abspath(OUTPUT_DIR), filename, as_attachment=True
    )


# ── API routes ─────────────────────────────────────────────────────

@app.route('/api/upload', methods=['POST'])
def api_upload():
    """Upload one or more files, return saved paths."""
    if 'files' not in request.files:
        return jsonify({"error": "未上传任何文件"}), 400

    saved = []
    files = request.files.getlist('files')
    for f in files:
        if f.filename == '':
            continue
        # Sanitize filename
        safe_name = f.filename.replace('\\', '_').replace('/', '_')
        dest = os.path.join(UPLOAD_DIR, f"{uuid.uuid4().hex[:8]}_{safe_name}")
        f.save(dest)
        saved.append({"original": f.filename, "path": dest, "size": os.path.getsize(dest)})

    if not saved:
        return jsonify({"error": "未收到有效文件"}), 400

    return jsonify({"files": saved, "count": len(saved)})


@app.route('/api/start', methods=['POST'])
def api_start():
    """Start the processing pipeline with uploaded files."""
    data = request.get_json()
    if not data:
        return jsonify({"error": "请求体无效"}), 400

    file_paths = data.get('file_paths', [])
    course_name = data.get('course_name', '').strip()

    if not file_paths:
        return jsonify({"error": "请先上传文件"}), 400
    if not course_name:
        return jsonify({"error": "请输入课程名称"}), 400

    # Validate files exist
    for fp in file_paths:
        if not os.path.exists(fp):
            return jsonify({"error": f"文件不存在: {fp}"}), 400

    task_id = uuid.uuid4().hex[:12]
    tasks[task_id] = {
        "id": task_id,
        "status": "starting",
        "progress": 0,
        "message": "任务已创建，正在启动...",
        "course_name": course_name,
        "file_paths": file_paths,
        "created_at": time.time(),
        "updated_at": time.time(),
    }

    thread = threading.Thread(target=_run_pipeline,
                              args=(task_id, file_paths, course_name),
                              daemon=True)
    thread.start()

    return jsonify({"task_id": task_id, "status": "started"})


@app.route('/api/status/<task_id>')
def api_status(task_id):
    """Poll task status and progress."""
    task = tasks.get(task_id)
    if not task:
        return jsonify({"error": "任务不存在"}), 404

    return jsonify({
        "task_id": task_id,
        "status": task.get("status"),
        "progress": task.get("progress", 0),
        "message": task.get("message", ""),
        "course_name": task.get("course_name", ""),
    })


@app.route('/api/result/<task_id>')
def api_result(task_id):
    """Get full task result (only available when done)."""
    task = tasks.get(task_id)
    if not task:
        return jsonify({"error": "任务不存在"}), 404
    if task.get("status") != "done":
        return jsonify({"error": "任务尚未完成", "status": task.get("status")}), 409

    result = task.get("result", {})
    return jsonify({
        "task_id": task_id,
        "course_name": result.get("course_name"),
        "outline": result.get("outline"),
        "qa_csv": result.get("qa_csv"),
        "qa_count": result.get("qa_count"),
        "key_points_count": result.get("key_points_count"),
        "file_count": result.get("file_count"),
        "total_chars": result.get("total_chars"),
    })


# ── Quiz API ───────────────────────────────────────────────────────

# Store quiz sessions in memory: quiz_id -> {qa_pairs, current_index, stats, ...}
quiz_sessions: dict[str, dict] = {}


@app.route('/api/quiz/start', methods=['POST'])
def api_quiz_start():
    """Initialize a quiz session from a task's QA bank."""
    data = request.get_json()
    task_id = data.get('task_id', '')

    task = tasks.get(task_id)
    if not task or task.get("status") != "done":
        return jsonify({"error": "任务未完成，无法开始自测"}), 400

    qa_csv = task["result"].get("qa_csv", "")
    qa_pairs = _parse_qa_csv(qa_csv)
    if not qa_pairs:
        return jsonify({"error": "题库解析失败或为空"}), 400

    quiz_id = uuid.uuid4().hex[:8]
    quiz_sessions[quiz_id] = {
        "qa_pairs": qa_pairs,
        "remaining": list(range(len(qa_pairs))),
        "stats": {"correct": 0, "partial": 0, "incorrect": 0, "total": 0},
        "weak_topics": {},
        "current_index": None,
    }

    import random
    random.shuffle(quiz_sessions[quiz_id]["remaining"])

    return jsonify({"quiz_id": quiz_id, "total_questions": len(qa_pairs)})


@app.route('/api/quiz/<quiz_id>/next')
def api_quiz_next(quiz_id):
    """Get the next question for a quiz session."""
    session = quiz_sessions.get(quiz_id)
    if not session:
        return jsonify({"error": "自测会话不存在"}), 404

    remaining = session["remaining"]
    qa_pairs = session["qa_pairs"]

    if not remaining:
        return jsonify({"done": True, "stats": session["stats"]})

    import random
    # Occasionally prioritize weak topics
    weak = session["weak_topics"]
    if weak and random.random() < 0.3:
        weak_topic = random.choice(list(weak.keys()))
        candidates = [i for i in remaining
                      if qa_pairs[i].get("Topic", "") == weak_topic]
        if candidates:
            idx = random.choice(candidates)
            remaining.remove(idx)
        else:
            idx = remaining.pop()
    else:
        idx = remaining.pop()

    session["current_index"] = idx
    qa = qa_pairs[idx]

    return jsonify({
        "question_number": session["stats"]["total"] + 1,
        "total_questions": len(qa_pairs),
        "topic": qa.get("Topic", ""),
        "difficulty": qa.get("Difficulty", "medium"),
        "question": qa.get("Question", ""),
    })


@app.route('/api/quiz/<quiz_id>/evaluate', methods=['POST'])
def api_quiz_evaluate(quiz_id):
    """Evaluate user's answer using LLM."""
    session = quiz_sessions.get(quiz_id)
    if not session:
        return jsonify({"error": "自测会话不存在"}), 404

    data = request.get_json()
    user_answer = data.get('answer', '').strip()
    if not user_answer:
        return jsonify({"error": "请输入答案"}), 400

    idx = session.get("current_index")
    if idx is None:
        return jsonify({"error": "请先获取题目"}), 400

    qa = session["qa_pairs"][idx]

    # Call LLM to evaluate
    from agents.quiz import QuizAgent
    quiz_agent = QuizAgent.__new__(QuizAgent)
    quiz_agent.client = _make_quiz_client()
    with open("prompts/quiz.txt", "r", encoding="utf-8") as f:
        quiz_agent.system_prompt = f.read()

    evaluation = quiz_agent._evaluate(qa, user_answer)

    # Record stats
    result = evaluation.get("result", "partial")
    session["stats"]["total"] += 1
    if result in session["stats"]:
        session["stats"][result] += 1
    if result in ("partial", "incorrect"):
        topic = qa.get("Topic", "")
        session["weak_topics"][topic] = session["weak_topics"].get(topic, 0) + 1

    return jsonify({
        "evaluation": evaluation,
        "correct_answer": qa.get("Answer", ""),
        "stats": session["stats"],
        "weak_topics": session["weak_topics"],
    })


@app.route('/api/quiz/<quiz_id>/stats')
def api_quiz_stats(quiz_id):
    """Get current quiz stats."""
    session = quiz_sessions.get(quiz_id)
    if not session:
        return jsonify({"error": "自测会话不存在"}), 404

    total = session["stats"]["total"]
    accuracy = (session["stats"]["correct"] / total * 100) if total > 0 else 0
    return jsonify({
        "stats": session["stats"],
        "accuracy": round(accuracy, 1),
        "weak_topics": session["weak_topics"],
        "remaining": len(session["remaining"]),
    })


def _parse_qa_csv(csv_text: str) -> list[dict]:
    """Parse Q&A CSV text into list of dicts."""
    import csv
    import io

    # Clean up thinking artifacts if any
    lines = csv_text.strip().split('\n')
    cleaned = []
    for line in lines:
        if line.startswith('Topic,') or any(
            line.startswith(t) for t in ['写作', '听力', '阅读', '翻译', '汉译英']
        ):
            cleaned.append(line)
        elif cleaned and ',' in line:
            cleaned.append(line)

    if not cleaned:
        return []

    reader = csv.DictReader(io.StringIO('\n'.join(cleaned)))
    result = []
    for row in reader:
        if row.get('Question', '').strip():
            result.append(row)
    return result


def _make_quiz_client():
    """Create a lightweight Anthropic client for quiz evaluation."""
    import anthropic
    from config import get_api_key, get_base_url, ANTHROPIC_MODEL
    kwargs = {"api_key": get_api_key()}
    base_url = get_base_url()
    if base_url:
        kwargs["base_url"] = base_url
    return anthropic.Anthropic(**kwargs)


# ── Cleanup periodic task ────────────────────────────────────────────
import atexit


def cleanup():
    """Remove uploaded files on shutdown."""
    import shutil
    if os.path.exists(UPLOAD_DIR):
        shutil.rmtree(UPLOAD_DIR, ignore_errors=True)


atexit.register(cleanup)


# ── Main ─────────────────────────────────────────────────────────────

if __name__ == '__main__':
    print("=" * 50)
    print("  期末备考 Agent - Web 前端")
    print("  打开浏览器访问: http://localhost:5000")
    print("=" * 50)
    app.run(host='0.0.0.0', port=5000, debug=False, threaded=True)
