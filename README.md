# 期末备考知识库萃取与复习资料自动生成 Agent

基于多 Agent 协作的智能备考系统。上传课件/笔记/教材，自动生成结构化复习大纲 + Anki 记忆卡片题库 + 互动自测。

## 效果

将原本 **2-3 天的手动整理资料工作压缩到 15 分钟内完成**，效率提升约 200 倍。单门课程稳定消耗 5-10 万 Token。

## 三层 Agent 架构

| Agent | 职责 | 输入 | 输出 |
|-------|------|------|------|
| 解析与降噪 | 从非结构化文本提取知识点，剔除废话 | PDF/PPT/DOCX/TXT/MD | 结构化 JSON |
| 重构与生成 | 生成复习大纲 + Q&A 题库 | JSON 知识点 | Markdown 大纲 + CSV 题库 |
| 抽查自测 | 互动式提问并 LLM 评估回答 | CSV 题库 | 逐题反馈 + 薄弱章节统计 |

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置 API Key

```bash
cp .env.example .env
# 编辑 .env 文件，填入你的 API Key 和模型配置
```

支持 Anthropic 官方 API 和 DeepSeek 等第三方兼容端点：

```env
ANTHROPIC_API_KEY=your-key-here
ANTHROPIC_BASE_URL=https://api.deepseek.com/anthropic  # 可选，使用代理时填写
ANTHROPIC_MODEL=claude-sonnet-4-6
```

### 3. 启动 Web 界面（推荐）

```bash
python server.py
# 浏览器打开 http://localhost:5000
```

拖拽上传文件 → 输入课程名 → 点击开始 → 查看结果。

### 4. 命令行模式

```bash
# 完整流程
python main.py full --course "软件技术基础" --files ./materials/*.pdf ./notes.txt

# 仅解析降噪
python main.py parse --course "数据库原理" --files ./slides.pdf

# 从已有 JSON 生成复习资料
python main.py generate --course "数据库原理" --input ./output/extraction.json

# 互动自测
python main.py quiz --qa-file ./output/题库.csv
```

## 支持的文件格式

PDF、PPTX、DOCX、TXT、Markdown

## 输出文件

- `_复习大纲.md` — 含对比表格、易错点标注、考点预测的结构化大纲
- `_题库.csv` — 可直接导入 Anki 的 Q&A 记忆卡片
- `_完整报告.md` — 大纲 + 知识点附录的完整报告
- `_extraction.json` — 中间产物，可复用于二次生成

## 项目结构

```
├── main.py              # CLI 命令行入口
├── server.py            # Flask Web 服务器
├── config.py            # 全局配置
├── agents/              # 三层 Agent 核心逻辑
│   ├── parse_denoise.py
│   ├── reconstruct_generate.py
│   └── quiz.py
├── prompts/             # 系统提示词（可独立编辑）
├── utils/               # 文件处理 + 导出工具
├── templates/           # Web 前端界面
└── sample_materials/    # 示例测试资料
```

## 定制提示词

所有系统提示词存放在 `prompts/` 目录下，可直接编辑 `.txt` 文件调整输出风格和内容侧重，无需修改代码。
