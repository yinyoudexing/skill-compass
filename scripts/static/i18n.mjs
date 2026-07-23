export const DEFAULT_LOCALE = 'zh-CN';
export const SUPPORTED_LOCALES = Object.freeze(['zh-CN', 'en']);
export const LOCALE_STORAGE_KEY = 'skill-compass:locale:v1';
export const LEGACY_LOCALE_STORAGE_KEY = 'skill-help:locale:v1';

const MESSAGE_PAIRS = Object.freeze([
  ['app.subtitle', '个人能力启动台', 'Personal Skill Launchpad'],
  ['app.title', 'Skill Compass · 个人能力启动台', 'Skill Compass · Personal Skill Launchpad'],
  ['app.back', '返回启动台', 'Back to launchpad'],
  ['app.close', '关闭', 'Close'],
  ['app.closeDetail', '关闭详情', 'Close details'],
  ['nav.launch', '启动台', 'Launchpad'],
  ['nav.installed', '已安装', 'Installed'],
  ['nav.store', '商店', 'Store'],
  ['nav.storeLong', 'Skill 商店', 'Skill Store'],
  ['nav.aria', '主导航', 'Main navigation'],
  ['sidebar.aria', '能力导航', 'Skill navigation'],
  ['detail.aria', 'Skill 详情', 'Skill details'],
  ['language.aria', '界面语言', 'Interface language'],
  ['scope.aria', 'Skill 范围', 'Skill scope'],
  ['scope.local', '本地能力', 'Local skills'],
  ['scope.all', '含系统能力', 'Include system skills'],
  ['status.preparing', '准备中', 'Preparing'],
  ['status.syncing', '正在同步', 'Syncing'],
  ['sidebar.workspace', '工作区', 'Workspace'],
  ['sidebar.browseStore', '浏览商店', 'Browse store'],
  ['sidebar.storeHome', '商店首页', 'Store home'],
  ['sidebar.popular', '全部热门', 'Most installed'],
  ['sidebar.trending', '本周趋势', 'Trending'],
  ['sidebar.hot', '快速上升', 'Rising fast'],
  ['sidebar.ecosystem', '生态分类', 'Ecosystem categories'],
  ['sidebar.skillMap', '能力地图', 'Skill map'],
  ['sidebar.memory', '个人记忆', 'Personal memory'],
  ['sidebar.favorite', '收藏', 'Favorites'],
  ['sidebar.recent', '最近使用', 'Recently used'],
  ['sidebar.known', '已经认识', 'Known skills'],
  ['privacy.store', '榜单使用公共数据；安装前仍会本地审计', 'Rankings use public data; installs are still audited locally'],
  ['privacy.memory', '个人备注仅保存在这个浏览器', 'Personal notes stay in this browser'],
  ['category.development', '开发与代码', 'Development & Code'],
  ['category.architecture', '架构与运维', 'Architecture & Operations'],
  ['category.dataAi', '数据与 AI', 'Data & AI'],
  ['category.lark', '飞书办公', 'Lark Productivity'],
  ['category.contentDesign', '内容与设计', 'Content & Design'],
  ['category.workflow', '工作流与系统', 'Workflows & Systems'],
  ['storeCategory.frontend', '前端开发', 'Frontend'],
  ['storeCategory.design', '设计与体验', 'Design & UX'],
  ['storeCategory.mobile', '移动端', 'Mobile'],
  ['storeCategory.testing', '测试与质量', 'Testing & Quality'],
  ['storeCategory.database', '数据库与数据', 'Database & Data'],
  ['storeCategory.devops', 'DevOps 与云', 'DevOps & Cloud'],
  ['storeCategory.ai', 'AI 与 Agent 工作流', 'AI & Agent Workflows'],
  ['storeCategory.marketing', '内容与营销', 'Content & Marketing'],
  ['launch.eyebrow', '用任务找到能力，不必记住名字', 'Find skills by task, not by name'],
  ['launch.title', '今天想完成什么？', 'What do you want to accomplish today?'],
  ['launch.copy', '描述你要做的事，我会从本地能力库中找出最匹配的 Skill。', 'Describe the task and Skill Compass will find the best local skills.'],
  ['launch.searchAria', '搜索 Skill、场景或示例', 'Search skills, use cases, or examples'],
  ['launch.searchPlaceholder', '例如：帮我设计 API、整理会议、分析数据…', 'For example: design an API, summarize a meeting, analyze data…'],
  ['launch.scenario.api', '设计一个 API', 'Design an API'],
  ['launch.scenario.debug', '排查线上问题', 'Debug a production issue'],
  ['launch.scenario.meeting', '整理会议纪要', 'Summarize meeting notes'],
  ['launch.scenario.data', '分析一份数据', 'Analyze a dataset'],
  ['launch.scenario.slides', '做一套演示', 'Create a presentation'],
  ['launch.scenario.security', '审查代码安全', 'Review code security'],
  ['launch.bestMatch', '最匹配的能力', 'Best matches'],
  ['launch.noMatch', '暂时没找到匹配项', 'No matching skills yet'],
  ['launch.noMatchCopy', '试试描述目标或产物，例如“整理会议纪要”“优化 PostgreSQL 查询”。', 'Describe the desired outcome, such as “summarize meeting notes” or “optimize a PostgreSQL query.”'],
  ['launch.recentEmpty', '还没有使用记录，先从一个常用场景开始。', 'No usage history yet. Start with a common task.'],
  ['launch.favoriteEmpty', '收藏常用 Skill，下次会更快。', 'Favorite useful skills for quicker access next time.'],
  ['launch.favoriteFilterEmpty', '还没有收藏。打开一个 Skill 后点“收藏”。', 'No favorites yet. Open a Skill and choose “Favorite.”'],
  ['launch.recentFilterEmpty', '复制示例或点击“我用过”后会出现在这里。', 'Copied examples and skills marked as used appear here.'],
  ['launch.knownFilterEmpty', '标记“已认识”的 Skill 会集中在这里。', 'Skills marked as known appear here.'],
  ['launch.favoriteTitle', '已收藏', 'Favorited'],
  ['launch.daily', '今天认识一个 Skill', 'Meet a Skill today'],
  ['launch.dailyCopy', '每天一个，慢慢建立能力地图', 'Learn one each day and build your skill map'],
  ['launch.meet', '认识一下  ↗', 'Explore  ↗'],
  ['installed.eyebrow', '本地能力库', 'Local skill library'],
  ['installed.title', '已安装', 'Installed'],
  ['installed.copy', '查看来源、管理状态与恢复点。手动放入目录的 Skill 不会被自动更新。', 'Review sources, management state, and restore points. Manually added skills are not updated automatically.'],
  ['installed.check', '检查更新', 'Check for updates'],
  ['installed.checking', '正在检查…', 'Checking…'],
  ['installed.updateAllCount', '更新全部 · {count}', 'Update all · {count}'],
  ['installed.allSkills', '全部 Skill', 'All skills'],
  ['installed.autoManaged', '可自动管理', 'Automatically managed'],
  ['installed.totalSize', '共 {size}', '{size} total'],
  ['installed.managed', '已管理', 'Managed'],
  ['installed.manual', '手动管理', 'Manual'],
  ['installed.sourceRecorded', '来源已记录', 'Source recorded'],
  ['installed.localDirectory', '本地目录', 'Local directory'],
  ['installed.skills', '本地 Skill', 'Local skills'],
  ['installed.restorePoints', '恢复点', 'Restore points'],
  ['installed.noBackups', '尚无备份', 'No backups yet'],
  ['installed.backupEmpty', '首次安装、更新或卸载前会自动创建恢复点。', 'A restore point is created automatically before the first install, update, or uninstall.'],
  ['installed.backupMeta', '{operation} · {count} 个位置', '{operation} · {count} locations'],
  ['store.eyebrow', '公共能力目录', 'Public skill directory'],
  ['store.title', 'Skill 商店', 'Skill Store'],
  ['store.copy', '浏览公开榜单和生态分类，也可以搜索任意公开 Skill。安装前仍会下载到临时目录并完成静态审计。', 'Browse public rankings and ecosystem categories, or search any public Skill. Content is downloaded to a temporary directory and statically audited before installation.'],
  ['store.search.aria', '搜索商店 Skill', 'Search the Skill Store'],
  ['store.search.placeholder', '搜索任意公开 Skill，例如 react、security、pdf', 'Search any public Skill, such as react, security, or pdf'],
  ['store.search.button', '搜索', 'Search'],
  ['store.search.buttonLoading', '搜索中…', 'Searching…'],
  ['store.search.loading', '正在搜索公开 Skill…', 'Searching public skills…'],
  ['store.search.loadingTitle', '正在联网搜索', 'Searching online'],
  ['store.search.loadingCopy', '正在查询公共 Skill 目录…', 'Querying the public Skill directory…'],
  ['store.search.results', '搜索结果', 'Search results'],
  ['store.search.empty', '没有找到公开结果，试试更通用的英文关键词。', 'No public results found. Try a broader English keyword.'],
  ['store.search.error', '在线搜索暂时不可用', 'Online search is temporarily unavailable'],
  ['store.search.tooShort', '请输入至少 2 个字符。', 'Enter at least 2 characters.'],
  ['store.githubDivider', '或者从公开 GitHub 安装', 'Or install from public GitHub'],
  ['store.githubAria', '公开 GitHub 仓库地址', 'Public GitHub repository URL'],
  ['store.skillName', 'Skill 名称', 'Skill name'],
  ['store.inspectSource', '检查来源', 'Inspect source'],
  ['store.manualDescription', '来自你提供的公开 GitHub 仓库', 'From the public GitHub repository you provided'],
  ['store.manualTrust', '手动提供的来源尚未经过商店元数据核对', 'This manually supplied source has not been verified against store metadata'],
  ['store.capabilityReady', '安装工具已就绪', 'Install tools ready'],
  ['store.telemetryOff', '遥测已关闭', 'telemetry disabled'],
  ['store.capabilityStatus', '安装工具已就绪 · skills CLI {version} · 遥测已关闭', 'Install tools ready · skills CLI {version} · telemetry disabled'],
  ['store.capabilityLimited', '当前可浏览在线结果，但 Node.js 或 npx 不可用，生命周期按钮已禁用。', 'Online results are available, but Node.js or npx is unavailable, so lifecycle actions are disabled.'],
  ['store.loadingRankings', '正在获取公共榜单', 'Loading public rankings'],
  ['store.offlineCopy', '本地启动台仍可离线使用。', 'The local launchpad remains available offline.'],
  ['store.unavailable', '商店暂时无法连接', 'The store is temporarily unavailable'],
  ['store.reload', '重新加载', 'Reload'],
  ['store.listEmpty', '当前列表暂时没有结果。', 'This list currently has no results.'],
  ['store.groupEmpty', '当前分组暂时没有可显示的 Skill。', 'This group currently has no visible skills.'],
  ['store.listTitle', '商店列表', 'Store list'],
  ['store.heroEyebrow', 'PUBLIC SKILL ECOSYSTEM', 'PUBLIC SKILL ECOSYSTEM'],
  ['store.heroTitle', '从成熟能力开始，而不是从名字开始', 'Start with proven capabilities, not names'],
  ['store.heroCopy', '热门、趋势和快速上升榜单来自公开生态；低热度与未知来源会明确提醒审查。', 'Popular, trending, and rising rankings come from the public ecosystem. Low-volume and unknown sources are clearly marked for review.'],
  ['store.popularCandidates', '热门候选', 'Popular picks'],
  ['store.trusted', '官方与高可信', 'Official & high-trust'],
  ['store.trustedCopy', '上游官方标记或高热度社区来源', 'Officially marked or high-volume community sources'],
  ['store.viewAll', '查看全部', 'View all'],
  ['store.longTerm', '长期安装量', 'All-time installs'],
  ['store.last24h', '最近 24 小时', 'Last 24 hours'],
  ['store.risingNow', '此刻增长更快', 'Growing fastest now'],
  ['store.explore', '按领域探索', 'Explore by domain'],
  ['store.eightCategories', '八个常用生态方向', 'Eight common ecosystem areas'],
  ['trust.official.label', '官方', 'Official'],
  ['trust.official.explanation', '上游明确标记为官方来源，安装前仍会执行本地审计。', 'The upstream directory marks this as official. A local audit still runs before installation.'],
  ['trust.popular.label', '热门社区', 'Popular community'],
  ['trust.popular.explanation', '安装量较高的社区来源，不代表官方背书。', 'A high-volume community source; this is not official endorsement.'],
  ['trust.community.label', '社区来源', 'Community source'],
  ['trust.community.explanation', '普通公开社区来源，安装前请查看审计结果。', 'A public community source. Review the audit before installation.'],
  ['trust.review.label', '需审查', 'Review required'],
  ['trust.review.explanation', '安装量较少或来源信息不足，需要重点核对。', 'Low install volume or incomplete source information requires closer review.'],
  ['cache.fresh.label', '刚刚更新', 'Just updated'],
  ['cache.fresh.message', '商店目录来自最近 30 分钟内的公开数据。', 'The store directory uses public data fetched within the last 30 minutes.'],
  ['cache.stale.label', '缓存可用', 'Cached data'],
  ['cache.stale.message', '先展示本地缓存，后台正在尝试更新。', 'Showing the local cache while an update is attempted in the background.'],
  ['cache.historical.label', '历史数据', 'Historical data'],
  ['cache.historical.message', '当前展示的是超过 7 天的本地缓存，安装时仍会重新下载最新内容。', 'This cache is more than 7 days old. Installation still downloads the latest content.'],
  ['detail.local', '本地', 'Local'],
  ['detail.derived', '自动摘要', 'Derived summary'],
  ['detail.noSummary', '暂无摘要', 'No summary'],
  ['detail.noDescription', '暂无说明', 'No description'],
  ['detail.memory', '个人记忆', 'Personal memory'],
  ['detail.usageCount', '使用次数', 'Usage count'],
  ['detail.familiarity', '熟悉状态', 'Familiarity'],
  ['detail.recentUse', '最近使用', 'Recent use'],
  ['detail.known', '已认识', 'Known'],
  ['detail.learning', '待认识', 'Learning'],
  ['detail.never', '尚未', 'Never'],
  ['detail.used', '用过', 'Used'],
  ['detail.favorite', '♡ 收藏', '♡ Favorite'],
  ['detail.unfavorite', '取消收藏', 'Remove favorite'],
  ['detail.markUsed', '我用过', 'I used this'],
  ['detail.markKnown', '✓ 已认识', '✓ I know this'],
  ['detail.markUnknown', '标为待认识', 'Mark as learning'],
  ['detail.usedSaved', '已记入最近使用', 'Added to recent usage'],
  ['detail.suitable', '适合什么时候用', 'When to use it'],
  ['detail.suitableFallback', '可以先参考用途摘要。', 'Start with the purpose summary.'],
  ['detail.unsuitable', '不适合', 'Not suitable for'],
  ['detail.unsuitableFallback', '没有补充特别限制。', 'No additional limitations are documented.'],
  ['detail.defaultPrompt', '请用 {name} 帮我处理相关工作', 'Use {name} to help me with this task'],
  ['detail.copiedUsed', '已复制，并记为使用过', 'Copied and marked as used'],
  ['detail.useCases', '适用场景', 'Good for'],
  ['detail.notFor', '不适用场景', 'Not for'],
  ['detail.examples', '示例触发语', 'Example prompt'],
  ['detail.copyPrompt', '复制触发语', 'Copy prompt'],
  ['detail.copyFailed', '复制失败，请手动选择文本', 'Copy failed. Select the text manually.'],
  ['detail.notes', '我的备注', 'My notes'],
  ['detail.notesPlaceholder', '记录你怎么使用它、有什么限制，或下次要注意什么…', 'Record how you use it, limitations, or what to remember next time…'],
  ['detail.notesPlaceholderShort', '写下它适合你的什么场景…', 'Note which situations this Skill is useful for…'],
  ['detail.notesAria', '个人备注', 'Personal note'],
  ['detail.notesSaved', '备注已保存在当前浏览器', 'Note saved in this browser'],
  ['detail.notesPrivacy', '离开输入框时自动保存，不会上传。', 'Saved when the field loses focus; never uploaded.'],
  ['detail.related', '相关 Skill', 'Related skills'],
  ['detail.management', '安装管理', 'Installation management'],
  ['detail.cliManaged', '由 skills CLI 管理', 'Managed by skills CLI'],
  ['detail.noSource', '没有来源记录，不会自动更新或卸载', 'No source record; automatic update and uninstall are unavailable'],
  ['detail.previewUpdate', '预览更新', 'Preview update'],
  ['detail.previewUninstall', '预览卸载', 'Preview uninstall'],
  ['detail.technical', '技术信息', 'Technical details'],
  ['detail.sourceScope', '来源范围', 'Source scope'],
  ['detail.updatedAt', '更新时间', 'Updated'],
  ['detail.tags', '标签', 'Tags'],
  ['detail.path', '路径', 'Path'],
  ['detail.none', '无', 'None'],
  ['detail.installTo', '安装到', 'Install to'],
  ['detail.detected', '已检测到', 'Detected'],
  ['detail.notDetected', '未检测到配置目录', 'Configuration directory not detected'],
  ['detail.publicSkill', '公开 Skill', 'Public Skill'],
  ['detail.upstreamMissing', '上游暂未提供可靠简介，安装前请重点查看来源和审计内容。', 'The upstream source does not provide a reliable description. Review the source and audit carefully.'],
  ['detail.reading', '正在读取公开详情…', 'Loading public details…'],
  ['detail.trust', '来源可信度', 'Source trust'],
  ['detail.source', '来源', 'Source'],
  ['detail.browseOnly', '该来源当前仅支持浏览，不能通过页面安装。', 'This source is browse-only and cannot be installed from this page.'],
  ['detail.publicOnly', '仅支持公开 GitHub HTTPS 仓库，不读取 Token 或私有仓库。', 'Only public GitHub HTTPS repositories are supported. Tokens and private repositories are not read.'],
  ['detail.preflight', '安装前检查', 'Pre-install checks'],
  ['detail.checkCommit', '固定到 Git commit，执行前内容不可漂移', 'Pinned to a Git commit so content cannot drift before execution'],
  ['detail.checkSize', '单文件不超过 2 MB，总量不超过 20 MB', 'Individual files are limited to 2 MB and total content to 20 MB'],
  ['detail.checkAudit', '检查提权、破坏性命令、凭据路径与可疑上传', 'Checks privilege escalation, destructive commands, credential paths, and suspicious uploads'],
  ['detail.checkBlock', '高风险结果禁止通过页面安装', 'High-risk results are blocked from page installation'],
  ['detail.previewInstall', '下载并预览安装', 'Download and preview install'],
  ['detail.browseOnlyButton', '该来源仅支持浏览', 'Browse-only source'],
  ['detail.alreadyInstalled', '同一来源的 Skill 已安装，请在“已安装”页管理。', 'A Skill from this source is already installed. Manage it from the Installed page.'],
  ['detail.placeholderTitle', '能力会留下记忆', 'Skills become easier to remember'],
  ['detail.placeholderCopy', '选择一个 Skill，查看用途、触发语和个人备注。使用越多，启动台越懂你的习惯。', 'Select a Skill to view its purpose, prompts, and personal notes. The launchpad learns from your usage.'],
  ['detail.placeholderPrivacy', '个人记忆仅存于此浏览器', 'Personal memory stays in this browser'],
  ['risk.low', '低风险', 'Low risk'],
  ['risk.medium', '需要确认', 'Review required'],
  ['risk.high', '已阻止', 'Blocked'],
  ['operation.queued', '等待执行', 'Queued'],
  ['operation.running', '正在执行', 'Running'],
  ['operation.completed', '已完成', 'Completed'],
  ['operation.failed', '执行失败', 'Failed'],
  ['update.available', '有更新', 'Update available'],
  ['update.current', '已是最新', 'Up to date'],
  ['update.missing', '上游已移除', 'Removed upstream'],
  ['update.unmanaged', '手动管理', 'Manual'],
  ['update.unknown', '未检查', 'Not checked'],
  ['remote.installed', '已安装', 'Installed'],
  ['remote.installable', '可安装', 'Installable'],
  ['remote.previewable', '可预览', 'Preview available'],
  ['remote.manualRequired', '需手动安装', 'Manual install'],
  ['remote.browseOnly', '仅浏览', 'Browse only'],
  ['manual.title', '手动安装指南', 'Manual installation guide'],
  ['manual.upstreamWarning', '以下内容提取自固定版本的上游 README，未经 Skill Compass 验证；复制不代表安全认可。', 'The following content is extracted from the pinned upstream README and has not been verified by Skill Compass. Copying does not imply safety approval.'],
  ['manual.reason.file.title', '存在超过自动安装上限的文件', 'A file exceeds the automatic-install limit'],
  ['manual.reason.file.copy', '只要目标 Skill 内有单个文件超过安全上限，页面就不会自动安装。', 'The page will not install automatically when a file inside the selected Skill exceeds the safety limit.'],
  ['manual.reason.total.title', '目标 Skill 总量超过自动安装上限', 'The selected Skill exceeds the total automatic-install limit'],
  ['manual.reason.total.copy', '目标目录的总大小超出安全上限，请核对上游说明后手动处理。', 'The selected directory exceeds the safety limit. Review the upstream instructions before proceeding manually.'],
  ['manual.reason.archive.title', '仓库压缩包超过自动预览上限', 'The repository archive exceeds the preview limit'],
  ['manual.reason.archive.copy', 'Skill Compass 未完整载入该仓库，因此只提供固定版本的上游指南。', 'Skill Compass did not load the full repository, so only pinned upstream guidance is shown.'],
  ['manual.reason.setup.title', '该套件需要自定义安装流程', 'This toolkit requires a custom setup flow'],
  ['manual.reason.setup.copy', '页面不会代执行上游 setup，也不会自动修改项目说明或配置文件。', 'The page will not run upstream setup or modify project instructions or configuration files.'],
  ['manual.reason.generic.title', '该项目需要手动安装', 'This project requires manual installation'],
  ['manual.reason.generic.copy', '当前来源不适合通过标准 Skill 安装流程处理。', 'This source is not suitable for the standard Skill installation flow.'],
  ['manual.blockedDetails', '拦截详情', 'Why automatic install stopped'],
  ['manual.observedFile', '{file} · {size}', '{file} · {size}'],
  ['manual.observedSize', '检测到 {size}', 'Observed {size}'],
  ['manual.fileLimit', '单文件上限 {size}', 'Per-file limit {size}'],
  ['manual.totalLimit', '总量上限 {size}', 'Total limit {size}'],
  ['manual.archiveLimit', '压缩包上限 {size}', 'Archive limit {size}'],
  ['manual.requirements', '上游依赖', 'Upstream requirements'],
  ['manual.noRequirements', 'README 未识别出明确依赖，请在官方文档中核对。', 'No explicit requirements were recognized. Check the official documentation.'],
  ['manual.commands', '上游步骤', 'Upstream steps'],
  ['manual.noCommands', 'README 未识别出可展示的命令，请直接查看官方文档。', 'No displayable commands were recognized. Open the official documentation.'],
  ['manual.command.low', '低风险文本', 'Low-risk text'],
  ['manual.command.medium', '中风险 · 复制前核对', 'Medium risk · review before copying'],
  ['manual.command.high', '高风险 · 禁止复制', 'High risk · copying disabled'],
  ['manual.copy', '复制命令', 'Copy command'],
  ['manual.copyDisabled', '请在官方文档中人工核对', 'Review this command in the official documentation'],
  ['manual.copied', '命令已复制，请先核对再执行', 'Command copied. Review it before running'],
  ['manual.copyFailed', '复制失败，请手动选择文本', 'Copy failed. Select the text manually'],
  ['manual.openDocs', '打开官方文档', 'Open official documentation'],
  ['manual.openRepo', '打开官方仓库', 'Open official repository'],
  ['manual.guideUnavailable', '未能从 README 提取安装步骤，仅提供官方来源链接。', 'Installation steps could not be extracted from the README. Only the official source link is available.'],
  ['manual.truncated', 'README 内容较长，当前指南已按安全上限截断。', 'The README is long, so this guide was truncated at the safety limit.'],
  ['operation.previewLoading', '正在生成安全预览', 'Generating a safety preview'],
  ['operation.previewLoadingCopy', '正在解析来源、固定版本并检查文件…', 'Resolving the source, pinning the version, and checking files…'],
  ['operation.preview', '执行预览', 'Execution preview'],
  ['operation.preparing', '正在准备操作…', 'Preparing operation…'],
  ['operation.affectsFiles', '{operation}将影响本地文件', '{operation} will affect local files'],
  ['operation.installBackup', '安装前备份', 'Pre-install backup'],
  ['operation.updateBackup', '更新前备份', 'Pre-update backup'],
  ['operation.updateAllBackup', '批量更新前备份', 'Pre-bulk-update backup'],
  ['operation.uninstallBackup', '卸载前备份', 'Pre-uninstall backup'],
  ['operation.restoreBackup', '恢复前安全备份', 'Pre-restore safety backup'],
  ['operation.genericBackup', '操作备份', 'Operation backup'],
  ['operation.installVerb', '安装', 'Install'],
  ['operation.updateVerb', '更新', 'Update'],
  ['operation.updateAllVerb', '更新全部', 'Update all'],
  ['operation.uninstallVerb', '卸载', 'Uninstall'],
  ['operation.restoreVerb', '恢复', 'Restore'],
  ['operation.executeVerb', '执行', 'Execute'],
  ['operation.confirmVerb', '确认{verb}', 'Confirm {verb}'],
  ['operation.restoreConfirm', '我理解恢复会覆盖当前文件', 'I understand that restore will overwrite current files'],
  ['operation.riskConfirm', '我已阅读审计发现并接受中风险项', 'I reviewed the audit findings and accept the medium-risk items'],
  ['operation.backupDetail', '该恢复点保存了 {count} 个位置，共 {size}。恢复前还会再创建一个安全备份。', 'This restore point contains {count} locations totaling {size}. Another safety backup will be created before restore.'],
  ['operation.batchCopy', '仅更新有来源记录、可由官方 skills CLI 管理的 Skill。每个受影响位置和锁文件都会先进入同一个恢复点。', 'Only skills with recorded sources that can be managed by the official skills CLI are updated. Every affected location and lock file is backed up first.'],
  ['operation.batchNote', '预览会列出实际更新项；确认后才进入单一操作队列。', 'The preview lists actual updates; work enters the single operation queue only after confirmation.'],
  ['operation.extraChanges', '另有 {count} 项变化', '{count} additional changes'],
  ['operation.auditFindings', '查看 {count} 条审计发现', 'View {count} audit findings'],
  ['operation.unknownLocation', '未知位置', 'Unknown location'],
  ['operation.file', '文件', 'File'],
  ['operation.suspicious', '可疑内容', 'Suspicious content'],
  ['operation.auditClear', '✓ 静态检查未发现已知危险模式，但这不等同于绝对安全。', '✓ Static checks found no known dangerous patterns, but this does not guarantee absolute safety.'],
  ['operation.blocked', '高风险，已禁止执行', 'High risk — execution blocked'],
  ['operation.restoreOverwrite', '恢复会覆盖当前内容', 'Restore will overwrite current content'],
  ['operation.restoreWarning', '先预览将覆盖的位置，再明确确认。备份不会自动删除。', 'Preview the affected locations before confirming. Backups are never deleted automatically.'],
  ['operation.previewRestore', '预览恢复', 'Preview restore'],
  ['operation.batch', '批量管理', 'Bulk management'],
  ['operation.updateAll', '更新全部', 'Update all'],
  ['operation.manualUnaffected', '手动管理的 Skill 不受影响', 'Manually managed skills are not affected'],
  ['operation.completedBackup', '操作已完成，并创建了可恢复备份', 'Operation completed and a restore backup was created'],
  ['status.mapLoading', '正在整理你的能力地图', 'Organizing your skill map'],
  ['status.mapLoadingCopy', '扫描本地 Skill 与个人记忆…', 'Scanning local skills and personal memory…'],
  ['status.updatesAvailable', '发现 {count} 项更新', '{count} updates available'],
  ['status.updatesUnknown', '检查完成，部分来源暂时无法确认', 'Check complete; some sources could not be verified'],
  ['status.allCurrent', '所有可管理 Skill 都是最新', 'All managed skills are up to date'],
  ['error.storeHome', '公共目录不可用：{message}', 'Public directory unavailable: {message}'],
  ['error.storeList', '商店列表不可用：{message}', 'Store list unavailable: {message}'],
  ['error.updateCheck', '检查更新失败：{message}', 'Update check failed: {message}'],
  ['error.localSkills', '本地能力加载失败：{message}', 'Local skills failed to load: {message}'],
  ['error.localUnavailable', '无法连接本地 Skill 服务，请稍后刷新', 'Cannot reach the local Skill service. Refresh in a moment.'],
  ['error.unknown', '未知错误', 'Unknown error'],
  ['date.unknown', '时间未知', 'Unknown time'],
  ['count.skills', '{count} 项能力', '{count} skills'],
  ['count.items', '{count} 项', '{count} items'],
  ['count.priorityItems', '优先展示 {count} 项', 'Showing the top {count}'],
  ['count.localSkills', '{count} 项本地能力', '{count} local skills'],
  ['count.publicSkills', '{count} 项公开能力', '{count} public skills'],
  ['count.installs', '{count} 次安装', '{count} installs'],
  ['count.uses', '{count} 次', '{count} times'],
  ['search.reason.exactName', '精确匹配名称', 'Exact name match'],
  ['search.reason.exactAlias', '精确匹配别名', 'Exact alias match'],
  ['search.reason.exactUseCase', '完整匹配使用场景', 'Exact use-case match'],
  ['search.reason.exactExample', '完整匹配示例', 'Exact example match'],
  ['search.reason.mediumKeyword', '关键词“{term}”匹配别名、场景或示例', '“{term}” matches an alias, use case, or example'],
  ['search.reason.lightKeyword', '关键词“{term}”匹配摘要、标签或分类', '“{term}” matches a summary, tag, or category'],
  ['search.reason.lowKeyword', '关键词“{term}”匹配描述或路径', '“{term}” matches a description or path'],
  ['search.reason.allKeywords', '全部关键词均匹配', 'All query terms match'],
]);

function messagesAt(index) {
  return Object.freeze(Object.fromEntries(MESSAGE_PAIRS.map(([key, ...values]) => [key, values[index]])));
}

const MESSAGES = Object.freeze({
  'zh-CN': messagesAt(0),
  en: messagesAt(1),
});

const UI_SOURCE_KEYS = new Map(MESSAGE_PAIRS
  .filter(([, source]) => !source.includes('{'))
  .map(([key, source]) => [source, key]));

export function normalizeLocale(value) {
  return SUPPORTED_LOCALES.includes(value) ? value : DEFAULT_LOCALE;
}

export function loadLocale(storage) {
  try {
    const saved = storage?.getItem?.(LOCALE_STORAGE_KEY);
    if (saved !== null && saved !== undefined) {
      const value = JSON.parse(saved);
      return value?.version === 1 ? normalizeLocale(value.locale) : DEFAULT_LOCALE;
    }
    const legacy = storage?.getItem?.(LEGACY_LOCALE_STORAGE_KEY);
    if (legacy === null || legacy === undefined) return DEFAULT_LOCALE;
    const value = JSON.parse(legacy);
    const migrated = value?.version === 1 ? normalizeLocale(value.locale) : DEFAULT_LOCALE;
    storage?.setItem?.(LOCALE_STORAGE_KEY, JSON.stringify({ version: 1, locale: migrated }));
    return migrated;
  } catch {
    return DEFAULT_LOCALE;
  }
}

export function saveLocale(storage, locale) {
  const normalized = normalizeLocale(locale);
  try {
    storage?.setItem?.(LOCALE_STORAGE_KEY, JSON.stringify({ version: 1, locale: normalized }));
  } catch {
    // Locale persistence is optional and must never prevent the UI from rendering.
  }
  return normalized;
}

export function messageKeys(locale) {
  return Object.keys(MESSAGES[normalizeLocale(locale)]).sort();
}

export function translate(locale, key, values = {}) {
  const normalized = normalizeLocale(locale);
  const template = MESSAGES[normalized][key] ?? MESSAGES[DEFAULT_LOCALE][key] ?? key;
  return template.replace(/\{([A-Za-z0-9_]+)\}/g, (match, name) => (
    Object.hasOwn(values, name) ? String(values[name]) : match
  ));
}

export function translateUi(locale, value) {
  if (typeof value !== 'string' || normalizeLocale(locale) === DEFAULT_LOCALE) return value;
  const key = UI_SOURCE_KEYS.get(value);
  return key ? translate(locale, key) : value;
}

export function formatCompactNumber(locale, value) {
  return new Intl.NumberFormat(normalizeLocale(locale), { notation: 'compact' }).format(Number(value) || 0);
}

export function formatShortDate(locale, value) {
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) return translate(locale, 'date.unknown');
  return new Intl.DateTimeFormat(normalizeLocale(locale), {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date);
}

export function localSkillSummary(skill, locale) {
  const source = skill && typeof skill === 'object' && !Array.isArray(skill) ? skill : {};
  const summaryZh = typeof source.summaryZh === 'string' ? source.summaryZh.trim() : '';
  const description = typeof source.description === 'string' ? source.description.trim() : '';
  return normalizeLocale(locale) === 'en'
    ? description || summaryZh
    : summaryZh || description;
}

export function formatMatchReason(locale, reason) {
  const source = reason && typeof reason === 'object' && !Array.isArray(reason) ? reason : {};
  return translate(locale, typeof source.key === 'string' ? source.key : '', source.values);
}
