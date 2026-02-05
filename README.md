# GitHub Star Category Optimization Assistant

🌟 基于 AI 的 GitHub Stars 自动分类管理工具，让你的 Star 仓库井井有条！

## ✨ 功能特性

- **自动获取 Stars** - 使用 GitHub Token 自动获取所有 Starred 仓库
- **AI 智能分类** - 使用 LLM (支持 Gemini、DeepSeek 等) 自动规划分类并对仓库进行分类
- **GitHub Lists 集成** - 自动创建 Star Lists 并将仓库添加到对应分类
- **多分类支持** - 一个仓库可以属于多个分类
- **断点续传** - 支持分步执行，可从任意步骤恢复
- **自动备份** - 运行前自动备份现有 Stars 和 Lists

## 📁 项目结构

```
├── classifier.py       # 主程序入口，包含完整工作流
├── config.py           # 配置管理，加载环境变量
├── github_client.py    # GitHub API 客户端（REST + GraphQL）
├── github_stars.py     # Stars 相关操作（获取 Stars、README）
├── github_lists.py     # Lists 相关操作（创建、删除、添加仓库）
├── .env                # 环境变量配置（需自行创建）
├── .env.example        # 环境变量示例
├── requirements.txt    # Python 依赖
├── temp/               # 临时文件目录
│   ├── 01_starred_repos.json       # 获取的 Stars 数据
│   ├── 02_planned_categories.json  # AI 规划的分类
│   └── 03_classified_repos.json    # 分类后的仓库数据
├── output/             # 输出目录
│   └── final_classification.json   # 最终分类结果
└── backup/             # 备份目录
    └── backup_YYYYMMDD_HHMMSS.json # 备份文件
```

## 🔄 处理流程

```mermaid
flowchart TD
    A[开始] --> B{BACKUP_BEFORE_RUN?}
    B -->|是| C[Step 0: 备份现有 Stars 和 Lists]
    B -->|否| D[Step 1: 获取所有 Starred 仓库]
    C --> D
    D --> E{SKIP_AI_CLASSIFICATION?}
    E -->|是| Z[结束]
    E -->|否| F[Step 2: AI 规划分类]
    F --> G[Step 3: AI 对每个仓库分类]
    G --> H{AUTO_APPLY_TO_GITHUB?}
    H -->|否| Z
    H -->|是| I{DELETE_EXISTING_LISTS?}
    I -->|是| J[删除现有 Lists]
    I -->|否| K[Step 4: 创建 Lists 并添加仓库]
    J --> K
    K --> Z
```

## 🚀 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置环境变量

复制 `.env.example` 为 `.env` 并填写配置：

```bash
cp .env.example .env
```

### 3. 获取 GitHub Token

1. 访问 [GitHub Token 设置](https://github.com/settings/tokens)
2. 创建一个 Personal Access Token (Classic)
3. 需要的权限：`repo`, `read:user`, `user`

### 4. 运行

```bash
# 完整工作流（备份 → 获取 → 分类 → 应用）
python classifier.py

# 仅生成分类结果，不应用到 GitHub
python classifier.py --dry-run
```

## 📋 分步执行

程序支持分步执行，方便调试和断点续传：

| 命令 | 说明 |
|------|------|
| `python classifier.py --step backup` | 仅备份现有 Stars 和 Lists |
| `python classifier.py --step fetch` | 仅获取 Stars 数据 |
| `python classifier.py --step plan` | 仅运行 AI 分类规划 |
| `python classifier.py --step classify` | 仅运行 AI 仓库分类 |
| `python classifier.py --step apply` | 仅应用分类到 GitHub |

### 典型使用场景

**场景 1：手动调整分类后重新应用**
```bash
# 1. 手动编辑 temp/02_planned_categories.json 调整分类
# 2. 重新分类
python classifier.py --step classify
# 3. 应用到 GitHub
python classifier.py --step apply
```

**场景 2：AI 分类失败后重试**
```bash
# 修改 .env 中的模型配置后重新分类
python classifier.py --step classify
```

## ⚙️ 配置说明

### GitHub 配置

| 参数 | 说明 | 示例 |
|------|------|------|
| `GITHUB_TOKEN` | GitHub Personal Access Token | `ghp_xxxx` |
| `GITHUB_USERNAME` | GitHub 用户名 | `your-username` |

### LLM API 配置

| 参数 | 说明 | 示例 |
|------|------|------|
| `API_KEYS` | API 密钥 | `sk-xxxx` |
| `API_BASE_URL` | API 端点 | `https://api.siliconflow.cn/v1` |
| `MODEL_NAME` | 模型名称 | `deepseek-ai/DeepSeek-V3` |
| `TEMPERATURE` | 温度参数 | `0.3` |

### 分类设置

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `MAX_CATEGORIES` | 最大分类数（GitHub 限制 32） | `32` |
| `ENABLE_MULTI_CATEGORY` | 启用多分类 | `true` |
| `MAX_CATEGORIES_PER_REPO` | 每个仓库最大分类数 | `3` |
| `MIN_CATEGORIES_PER_REPO` | 每个仓库最小分类数 | `1` |

### 批处理设置

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `MAX_WORKERS` | 并发线程数 | `5` |
| `CLASSIFY_BATCH_SIZE` | 每批处理数量 | `20` |
| `BATCH_DELAY` | 批次间延迟（秒） | `2` |
| `FETCH_README` | 是否获取 README | `false` |

### Star Lists 设置

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `LIST_IS_PRIVATE` | 创建私有 Lists | `false` |
| `AUTO_APPLY_TO_GITHUB` | 自动应用到 GitHub | `false` |
| `DELETE_EXISTING_LISTS` | 删除现有 Lists | `true` |
| `SKIP_AI_CLASSIFICATION` | 跳过 AI 分类 | `false` |

### 备份和调试

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `BACKUP_BEFORE_RUN` | 运行前备份 | `true` |
| `DEBUG_MODE` | 调试模式（限制仓库数量） | `false` |
| `DEBUG_LIMIT` | 调试模式下的仓库数量限制 | `5` |

## ❓ 常见问题

### 1. AI 分类全部失败，提示 `'NoneType' object is not subscriptable`

**原因**：使用了 DeepSeek-R1 等思维链模型，其 `content` 返回为空。

**解决方案**：修改 `.env` 中的 `MODEL_NAME` 为普通对话模型：
```ini
MODEL_NAME="deepseek-ai/DeepSeek-V3"
# 或
MODEL_NAME="Qwen/Qwen2.5-7B-Instruct"
```

### 2. API 报错 `Not Found`

**原因**：`API_BASE_URL` 配置错误，多加了路径。

**解决方案**：确保 URL 只到 `/v1`：
```ini
# ✅ 正确
API_BASE_URL="https://api.siliconflow.cn/v1"

# ❌ 错误
API_BASE_URL="https://api.siliconflow.cn/v1/chat/completions"
```

### 3. 分类结果不满意

**解决方案**：
1. 手动编辑 `temp/02_planned_categories.json` 调整分类
2. 重新运行分类：`python classifier.py --step classify`
3. 应用到 GitHub：`python classifier.py --step apply`

### 4. 调试模式下只获取了 5 个仓库

**原因**：`DEBUG_MODE=true` 和 `DEBUG_LIMIT=5`

**解决方案**：
```ini
DEBUG_MODE=false
```

## 🙏 参考项目

本项目参考了 [Startidy](https://github.com/hellosunghyun/Startidy) 的设计思路：
- 两阶段分类流程（规划 → 分类）
- GitHub GraphQL API 管理 Star Lists
- 高并发 API 调用

## 📄 License

MIT License
