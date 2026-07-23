# Skill Compass 项目约定

## 范围

本仓库发布 macOS 版 Skill Compass。运行时保持 Python 标准库和原生浏览器
JavaScript，不引入前端构建流程、数据库或第三方 Python 包。

## 开发规则

- 文档面向国际用户时使用英文，并同步维护 `README.zh-CN.md`。
- 新行为先补聚焦测试，再实现最小变更。
- 不在测试中访问真实 HOME、真实 LaunchAgent 或真实 Skill 安装目录。
- 生命周期测试使用假执行程序，不执行真实 `skills` CLI 写操作。
- 保留 `skill-help` 命令、`SKILL_HELP_*` 环境变量和旧浏览器存储键兼容。
- 不提交个人元数据、日志、缓存、备份、浏览器产物或绝对用户路径。

## 验证

提交前运行：

```bash
make verify
```

macOS 上还应运行：

```bash
./install.sh --dry-run
```
