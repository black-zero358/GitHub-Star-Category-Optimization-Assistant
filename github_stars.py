"""
GitHub Stars 操作模块
提供获取 Stars 列表、README 等功能
"""

import base64
import logging
from typing import Optional, Callable

from github_client import rest_api, rest_api_paginated, graphql_api, GitHubAPIError

logger = logging.getLogger("GitHubStars")


def fetch_all_starred_repos(
    token: str, on_progress: Optional[Callable[[int], None]] = None
) -> list[dict]:
    """
    获取用户的所有 Starred 仓库

    Args:
        token: GitHub Personal Access Token
        on_progress: 进度回调函数

    Returns:
        Starred 仓库列表
    """
    logger.info("开始获取 Starred 仓库列表...")
    repos = rest_api_paginated(
        token, "/user/starred?sort=created", on_progress=on_progress
    )
    logger.info(f"获取完成，共 {len(repos)} 个仓库")
    return repos


def fetch_repo_readme(token: str, owner: str, repo: str) -> Optional[str]:
    """
    获取仓库的 README 内容

    Args:
        token: GitHub Personal Access Token
        owner: 仓库所有者
        repo: 仓库名称

    Returns:
        README 内容 (解码后的文本)，如果不存在则返回 None
    """
    try:
        response = rest_api(token, f"/repos/{owner}/{repo}/readme")
        if "content" in response:
            # README 内容是 base64 编码的
            content = base64.b64decode(response["content"]).decode(
                "utf-8", errors="ignore"
            )
            return content
        return None
    except GitHubAPIError as e:
        if e.status_code == 404:
            return None
        raise


def get_repository_node_id(token: str, owner: str, repo: str) -> str:
    """
    获取仓库的 Node ID (GraphQL 操作需要)

    Args:
        token: GitHub Personal Access Token
        owner: 仓库所有者
        repo: 仓库名称

    Returns:
        仓库的 Node ID
    """
    query = """
        query GetRepositoryNodeId($owner: String!, $name: String!) {
            repository(owner: $owner, name: $name) {
                id
            }
        }
    """

    data = graphql_api(token, query, {"owner": owner, "name": repo})

    if not data.get("repository") or not data["repository"].get("id"):
        raise GitHubAPIError(f"无法获取仓库 {owner}/{repo} 的 Node ID")

    return data["repository"]["id"]


def get_repository_node_ids_batch(
    token: str, repos: list[tuple[str, str]]
) -> dict[str, str]:
    """
    批量获取多个仓库的 Node ID

    Args:
        token: GitHub Personal Access Token
        repos: (owner, repo) 元组列表

    Returns:
        {owner/repo: node_id} 映射
    """
    if not repos:
        return {}

    # 构建批量查询
    # 由于 GraphQL 查询有复杂度限制，每次最多查询 50 个
    result = {}
    batch_size = 50

    for i in range(0, len(repos), batch_size):
        batch = repos[i : i + batch_size]

        # 构建查询片段
        query_parts = []
        variables = {}

        for idx, (owner, repo) in enumerate(batch):
            alias = f"repo{idx}"
            query_parts.append(
                f"{alias}: repository(owner: $owner{idx}, name: $name{idx}) {{ id }}"
            )
            variables[f"owner{idx}"] = owner
            variables[f"name{idx}"] = repo

        # 构建变量声明
        var_declarations = ", ".join(
            f"$owner{idx}: String!, $name{idx}: String!" for idx in range(len(batch))
        )

        query = f"""
            query GetRepositoryNodeIds({var_declarations}) {{
                {chr(10).join(query_parts)}
            }}
        """

        try:
            data = graphql_api(token, query, variables)

            for idx, (owner, repo) in enumerate(batch):
                alias = f"repo{idx}"
                if data.get(alias) and data[alias].get("id"):
                    result[f"{owner}/{repo}"] = data[alias]["id"]
                else:
                    logger.warning(f"无法获取仓库 {owner}/{repo} 的 Node ID")

        except GitHubAPIError as e:
            logger.error(f"批量获取 Node ID 失败: {e}")
            # 回退到单个获取
            for owner, repo in batch:
                try:
                    node_id = get_repository_node_id(token, owner, repo)
                    result[f"{owner}/{repo}"] = node_id
                except GitHubAPIError:
                    logger.warning(f"无法获取仓库 {owner}/{repo} 的 Node ID")

    return result


def format_repo_for_classification(repo: dict) -> dict:
    """
    格式化仓库信息用于分类（精简版，只保留 AI 分类必需的字段）

    Args:
        repo: GitHub API 返回的仓库信息

    Returns:
        格式化后的仓库信息（精简）
    """
    return {
        "id": repo.get("node_id", ""),  # GraphQL 操作需要 node_id
        "full_name": repo.get("full_name", ""),
        "url": repo.get("html_url", ""),
        "description": repo.get("description") or "",
        "topics": repo.get("topics", []),
        "readme": None,  # 仅当 FETCH_README=true 时填充
    }
