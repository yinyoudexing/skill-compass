const SOURCE_PATTERN = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}(?:\/[A-Za-z0-9][A-Za-z0-9_.-]{0,99})?$/;
const SKILL_PATTERN = /^[A-Za-z0-9][A-Za-z0-9_.:+-]{0,119}$/;
const CACHE_STATUSES = new Set(['fresh', 'stale', 'historical']);
const TRUST_LABELS = new Set(['官方', '热门社区', '社区来源', '需审查']);
const TRUST_KINDS = Object.freeze({
  官方: 'official',
  热门社区: 'popular',
  社区来源: 'community',
  需审查: 'review',
});

export const STORE_CATEGORIES = Object.freeze([
  { id: 'frontend', label: '前端开发', query: 'react nextjs typescript frontend', glyph: '<>' },
  { id: 'design', label: '设计与体验', query: 'ui ux design accessibility', glyph: '◇' },
  { id: 'mobile', label: '移动端', query: 'react native expo flutter mobile', glyph: '▣' },
  { id: 'testing', label: '测试与质量', query: 'testing playwright e2e test', glyph: '✓' },
  { id: 'database', label: '数据库与数据', query: 'database sql postgres data', glyph: '▦' },
  { id: 'devops', label: 'DevOps 与云', query: 'deploy docker kubernetes ci-cd', glyph: '☁' },
  { id: 'ai-workflows', label: 'AI 与 Agent 工作流', query: 'agent workflow prompt rag mcp', glyph: '✦' },
  { id: 'marketing', label: '内容与营销', query: 'content marketing seo copywriting', glyph: '↗' },
]);

function object(value) {
  return value && typeof value === 'object' && !Array.isArray(value) ? value : {};
}

function text(value, limit = 500) {
  return typeof value === 'string' ? value.trim().slice(0, limit) : '';
}

function count(value) {
  return Number.isSafeInteger(value) && value >= 0 ? value : 0;
}

function normalizeCache(value) {
  const cache = object(value);
  const status = CACHE_STATUSES.has(cache.status) ? cache.status : 'historical';
  return {
    status,
    fetchedAt: text(cache.fetchedAt, 40),
    ageSeconds: count(cache.ageSeconds),
  };
}

export function normalizeStoreSkill(value) {
  const skill = object(value);
  const source = text(skill.source, 200);
  const skillId = text(skill.skillId, 120) || text(skill.name, 120);
  const id = text(skill.id, 320);
  const name = text(skill.name, 160);
  if (!SOURCE_PATTERN.test(source) || !SKILL_PATTERN.test(skillId) || id !== `${source}/${skillId}` || !name) return null;
  const url = text(skill.url, 800);
  const safeUrl = /^https:\/\/(?:www\.)?skills\.sh\//.test(url) ? url : '';
  const trustLabel = TRUST_LABELS.has(skill.trustLabel) ? skill.trustLabel : '需审查';
  return {
    id,
    skillId,
    name,
    source,
    installs: count(skill.installs),
    weeklyInstalls: Array.isArray(skill.weeklyInstalls) ? skill.weeklyInstalls.slice(0, 8).filter((item) => Number.isSafeInteger(item) && item >= 0) : [],
    isOfficial: skill.isOfficial === true,
    trustLabel,
    trustKind: TRUST_KINDS[trustLabel],
    trustReason: text(skill.trustReason, 300),
    installable: skill.installable === true,
    installReason: text(skill.installReason, 300),
    installed: skill.installed === true,
    installedId: text(skill.installedId, 300),
    description: text(skill.description, 800),
    url: safeUrl,
  };
}

function normalizeSkills(value, limit) {
  const values = Array.isArray(value) ? value : [];
  return values.slice(0, Math.max(limit * 2, limit)).flatMap((item) => {
    const normalized = normalizeStoreSkill(item);
    return normalized ? [normalized] : [];
  }).slice(0, limit);
}

export function normalizeStoreHome(payload) {
  const source = object(payload);
  const views = object(source.views);
  return {
    views: {
      popular: normalizeSkills(views.popular, 12),
      trending: normalizeSkills(views.trending, 12),
      hot: normalizeSkills(views.hot, 12),
    },
    categories: STORE_CATEGORIES.map((category) => ({ ...category })),
    cache: normalizeCache(source.cache),
  };
}

export function normalizeStoreList(payload) {
  const source = object(payload);
  const category = text(source.category, 40);
  const view = text(source.view, 20);
  return {
    view,
    category: STORE_CATEGORIES.some((item) => item.id === category) ? category : '',
    skills: normalizeSkills(source.skills, 50),
    cache: normalizeCache(source.cache),
  };
}

export function normalizeStoreDetail(payload) {
  const source = object(payload);
  const repository = text(source.source, 200);
  const skillId = text(source.skillId, 120);
  const id = text(source.id, 320);
  if (!SOURCE_PATTERN.test(repository) || !SKILL_PATTERN.test(skillId) || id !== `${repository}/${skillId}`) {
    return { id: '', source: '', skillId: '', description: '', cache: normalizeCache({}) };
  }
  return {
    id,
    source: repository,
    skillId,
    description: text(source.description, 800),
    cache: normalizeCache(source.cache),
  };
}

export function trustPresentation(label) {
  const presentations = {
    官方: { kind: 'official', label: '官方', labelKey: 'trust.official.label', tone: 'official', explanation: '上游明确标记为官方来源，安装前仍会执行本地审计。', explanationKey: 'trust.official.explanation' },
    热门社区: { kind: 'popular', label: '热门社区', labelKey: 'trust.popular.label', tone: 'popular', explanation: '安装量较高的社区来源，不代表官方背书。', explanationKey: 'trust.popular.explanation' },
    社区来源: { kind: 'community', label: '社区来源', labelKey: 'trust.community.label', tone: 'community', explanation: '普通公开社区来源，安装前请查看审计结果。', explanationKey: 'trust.community.explanation' },
    需审查: { kind: 'review', label: '需审查', labelKey: 'trust.review.label', tone: 'review', explanation: '安装量较少或来源信息不足，需要重点核对。', explanationKey: 'trust.review.explanation' },
  };
  return presentations[TRUST_LABELS.has(label) ? label : '需审查'];
}

export function cachePresentation(value) {
  const cache = normalizeCache(value);
  const map = {
    fresh: { label: '刚刚更新', labelKey: 'cache.fresh.label', tone: 'success', message: '商店目录来自最近 30 分钟内的公开数据。', messageKey: 'cache.fresh.message' },
    stale: { label: '缓存可用', labelKey: 'cache.stale.label', tone: 'neutral', message: '先展示本地缓存，后台正在尝试更新。', messageKey: 'cache.stale.message' },
    historical: { label: '历史数据', labelKey: 'cache.historical.label', tone: 'warning', message: '当前展示的是超过 7 天的本地缓存，安装时仍会重新下载最新内容。', messageKey: 'cache.historical.message' },
  };
  return { status: cache.status, ...map[cache.status], fetchedAt: cache.fetchedAt };
}
