"""
GitHub Star 分类助手 - 主程序
自动化工作流：备份 → 获取 Stars → AI 分类 → 创建 Lists → 添加仓库
"""

import os
import sys
import json
import time
import logging
import argparse
from datetime import datetime
from typing import Optional
from concurrent.futures import ThreadPoolExecutor, as_completed
from tqdm import tqdm
import openai

import config
from github_client import verify_token, GitHubAPIError
from github_stars import (
    fetch_all_starred_repos,
    fetch_repo_readme,
    format_repo_for_classification,
)
from github_lists import (
    fetch_github_lists_with_items,
    delete_all_github_lists,
    create_lists_batch,
    add_repo_to_lists,
)

# ==== 日志配置 ====
logger = logging.getLogger("StarClassifier")
logger.setLevel(logging.DEBUG)

c_handler = logging.StreamHandler(sys.stdout)
f_handler = logging.FileHandler("classifier.log", encoding="utf-8")
c_handler.setLevel(logging.INFO)
f_handler.setLevel(logging.DEBUG)

log_format = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
c_handler.setFormatter(log_format)
f_handler.setFormatter(log_format)
logger.addHandler(c_handler)
logger.addHandler(f_handler)


def ensure_dirs():
    """确保必要的目录存在"""
    for dir_path in [config.TEMP_DIR, config.OUTPUT_DIR, config.BACKUP_DIR]:
        os.makedirs(dir_path, exist_ok=True)


def save_json(data: any, filepath: str):
    """保存数据到 JSON 文件"""
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    logger.info(f"已保存: {filepath}")


def load_json(filepath: str) -> any:
    """从 JSON 文件加载数据"""
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)


# ==== Step 0: 备份 ====
def step0_backup(token: str, username: str) -> str:
    """
    备份现有的 Stars 和 Lists 数据

    Returns:
        备份文件路径
    """
    if not config.BACKUP_BEFORE_RUN:
        logger.info("备份已禁用，跳过")
        return ""

    logger.info("开始备份现有数据...")

    # 获取 Stars
    stars = fetch_all_starred_repos(token)

    # 获取 Lists (包含仓库)
    lists = fetch_github_lists_with_items(
        token,
        username,
        on_progress=lambda cur, tot: logger.info(f"获取 Lists 进度: {cur}/{tot}"),
    )

    backup_data = {
        "backup_time": datetime.now().isoformat(),
        "username": username,
        "stars_count": len(stars),
        "lists_count": len(lists),
        "stars": stars,
        "lists": lists,
    }

    # 生成备份文件名
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = os.path.join(config.BACKUP_DIR, f"backup_{timestamp}.json")

    save_json(backup_data, backup_path)
    logger.info(f"备份完成: {len(stars)} 个 Stars, {len(lists)} 个 Lists")

    return backup_path


# ==== Step 1: 获取 Stars ====
def step1_fetch_stars(token: str) -> list[dict]:
    """
    获取所有 Starred 仓库并保存

    Returns:
        格式化后的仓库列表
    """
    logger.info("Step 1: 获取 Starred 仓库...")

    raw_repos = fetch_all_starred_repos(
        token, on_progress=lambda n: logger.info(f"已获取 {n} 个仓库")
    )

    # 格式化仓库信息
    repos = [format_repo_for_classification(r) for r in raw_repos]

    # 如果开启了 README 获取
    if config.FETCH_README:
        logger.info("获取仓库 README...")

        # 并发获取 README
        with ThreadPoolExecutor(max_workers=config.MAX_WORKERS) as executor:
            futures = {}
            for repo in repos:
                # 从 full_name 解析 owner/name
                parts = repo["full_name"].split("/", 1)
                if len(parts) == 2:
                    owner, name = parts
                    future = executor.submit(fetch_repo_readme, token, owner, name)
                    futures[future] = repo

            for future in tqdm(
                as_completed(futures), total=len(futures), desc="获取 README"
            ):
                repo = futures[future]
                try:
                    readme = future.result()
                    # 只保留前 3000 字符
                    repo["readme"] = readme[:3000] if readme else ""
                except Exception as e:
                    logger.debug(f"获取 README 失败 {repo['full_name']}: {e}")
                    repo["readme"] = ""

    # 调试模式限制数量
    if config.DEBUG_MODE:
        logger.info(f"调试模式: 限制为 {config.DEBUG_LIMIT} 个仓库")
        repos = repos[: config.DEBUG_LIMIT]

    # 保存到临时文件
    output_path = os.path.join(config.TEMP_DIR, "01_starred_repos.json")
    save_json(repos, output_path)

    return repos


# ==== Step 2: AI 规划分类 ====
def step2_plan_categories(repos: list[dict]) -> list[str]:
    """
    使用 AI 分析仓库并规划分类

    Returns:
        分类列表
    """
    logger.info("Step 2: AI 规划分类...")

    # 准备仓库摘要信息
    repo_summaries = []
    for repo in repos:
        summary = f"- {repo['full_name']}: {repo['description'][:100] if repo['description'] else '无描述'}"
        if repo.get("topics"):
            summary += f" [标签: {', '.join(repo['topics'][:5])}]"
        repo_summaries.append(summary)

    # 构建 Prompt
    prompt = config.get_category_planning_prompt()
    user_content = (
        f"以下是需要分类的 GitHub 仓库列表 ({len(repos)} 个):\n\n"
        + "\n".join(repo_summaries)
    )

    # 调用 LLM
    client = openai.OpenAI(
        api_key=config.API_KEYS[0] if config.API_KEYS else "",
        base_url=config.API_BASE_URL,
    )

    logger.info("调用 AI 进行分类规划...")
    response = client.chat.completions.create(
        model=config.MODEL_NAME,
        messages=[
            {"role": "system", "content": prompt},
            {"role": "user", "content": user_content},
        ],
        temperature=config.TEMPERATURE,
        max_tokens=1024,
    )

    result = response.choices[0].message.content.strip()
    logger.debug(f"AI 返回: {result}")

    # 解析 JSON 数组
    try:
        # 尝试提取 JSON 数组
        import re

        json_match = re.search(r"\[.*\]", result, re.DOTALL)
        if json_match:
            categories = json.loads(json_match.group())
        else:
            categories = json.loads(result)

        # 确保不超过限制
        categories = categories[: config.MAX_CATEGORIES]

        # 确保每个分类名不超过20字符
        categories = [c[:20] for c in categories]

    except json.JSONDecodeError as e:
        logger.error(f"解析分类结果失败: {e}")
        logger.error(f"原始返回: {result}")
        # 使用默认分类
        categories = ["Uncategorized"]

    logger.info(f"规划了 {len(categories)} 个分类: {categories}")

    # 保存到临时文件
    output_path = os.path.join(config.TEMP_DIR, "02_planned_categories.json")
    save_json(categories, output_path)

    return categories


# ==== Step 3: AI 分类仓库 ====
def classify_single_repo(repo: dict, categories: list[str]) -> dict:
    """对单个仓库进行分类"""
    # 安全获取字段，处理 None 值
    description = repo.get("description") or ""
    readme = repo.get("readme") or ""

    prompt = config.get_classification_prompt(
        name=repo["full_name"],
        description=description,
        readme=readme[:1500],
        categories=categories,
    )

    client = openai.OpenAI(
        api_key=config.API_KEYS[0] if config.API_KEYS else "",
        base_url=config.API_BASE_URL,
    )

    try:
        response = client.chat.completions.create(
            model=config.MODEL_NAME,
            messages=[
                {
                    "role": "system",
                    "content": "你是一个精确的分类助手，只返回请求的格式，不要有其他内容。",
                },
                {"role": "user", "content": prompt},
            ],
            temperature=config.TEMPERATURE,
            max_tokens=128,
        )

        # 检查返回值是否有效
        if not response.choices or not response.choices[0].message:
            logger.warning(f"{repo['full_name']}: AI 返回为空，使用默认分类")
            repo["categories"] = [categories[0]] if categories else ["Uncategorized"]
            return repo

        content = response.choices[0].message.content
        if content is None:
            # DeepSeek-R1 等思维链模型可能 content 为 None，尝试获取 reasoning_content
            reasoning = getattr(response.choices[0].message, "reasoning_content", None)
            if reasoning:
                logger.debug(f"{repo['full_name']}: 使用 reasoning_content")
                content = reasoning
            else:
                logger.warning(f"{repo['full_name']}: AI 返回内容为空，使用默认分类")
                repo["categories"] = (
                    [categories[0]] if categories else ["Uncategorized"]
                )
                return repo

        result = content.strip()

        # 解析结果
        if config.ENABLE_MULTI_CATEGORY:
            # 多分类模式：期望 JSON 数组
            try:
                import re

                json_match = re.search(r"\[.*\]", result, re.DOTALL)
                if json_match:
                    assigned = json.loads(json_match.group())
                else:
                    assigned = json.loads(result)
                # 过滤无效分类
                assigned = [c for c in assigned if c in categories]
                if not assigned:
                    assigned = [categories[0]] if categories else ["Uncategorized"]
            except:
                # 解析失败，尝试匹配已知分类
                assigned = [c for c in categories if c.lower() in result.lower()]
                if not assigned:
                    assigned = [categories[0]] if categories else ["Uncategorized"]
        else:
            # 单分类模式
            if result in categories:
                assigned = [result]
            else:
                # 尝试模糊匹配
                assigned = [c for c in categories if c.lower() in result.lower()]
                if not assigned:
                    assigned = [categories[0]] if categories else ["Uncategorized"]

        repo["categories"] = assigned
        logger.debug(f"{repo['full_name']} -> {assigned}")

    except Exception as e:
        logger.error(f"分类失败 {repo['full_name']}: {e}")
        repo["categories"] = ["Error"]

    return repo


def step3_classify_repos(repos: list[dict], categories: list[str]) -> list[dict]:
    """
    使用 AI 对所有仓库进行分类

    Returns:
        分类后的仓库列表
    """
    logger.info(f"Step 3: AI 分类 {len(repos)} 个仓库...")

    # 分批处理
    batch_size = config.CLASSIFY_BATCH_SIZE
    classified = []

    with ThreadPoolExecutor(max_workers=config.MAX_WORKERS) as executor:
        futures = {
            executor.submit(classify_single_repo, repo, categories): repo
            for repo in repos
        }

        for future in tqdm(as_completed(futures), total=len(futures), desc="分类仓库"):
            try:
                result = future.result()
                classified.append(result)
            except Exception as e:
                repo = futures[future]
                logger.error(f"分类异常 {repo['full_name']}: {e}")
                repo["categories"] = ["Error"]
                classified.append(repo)

    # 保存到临时文件
    output_path = os.path.join(config.TEMP_DIR, "03_classified_repos.json")
    save_json(classified, output_path)

    # 生成最终输出
    final_output = {
        "generated_at": datetime.now().isoformat(),
        "total_repos": len(classified),
        "categories": categories,
        "repos": [
            {"name": r["full_name"], "url": r["url"], "categories": r["categories"]}
            for r in classified
        ],
    }

    final_path = os.path.join(config.OUTPUT_DIR, "final_classification.json")
    save_json(final_output, final_path)

    return classified


# ==== Step 4: 应用到 GitHub ====
def step4_apply_to_github(
    token: str, username: str, repos: list[dict], categories: list[str]
) -> dict:
    """
    将分类结果应用到 GitHub Star Lists

    Returns:
        执行结果统计
    """
    logger.info("Step 4: 应用分类到 GitHub...")

    # 删除现有 Lists
    if config.DELETE_EXISTING_LISTS:
        logger.info("删除现有 Lists...")
        delete_all_github_lists(
            token,
            username,
            on_progress=lambda cur, tot: logger.info(f"删除进度: {cur}/{tot}"),
        )
        time.sleep(2)  # 等待 API 同步

    # 创建新 Lists
    logger.info("创建新的 Lists...")
    list_id_map = create_lists_batch(
        token,
        categories,
        is_private=config.LIST_IS_PRIVATE,
        on_progress=lambda cur, tot: logger.info(f"创建进度: {cur}/{tot}"),
    )

    logger.info(f"创建了 {len(list_id_map)} 个 Lists")

    # 现在 repo["id"] 已经是 node_id，直接使用
    logger.info("准备添加仓库到 Lists...")

    # 将仓库添加到 Lists
    logger.info("将仓库添加到对应 Lists...")
    success = 0
    failed = 0

    for repo in tqdm(repos, desc="添加到 Lists"):
        full_name = repo["full_name"]
        node_id = repo.get("id")  # 精简格式中 id 就是 node_id

        if not node_id:
            logger.warning(f"仓库缺少 Node ID: {full_name}")
            failed += 1
            continue

        # 获取要添加到的 List IDs
        list_ids = [
            list_id_map[c] for c in repo.get("categories", []) if c in list_id_map
        ]

        if not list_ids:
            logger.warning(f"仓库 {full_name} 没有有效分类")
            failed += 1
            continue

        try:
            add_repo_to_lists(token, node_id, list_ids)
            success += 1
        except Exception as e:
            logger.error(f"添加失败 {full_name}: {e}")
            failed += 1

        # 小延迟避免触发限流
        time.sleep(0.1)

    result = {"success": success, "failed": failed, "total": len(repos)}

    logger.info(f"应用完成: 成功 {success}, 失败 {failed}")
    return result


# ==== 完整工作流 ====
def run_full_workflow(dry_run: bool = False):
    """运行完整的自动化工作流"""
    ensure_dirs()

    # 验证配置
    if not config.GITHUB_TOKEN:
        logger.error("未配置 GITHUB_TOKEN")
        return

    if not config.GITHUB_USERNAME:
        logger.error("未配置 GITHUB_USERNAME")
        return

    # 验证 Token
    logger.info("验证 GitHub Token...")
    try:
        user_info = verify_token(config.GITHUB_TOKEN)
        logger.info(f"已登录为: {user_info.get('login')}")
    except GitHubAPIError as e:
        logger.error(f"Token 验证失败: {e}")
        return

    # Step 0: 备份
    step0_backup(config.GITHUB_TOKEN, config.GITHUB_USERNAME)

    # Step 1: 获取 Stars
    repos = step1_fetch_stars(config.GITHUB_TOKEN)

    if not repos:
        logger.warning("没有找到 Starred 仓库")
        return

    # 如果跳过 AI 分类，到此结束
    if config.SKIP_AI_CLASSIFICATION:
        logger.info("SKIP_AI_CLASSIFICATION=true，跳过 AI 分类")
        logger.info(f"Stars 数据已保存到 {config.TEMP_DIR}/01_starred_repos.json")
        logger.info("工作流完成!")
        return

    # 检查 API_KEYS 配置（仅 AI 分类需要）
    if not config.API_KEYS:
        logger.error("未配置 API_KEYS，无法进行 AI 分类")
        return

    # Step 2: 规划分类
    categories = step2_plan_categories(repos)

    # Step 3: 分类仓库
    classified = step3_classify_repos(repos, categories)

    # Step 4: 应用到 GitHub (如果不是 dry-run)
    if dry_run:
        logger.info("Dry-run 模式，不应用到 GitHub")
        logger.info(f"分类结果已保存到 {config.OUTPUT_DIR}/final_classification.json")
    elif config.AUTO_APPLY_TO_GITHUB:
        step4_apply_to_github(
            config.GITHUB_TOKEN, config.GITHUB_USERNAME, classified, categories
        )
    else:
        logger.info("AUTO_APPLY_TO_GITHUB=false，不自动应用到 GitHub")
        logger.info(f"分类结果已保存到 {config.OUTPUT_DIR}/final_classification.json")
        logger.info("如需应用，请设置 AUTO_APPLY_TO_GITHUB=true 后重新运行")

    logger.info("工作流完成!")


def main():
    parser = argparse.ArgumentParser(description="GitHub Star 分类助手")
    parser.add_argument(
        "--dry-run", action="store_true", help="仅生成分类结果，不应用到 GitHub"
    )
    parser.add_argument(
        "--step",
        choices=["backup", "fetch", "plan", "classify", "apply"],
        help="仅执行指定步骤",
    )
    parser.add_argument("--from-temp", action="store_true", help="从临时文件续传")

    args = parser.parse_args()

    ensure_dirs()

    if args.step:
        # 单步执行模式
        if args.step == "backup":
            step0_backup(config.GITHUB_TOKEN, config.GITHUB_USERNAME)
        elif args.step == "fetch":
            step1_fetch_stars(config.GITHUB_TOKEN)
        elif args.step == "plan":
            repos = load_json(os.path.join(config.TEMP_DIR, "01_starred_repos.json"))
            step2_plan_categories(repos)
        elif args.step == "classify":
            repos = load_json(os.path.join(config.TEMP_DIR, "01_starred_repos.json"))
            categories = load_json(
                os.path.join(config.TEMP_DIR, "02_planned_categories.json")
            )
            step3_classify_repos(repos, categories)
        elif args.step == "apply":
            classified = load_json(
                os.path.join(config.TEMP_DIR, "03_classified_repos.json")
            )
            categories = load_json(
                os.path.join(config.TEMP_DIR, "02_planned_categories.json")
            )
            step4_apply_to_github(
                config.GITHUB_TOKEN, config.GITHUB_USERNAME, classified, categories
            )
    else:
        # 完整工作流
        run_full_workflow(dry_run=args.dry_run)


if __name__ == "__main__":
    main()
