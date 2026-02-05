"""
GitHub API 客户端模块
提供 REST API 和 GraphQL API 的统一接口
"""

import time
import logging
from typing import Any, Optional, Callable
import requests

logger = logging.getLogger("GitHubClient")

GITHUB_API_URL = "https://api.github.com"
GITHUB_GRAPHQL_URL = "https://api.github.com/graphql"
USER_AGENT = "GitHub-Star-Category-Optimizer"

# 重试配置
MAX_RETRIES = 3
INITIAL_DELAY_MS = 1000


class GitHubAPIError(Exception):
    """GitHub API 错误"""

    def __init__(
        self,
        message: str,
        status_code: Optional[int] = None,
        errors: Optional[list] = None,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.errors = errors


def _is_retryable_status(status_code: int) -> bool:
    """判断是否为可重试的状态码"""
    return status_code >= 500 or status_code == 429


def rest_api(
    token: str,
    endpoint: str,
    method: str = "GET",
    data: Optional[dict] = None,
    headers: Optional[dict] = None,
) -> dict:
    """
    执行 GitHub REST API 请求

    Args:
        token: GitHub Personal Access Token
        endpoint: API 端点 (例如 "/user/starred")
        method: HTTP 方法
        data: 请求体数据
        headers: 额外的请求头

    Returns:
        API 响应数据
    """
    url = endpoint if endpoint.startswith("http") else f"{GITHUB_API_URL}{endpoint}"

    request_headers = {
        "User-Agent": USER_AGENT,
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if headers:
        request_headers.update(headers)

    last_error = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            response = requests.request(
                method=method, url=url, headers=request_headers, json=data, timeout=30
            )

            if response.ok:
                if response.status_code == 204:  # No Content
                    return {}
                return response.json()

            if _is_retryable_status(response.status_code):
                if attempt < MAX_RETRIES:
                    delay = (INITIAL_DELAY_MS / 1000) * (2**attempt)
                    logger.warning(
                        f"服务器错误 ({response.status_code})，{delay}秒后重试... ({attempt + 1}/{MAX_RETRIES})"
                    )
                    time.sleep(delay)
                    continue

            raise GitHubAPIError(
                f"GitHub API 请求失败 ({response.status_code}): {response.text}",
                status_code=response.status_code,
            )

        except requests.RequestException as e:
            last_error = e
            if attempt < MAX_RETRIES:
                delay = (INITIAL_DELAY_MS / 1000) * (2**attempt)
                logger.warning(
                    f"网络错误，{delay}秒后重试... ({attempt + 1}/{MAX_RETRIES}): {e}"
                )
                time.sleep(delay)
                continue

    raise GitHubAPIError(f"请求失败：{last_error}")


def rest_api_paginated(
    token: str,
    endpoint: str,
    on_progress: Optional[Callable[[int], None]] = None,
    per_page: int = 100,
) -> list:
    """
    分页获取 REST API 数据

    Args:
        token: GitHub Personal Access Token
        endpoint: API 端点
        on_progress: 进度回调函数 (当前数量)
        per_page: 每页数量 (最大100)

    Returns:
        所有页的数据列表
    """
    all_items = []
    page = 1
    separator = "&" if "?" in endpoint else "?"

    while True:
        paginated_endpoint = f"{endpoint}{separator}page={page}&per_page={per_page}"
        items = rest_api(token, paginated_endpoint)

        if not isinstance(items, list):
            break

        all_items.extend(items)

        if on_progress:
            on_progress(len(all_items))

        if len(items) < per_page:
            break

        page += 1

    return all_items


def graphql_api(token: str, query: str, variables: Optional[dict] = None) -> dict:
    """
    执行 GitHub GraphQL API 请求

    Args:
        token: GitHub Personal Access Token
        query: GraphQL 查询
        variables: 查询变量

    Returns:
        GraphQL 响应的 data 部分
    """
    headers = {
        "User-Agent": USER_AGENT,
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }

    payload = {"query": query}
    if variables:
        payload["variables"] = variables

    last_error = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            response = requests.post(
                GITHUB_GRAPHQL_URL, headers=headers, json=payload, timeout=30
            )

            if response.ok:
                result = response.json()

                if "errors" in result:
                    error_msgs = [e.get("message", str(e)) for e in result["errors"]]
                    raise GitHubAPIError(
                        f"GraphQL 错误: {', '.join(error_msgs)}",
                        errors=result["errors"],
                    )

                if "data" not in result:
                    raise GitHubAPIError("GitHub API 返回空数据")

                return result["data"]

            if _is_retryable_status(response.status_code):
                if attempt < MAX_RETRIES:
                    delay = (INITIAL_DELAY_MS / 1000) * (2**attempt)
                    logger.warning(
                        f"服务器错误 ({response.status_code})，{delay}秒后重试... ({attempt + 1}/{MAX_RETRIES})"
                    )
                    time.sleep(delay)
                    continue

            raise GitHubAPIError(
                f"GitHub API 请求失败 ({response.status_code}): {response.text}",
                status_code=response.status_code,
            )

        except requests.RequestException as e:
            last_error = e
            if attempt < MAX_RETRIES:
                delay = (INITIAL_DELAY_MS / 1000) * (2**attempt)
                logger.warning(
                    f"网络错误，{delay}秒后重试... ({attempt + 1}/{MAX_RETRIES}): {e}"
                )
                time.sleep(delay)
                continue

    raise GitHubAPIError(f"请求失败：{last_error}")


def verify_token(token: str) -> dict:
    """
    验证 GitHub Token 是否有效

    Args:
        token: GitHub Personal Access Token

    Returns:
        当前用户信息
    """
    return rest_api(token, "/user")
