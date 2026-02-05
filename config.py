import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# ==== GitHub 配置 ====
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")
GITHUB_USERNAME = os.getenv("GITHUB_USERNAME", "")

# ==== LLM API 配置 ====
# List of API keys for rotation (split by comma and strip whitespace)
API_KEYS = [key.strip() for key in os.getenv("API_KEYS", "").split(",") if key.strip()]
API_BASE_URL = os.getenv("API_BASE_URL", "https://api.kourichat.com/v1")
MODEL_NAME = os.getenv("MODEL_NAME", "gemini-3-pro-preview")
TEMPERATURE = float(os.getenv("TEMPERATURE", "0.3"))

# ==== 分类设置 ====
MAX_CATEGORIES = int(os.getenv("MAX_CATEGORIES", "32"))
ENABLE_MULTI_CATEGORY = os.getenv("ENABLE_MULTI_CATEGORY", "true").lower() == "true"
MAX_CATEGORIES_PER_REPO = int(os.getenv("MAX_CATEGORIES_PER_REPO", "3"))
MIN_CATEGORIES_PER_REPO = int(os.getenv("MIN_CATEGORIES_PER_REPO", "1"))
CLASSIFICATION_PROMPT = os.getenv("CLASSIFICATION_PROMPT", "")
CATEGORY_PLANNING_PROMPT = os.getenv("CATEGORY_PLANNING_PROMPT", "")

# ==== 批处理设置 ====
MAX_WORKERS = int(os.getenv("MAX_WORKERS", "5"))
CLASSIFY_BATCH_SIZE = int(os.getenv("CLASSIFY_BATCH_SIZE", "20"))
BATCH_DELAY = float(os.getenv("BATCH_DELAY", "2"))
FETCH_README = os.getenv("FETCH_README", "true").lower() == "true"

# ==== Star Lists 设置 ====
LIST_IS_PRIVATE = os.getenv("LIST_IS_PRIVATE", "false").lower() == "true"
AUTO_APPLY_TO_GITHUB = os.getenv("AUTO_APPLY_TO_GITHUB", "false").lower() == "true"
DELETE_EXISTING_LISTS = os.getenv("DELETE_EXISTING_LISTS", "true").lower() == "true"
SKIP_AI_CLASSIFICATION = os.getenv("SKIP_AI_CLASSIFICATION", "false").lower() == "true"

# ==== 备份设置 ====
BACKUP_BEFORE_RUN = os.getenv("BACKUP_BEFORE_RUN", "true").lower() == "true"

# ==== 调试设置 ====
DEBUG_MODE = os.getenv("DEBUG_MODE", "false").lower() == "true"
DEBUG_LIMIT = int(os.getenv("DEBUG_LIMIT", "5"))

# ==== 文件路径 ====
TEMP_DIR = "temp"
OUTPUT_DIR = "output"
BACKUP_DIR = "backup"

# ==== Prompt 模板 ====
# 分类规划 Prompt (用于生成分类列表)
DEFAULT_CATEGORY_PLANNING_PROMPT = """你是一个 GitHub 仓库分类专家。

我将给你一组 GitHub 仓库的信息列表，请根据这些仓库的特点，设计一个合理的分类体系。

要求：
1. 分类数量不超过 {max_categories} 个
2. 分类名采用 "大类: 小类" 格式，例如 "Lang: Python", "AI: LLM", "Web: Frontend"
3. 分类名长度不超过 20 个字符
4. 分类应该覆盖所有仓库的主要用途
5. 分类应该尽量均匀，避免某个分类包含太多仓库

请以 JSON 数组格式返回分类列表，例如：
["Lang: Python", "AI: LLM", "Web: Frontend", ...]

只返回 JSON 数组，不要有其他内容。"""

# 仓库分类 Prompt (单分类模式)
DEFAULT_CLASSIFICATION_PROMPT_SINGLE = """你是一个 GitHub 仓库分类助手。

仓库信息：
- 名称：{name}
- 描述：{description}
- README 片段：{readme}

可选分类：{categories}

请从上述分类中选择最合适的一个分类。只返回分类名称，不要有其他内容。"""

# 仓库分类 Prompt (多分类模式)
DEFAULT_CLASSIFICATION_PROMPT_MULTI = """你是一个 GitHub 仓库分类助手。

仓库信息：
- 名称：{name}
- 描述：{description}
- README 片段：{readme}

可选分类：{categories}

请从上述分类中选择 {min_categories} 到 {max_categories} 个最合适的分类。
以 JSON 数组格式返回，例如：["分类1", "分类2"]

只返回 JSON 数组，不要有其他内容。"""


def get_category_planning_prompt() -> str:
    """获取分类规划 Prompt"""
    if CATEGORY_PLANNING_PROMPT:
        return CATEGORY_PLANNING_PROMPT
    return DEFAULT_CATEGORY_PLANNING_PROMPT.format(max_categories=MAX_CATEGORIES)


def get_classification_prompt(
    name: str, description: str, readme: str, categories: list[str]
) -> str:
    """获取仓库分类 Prompt"""
    categories_str = ", ".join(categories)

    if CLASSIFICATION_PROMPT:
        return CLASSIFICATION_PROMPT.format(
            name=name,
            description=description,
            readme=readme,
            categories=categories_str,
            min_categories=MIN_CATEGORIES_PER_REPO,
            max_categories=MAX_CATEGORIES_PER_REPO,
        )

    if ENABLE_MULTI_CATEGORY:
        return DEFAULT_CLASSIFICATION_PROMPT_MULTI.format(
            name=name,
            description=description,
            readme=readme,
            categories=categories_str,
            min_categories=MIN_CATEGORIES_PER_REPO,
            max_categories=MAX_CATEGORIES_PER_REPO,
        )
    else:
        return DEFAULT_CLASSIFICATION_PROMPT_SINGLE.format(
            name=name, description=description, readme=readme, categories=categories_str
        )
