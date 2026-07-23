# Skill Compass

[English](README.md)

Skill Compass 是 macOS 上本地优先的个人 Agent Skill 启动台。忘记 Skill
名字时，直接描述任务即可找到能力；也可以浏览公共 Skill、管理安装，并记录自己
真正用过的工具。

![Skill Compass 启动台](docs/images/launchpad.png)

## 主要能力

- **按任务找 Skill**：匹配名称、别名、适用场景、示例、标签和分类。
- **公共 Skill 商店**：浏览榜单、生态分类，并搜索公共目录。
- **安全生命周期预览**：安装、更新或卸载前展示来源、目标 Agent、文件变化、
  大小限制和静态风险。
- **复杂套件手动兜底**：只展示受限的上游依赖和命令，不自动执行 `setup`。
- **个人记忆**：收藏、备注、最近使用、次数和熟悉状态只保存在当前浏览器。
- **中英文界面**：即时切换，不丢失当前页面、搜索结果和详情。
- **轻依赖**：Python 标准库后端和浏览器原生 JavaScript，无前端构建流程。

## 环境要求

- macOS 13+
- Python 3.11+
- Node.js 18+ 仅在商店安装、更新和卸载 Skill 时需要
- Git 用于克隆仓库

缺少 Node.js 时，本地搜索、启动台、个人备注和公共浏览仍可正常使用。

## 安装

```bash
git clone https://github.com/yinyoudexing/skill-compass.git
cd skill-compass
./install.sh --dry-run
./install.sh
```

打开 [http://127.0.0.1:48765](http://127.0.0.1:48765)，或使用：

```bash
skill-compass
skill-compass api
skill-compass --url
```

旧的 `skill-help` 命令继续兼容。

### 从旧版 Skill Help 迁移

检测到旧的 `com.codex.skill-help-server` LaunchAgent 时，安装器会停止且不修改
任何文件。确认 dry-run 后再显式迁移：

```bash
./install.sh --dry-run --migrate-legacy
./install.sh --migrate-legacy
```

首次加载时，浏览器会迁移旧收藏、备注和语言偏好。安装器备份位于
`~/.local/share/skill-compass/installer-backups/`。

### 自定义端口

```bash
./install.sh --port 49123
```

## 升级

```bash
git pull --ff-only
./install.sh
```

重复安装会在替换程序文件前创建可恢复备份。个人元数据位于安装目录之外，不会
被升级覆盖。

## 卸载

```bash
./uninstall.sh --dry-run --yes
./uninstall.sh --yes
```

卸载只删除校验通过的 Skill Compass 目录、两个命令链接和
`dev.skillcompass.server` LaunchAgent；个人元数据和生命周期/安装器备份保留。

## 配置

新环境变量优先，旧变量继续作为兼容别名：

| 首选变量 | 旧版兼容 | 用途 |
| --- | --- | --- |
| `SKILL_COMPASS_PORT` | `SKILL_HELP_PORT` | 本地 HTTP 端口 |
| `SKILL_COMPASS_ROOTS` | `SKILL_HELP_ROOTS` | 冒号分隔的 Skill 根目录 |
| `SKILL_COMPASS_BIN_DIRS` | `SKILL_HELP_BIN_DIRS` | 冒号分隔的命令目录 |
| `SKILL_COMPASS_METADATA_FILE` | `SKILL_HELP_METADATA_FILE` | 个人中文元数据覆盖 |
| `SKILL_COMPASS_URL` | `SKILL_HELP_URL` | 终端命令地址覆盖 |

默认个人元数据文件是
`~/.config/skill-compass/summaries.local.zh.json`，不会提交到 Git，也不会在
升级时被覆盖。

## 商店与安装安全

![公共 Skill 商店](docs/images/store.png)

标准公共 Skill 在两阶段预览和确认后使用固定版本的 `skills` CLI。多 Skill
仓库只检查选中的目录；根目录套件或自定义安装流程会降级为手动指南：

![手动安装指南](docs/images/manual-install.png)

Skill Compass 把上游 README 当作不可信文本，限制提取内容、标注可疑命令，
且永不自动执行复杂 `setup`。静态审计只能辅助判断，不能证明第三方代码绝对安全。
完整说明见 [SECURITY.md](SECURITY.md)。

## 隐私

- 服务仅监听 `127.0.0.1`。
- 收藏和备注只保存在浏览器本地。
- 不读取 Codex 聊天历史。
- 不上传或同步个人记忆。
- 仅公共发现和用户主动发起的生命周期操作需要网络。

## 已知限制

- 首版仅支持 macOS。
- 仅支持公开 GitHub HTTPS 来源，不支持私有仓库、Token 或 SSH。
- 复杂工具套件只提供手动指南，不自动安装。
- v1.0.0 不自动更新应用自身，也不通过 Homebrew 分发。

## 开发与验证

```bash
make verify
```

测试只使用 Python 和 Node 内置测试运行器，不会真实安装或删除 Skill。

## 许可证

[MIT](LICENSE) © 2026 wang shaobo
