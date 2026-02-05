"""
GitHub Star Lists 操作模块 (使用 GraphQL API)
提供 Lists 的创建、删除、添加仓库等功能
"""

import logging
from typing import Optional, Callable

from github_client import graphql_api, GitHubAPIError

logger = logging.getLogger("GitHubLists")


def fetch_github_lists(token: str, username: str) -> list[dict]:
    """
    获取用户的所有 Star Lists

    Args:
        token: GitHub Personal Access Token
        username: GitHub 用户名

    Returns:
        Lists 列表，每个包含 id, name, description, items 等信息
    """
    logger.info(f"获取用户 {username} 的 Star Lists...")

    # 先获取所有 Lists (不包含 items)
    lists_query = """
        query FetchUserLists($username: String!, $cursor: String) {
            user(login: $username) {
                lists(first: 20, after: $cursor) {
                    totalCount
                    pageInfo {
                        hasNextPage
                        endCursor
                    }
                    nodes {
                        id
                        name
                        description
                        isPrivate
                        slug
                        createdAt
                        updatedAt
                        items(first: 0) {
                            totalCount
                        }
                    }
                }
            }
        }
    """

    all_lists = []
    cursor = None

    while True:
        data = graphql_api(token, lists_query, {"username": username, "cursor": cursor})

        if not data.get("user") or not data["user"].get("lists"):
            break

        lists_data = data["user"]["lists"]
        all_lists.extend(lists_data["nodes"])

        if not lists_data["pageInfo"]["hasNextPage"]:
            break
        cursor = lists_data["pageInfo"]["endCursor"]

    logger.info(f"获取到 {len(all_lists)} 个 Lists")
    return all_lists


def fetch_list_items(token: str, list_id: str) -> list[dict]:
    """
    获取单个 List 中的所有仓库

    Args:
        token: GitHub Personal Access Token
        list_id: List 的 Node ID

    Returns:
        仓库列表
    """
    items_query = """
        query FetchListItems($listId: ID!, $cursor: String) {
            node(id: $listId) {
                ... on UserList {
                    items(first: 50, after: $cursor) {
                        pageInfo {
                            hasNextPage
                            endCursor
                        }
                        nodes {
                            __typename
                            ... on Repository {
                                id
                                name
                                url
                                isPrivate
                                description
                                stargazerCount
                                owner { login }
                            }
                        }
                    }
                }
            }
        }
    """

    all_items = []
    cursor = None

    while True:
        data = graphql_api(token, items_query, {"listId": list_id, "cursor": cursor})

        if not data.get("node") or not data["node"].get("items"):
            break

        items_data = data["node"]["items"]
        all_items.extend(items_data["nodes"])

        if not items_data["pageInfo"]["hasNextPage"]:
            break
        cursor = items_data["pageInfo"]["endCursor"]

    # 只保留 Repository 类型
    return [item for item in all_items if item.get("__typename") == "Repository"]


def fetch_github_lists_with_items(
    token: str, username: str, on_progress: Optional[Callable[[int, int], None]] = None
) -> list[dict]:
    """
    获取所有 Lists 及其包含的仓库

    Args:
        token: GitHub Personal Access Token
        username: GitHub 用户名
        on_progress: 进度回调 (当前数, 总数)

    Returns:
        完整的 Lists 信息列表
    """
    lists = fetch_github_lists(token, username)
    total = len(lists)

    for idx, lst in enumerate(lists):
        lst["repositories"] = fetch_list_items(token, lst["id"])
        if on_progress:
            on_progress(idx + 1, total)

    return lists


def create_github_list(
    token: str, name: str, description: Optional[str] = None, is_private: bool = False
) -> dict:
    """
    创建新的 Star List

    Args:
        token: GitHub Personal Access Token
        name: List 名称 (最多20字符)
        description: List 描述
        is_private: 是否为私有 List

    Returns:
        创建的 List 信息
    """
    mutation = """
        mutation CreateUserList($name: String!, $description: String, $isPrivate: Boolean!) {
            createUserList(input: {
                name: $name,
                description: $description,
                isPrivate: $isPrivate
            }) {
                list {
                    id
                    name
                    description
                    isPrivate
                    slug
                    createdAt
                }
            }
        }
    """

    # 确保名称不超过20字符
    if len(name) > 20:
        name = name[:20]

    data = graphql_api(
        token,
        mutation,
        {"name": name, "description": description, "isPrivate": is_private},
    )

    logger.info(f"创建 List: {name}")
    return data["createUserList"]["list"]


def delete_github_list(token: str, list_id: str) -> bool:
    """
    删除 Star List

    Args:
        token: GitHub Personal Access Token
        list_id: List 的 Node ID

    Returns:
        是否删除成功
    """
    mutation = """
        mutation DeleteUserList($listId: ID!) {
            deleteUserList(input: {
                listId: $listId
            }) {
                user {
                    login
                }
            }
        }
    """

    try:
        graphql_api(token, mutation, {"listId": list_id})
        return True
    except GitHubAPIError as e:
        logger.error(f"删除 List 失败: {e}")
        return False


def delete_all_github_lists(
    token: str, username: str, on_progress: Optional[Callable[[int, int], None]] = None
) -> int:
    """
    删除用户所有的 Star Lists

    Args:
        token: GitHub Personal Access Token
        username: GitHub 用户名
        on_progress: 进度回调 (已删除数, 总数)

    Returns:
        成功删除的数量
    """
    lists = fetch_github_lists(token, username)
    total = len(lists)
    deleted = 0

    logger.info(f"开始删除 {total} 个 Lists...")

    for idx, lst in enumerate(lists):
        if delete_github_list(token, lst["id"]):
            deleted += 1
            logger.info(f"删除 List: {lst['name']}")

        if on_progress:
            on_progress(idx + 1, total)

    logger.info(f"删除完成，共删除 {deleted}/{total} 个 Lists")
    return deleted


def add_repo_to_lists(token: str, repository_id: str, list_ids: list[str]) -> dict:
    """
    将仓库添加到一个或多个 Lists

    Args:
        token: GitHub Personal Access Token
        repository_id: 仓库的 Node ID
        list_ids: List 的 Node ID 列表

    Returns:
        操作结果
    """
    if not list_ids:
        raise ValueError("list_ids 不能为空")

    mutation = """
        mutation AddRepoToLists($itemId: ID!, $listIds: [ID!]!) {
            updateUserListsForItem(input: {
                itemId: $itemId,
                listIds: $listIds
            }) {
                lists {
                    id
                    name
                }
                item {
                    ... on Repository {
                        name
                        url
                    }
                }
            }
        }
    """

    data = graphql_api(token, mutation, {"itemId": repository_id, "listIds": list_ids})

    return data["updateUserListsForItem"]


def remove_repo_from_all_lists(token: str, repository_id: str) -> dict:
    """
    将仓库从所有 Lists 中移除

    Args:
        token: GitHub Personal Access Token
        repository_id: 仓库的 Node ID

    Returns:
        操作结果
    """
    mutation = """
        mutation RemoveRepoFromAllLists($itemId: ID!) {
            updateUserListsForItem(input: {
                itemId: $itemId,
                listIds: []
            }) {
                item {
                    ... on Repository {
                        name
                        url
                    }
                }
            }
        }
    """

    data = graphql_api(token, mutation, {"itemId": repository_id})
    return data["updateUserListsForItem"]


def create_lists_batch(
    token: str,
    categories: list[str],
    is_private: bool = False,
    on_progress: Optional[Callable[[int, int], None]] = None,
) -> dict[str, str]:
    """
    批量创建 Lists

    Args:
        token: GitHub Personal Access Token
        categories: 分类名称列表
        is_private: 是否为私有
        on_progress: 进度回调 (已创建数, 总数)

    Returns:
        {分类名: List ID} 映射
    """
    result = {}
    total = len(categories)

    for idx, category in enumerate(categories):
        try:
            lst = create_github_list(token, category, is_private=is_private)
            result[category] = lst["id"]
        except GitHubAPIError as e:
            logger.error(f"创建 List '{category}' 失败: {e}")

        if on_progress:
            on_progress(idx + 1, total)

    return result
