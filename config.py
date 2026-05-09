import os
from dotenv import load_dotenv

load_dotenv()

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
ANTHROPIC_BASE_URL = os.getenv("ANTHROPIC_BASE_URL", "")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-6")
OUTPUT_DIR = os.getenv("OUTPUT_DIR", "./output")
MAX_TOKENS_PARSE = int(os.getenv("MAX_TOKENS_PARSE", "8000"))
MAX_TOKENS_GENERATE = int(os.getenv("MAX_TOKENS_GENERATE", "8000"))
TEMPERATURE_PARSE = 0.1
TEMPERATURE_GENERATE = 0.3
TEMPERATURE_QUIZ = 0.7
MAX_CHUNK_SIZE = 80000

def get_api_key():
    """Get API key, raising a clear error if not configured."""
    if not ANTHROPIC_API_KEY:
        raise ValueError(
            "未配置 ANTHROPIC_API_KEY。请:\n"
            "  1. 复制 .env.example 为 .env\n"
            "  2. 在 .env 中填入你的 API Key\n"
            "  或设置环境变量: set ANTHROPIC_API_KEY=your-key"
        )
    return ANTHROPIC_API_KEY

def get_base_url():
    """Get optional custom base URL for API proxy (e.g. DeepSeek)."""
    return ANTHROPIC_BASE_URL or None
