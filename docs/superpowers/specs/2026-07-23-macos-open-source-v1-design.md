# Skill Compass macOS 开源首版设计

## 目标

把已验证的本地 Skill 启动台包装为可独立安装、可公开审查、可安全卸载的 macOS
开源项目，同时不修改原有运行实例。

## 边界

- macOS 13+、Python 3.11+。
- Node.js 18+ 只负责公共 Skill 生命周期操作。
- 后端只使用 Python 标准库；前端无构建步骤。
- 仅支持公开 GitHub HTTPS 来源。
- 个人备注、收藏和语言偏好不离开浏览器。

## 安装模型

安装目标是 `~/.agents/skills/skill-compass`。两个命令入口都链接到同一 Python
CLI；LaunchAgent Label 为 `dev.skillcompass.server`，只监听
`127.0.0.1`。重复安装先备份，卸载只处理带产品标记且路径精确匹配的文件。

旧 LaunchAgent 会触发安全停止，只有 `--migrate-legacy` 才会进入备份和迁移。

## 兼容模型

新 `SKILL_COMPASS_*` 环境变量优先，旧 `SKILL_HELP_*` 作为别名。浏览器首次加载
新存储键时，如果新键不存在，会读取、规范化并复制旧值。`skill-help` 命令保留。

## 发布模型

仓库不包含真实用户目录、个人 Skill、日志、缓存或测试浏览器产物。CI 在
`macos-latest` 上运行 Python、Node、Shell、安装器和发布卫生检查。首次通过后
才创建 `v1.0.0` Release。
