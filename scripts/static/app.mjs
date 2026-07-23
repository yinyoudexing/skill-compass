import { createApiClient } from './api.mjs';
import { CATEGORIES, categoryCounts, dailySkill, favoriteSkills, joinUserState, recentSkills, relatedSkills, skillsForCategory } from './catalog.mjs';
import { createButton, createDetailFocusState, element, nextSearchIndex, renderStoreSearchLoading } from './views.mjs';
import { searchSkills } from './search.mjs';
import { loadUserState, markUsed, saveUserState, toggleFavorite, toggleKnown, updateNote } from './state.mjs';
import { buildPreviewBody, displayPath, normalizeAgents, normalizeBackups, normalizeRemoteResults, normalizeSession, operationPresentation, riskPresentation, SKILL_NAME_PATTERN, updateStatusPresentation } from './operations.mjs';
import { STORE_CATEGORIES, cachePresentation, normalizeStoreDetail, normalizeStoreHome, normalizeStoreList, trustPresentation } from './store.mjs';
import { formatCompactNumber, formatMatchReason, formatShortDate, loadLocale, localSkillSummary, saveLocale, translate, translateUi } from './i18n.mjs';
import { manualReasonPresentation, normalizeManualInstallDetails } from './manual-guide.mjs';
import {
  createStoreSearchController,
  isDuplicatePendingSearch,
} from './store-search.mjs';

const app = document.getElementById('app');
const api = createApiClient();
const scenarioTerms = ['设计一个 API', '排查线上问题', '整理会议纪要', '分析一份数据', '做一套演示', '审查代码安全'];
const categoryGlyphs = ['⌘', '◇', '◫', '▦', '✦', '↗'];
const storage = (() => { try { return globalThis.localStorage; } catch { return null; } })();
const detailFocus = createDetailFocusState({
  resolveTarget: (skillId) => document.querySelector(`[data-skill-id="${CSS.escape(skillId)}"]`),
  fallbackTarget: () => document.querySelector('[data-page="launch"]'),
});

const state = {
  skills: [],
  user: loadUserState(storage),
  locale: loadLocale(storage),
  page: 'launch',
  scopeAll: new URLSearchParams(globalThis.location.search).get('all') === '1',
  category: '',
  memoryFilter: '',
  taskQuery: '',
  storeQuery: '',
  remoteResults: [],
  storeMessage: '',
  storeMode: 'home',
  storeHome: normalizeStoreHome({}),
  storeList: normalizeStoreList({}),
  storeLoaded: false,
  storeLoading: false,
  storeSearchStatus: 'idle',
  storeSearchError: null,
  storeSearchActiveQuery: '',
  remoteDetails: new Map(),
  manualGuides: new Map(),
  remoteCompatibility: new Map(),
  remoteDetailLoading: '',
  session: normalizeSession({}),
  agents: [],
  selectedAgents: new Set(),
  backups: [],
  selected: null,
  preview: null,
  previewLoading: false,
  riskConfirmed: false,
  operation: null,
  signature: '',
  loading: true,
  updateChecking: false,
};

const storeSearchController = createStoreSearchController({
  search: (query) => api.discover(query, 12),
  normalize: normalizeRemoteResults,
  onState: (next) => {
    state.storeSearchStatus = next.status;
    state.storeSearchError = next.error;
    state.storeSearchActiveQuery = next.status === 'loading' ? next.query : '';
    state.remoteResults = next.results;
    state.storeMessage = '';
    if (state.page === 'store' && state.storeMode === 'search') renderMain();
  },
});

function el(tagName, options = {}) {
  const { translateText = true, ...safeOptions } = options;
  if (translateText && typeof safeOptions.text === 'string') {
    safeOptions.text = translateUi(state.locale, safeOptions.text);
  }
  if (translateText && safeOptions.attributes && typeof safeOptions.attributes === 'object') {
    safeOptions.attributes = { ...safeOptions.attributes };
    for (const name of ['aria-label', 'placeholder', 'title']) {
      if (typeof safeOptions.attributes[name] === 'string') {
        safeOptions.attributes[name] = translateUi(state.locale, safeOptions.attributes[name]);
      }
    }
  }
  return element(document, tagName, safeOptions);
}
function text(value, fallback = '') { return typeof value === 'string' && value ? value : fallback; }
function array(value) { return Array.isArray(value) ? value.filter((item) => typeof item === 'string' && item) : []; }
function t(key, values = {}) { return translate(state.locale, key, values); }
function actionButton(label, className = 'button secondary', onClick = null, type = 'button', translateLabel = true) {
  return createButton(document, translateLabel ? translateUi(state.locale, label) : label, { className, onClick, type });
}
function joinedSkills() { return joinUserState(state.skills, state.user); }
function saveUser(next) { state.user = saveUserState(storage, next); }
function isMobile() { return globalThis.matchMedia?.('(max-width: 900px)').matches === true; }
function formatCount(value) { return formatCompactNumber(state.locale, value); }
function formatBytes(value) {
  const bytes = Number(value) || 0;
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}
function shortDate(value) { return formatShortDate(state.locale, value); }

function applyDocumentLocale() {
  document.documentElement.lang = state.locale;
  document.title = state.locale === 'en'
    ? 'Skill Compass · Personal Skill Launchpad'
    : 'Skill Compass · 个人能力启动台';
}

function setLocale(locale) {
  state.locale = saveLocale(storage, locale);
  applyDocumentLocale();
  buildShell();
  renderAll();
  if (state.selected && isMobile()) {
    document.body.classList.add('detail-open');
    const backdrop = document.getElementById('detail-backdrop');
    if (backdrop) backdrop.hidden = false;
  }
  globalThis.setTimeout(() => document.querySelector(`[data-locale="${state.locale}"]`)?.focus(), 0);
}

let toastTimer = null;
function toast(message) {
  const node = document.getElementById('toast');
  if (!node) return;
  node.textContent = translateUi(state.locale, message);
  node.hidden = false;
  if (toastTimer) globalThis.clearTimeout(toastTimer);
  toastTimer = globalThis.setTimeout(() => { node.hidden = true; }, 2800);
}

function setSelected(selected, trigger = document.activeElement) {
  state.selected = selected;
  state.preview = null;
  state.riskConfirmed = false;
  if (selected?.type === 'local') detailFocus.open({ skillId: selected.id, fallback: trigger });
  else detailFocus.open(trigger);
  renderDetail();
  if (isMobile()) {
    document.body.classList.add('detail-open');
    document.getElementById('detail-backdrop').hidden = false;
    globalThis.setTimeout(() => document.getElementById('detail-close')?.focus(), 0);
  }
  if (selected?.type === 'remote' && !selected.skill?.manualSource) void loadRemoteDetail(selected.skill);
}

function closeDetail(restoreFocus = true) {
  state.selected = null;
  state.preview = null;
  state.riskConfirmed = false;
  document.body.classList.remove('detail-open');
  const backdrop = document.getElementById('detail-backdrop');
  if (backdrop) backdrop.hidden = true;
  renderDetail();
  if (restoreFocus) detailFocus.close();
}

function setPage(page) {
  state.page = page;
  state.category = '';
  state.memoryFilter = '';
  state.preview = null;
  state.riskConfirmed = false;
  closeDetail(false);
  renderAll();
  if (page === 'store') void loadStoreHome();
}

function navButton(label, page, glyph) {
  const button = actionButton('', 'nav-item', () => setPage(page));
  button.dataset.page = page;
  button.setAttribute('aria-current', state.page === page ? 'page' : 'false');
  button.append(el('span', { className: 'nav-glyph', text: glyph }), el('span', { text: label }));
  return button;
}

function buildShell() {
  app.replaceChildren();
  const shell = el('div', { className: 'app-shell' });
  const topbar = el('header', { className: 'topbar' });
  const brand = el('button', { className: 'brand', attributes: { type: 'button', 'aria-label': '返回启动台' } });
  brand.addEventListener('click', () => setPage('launch'));
  brand.append(el('span', { className: 'brand-mark', text: 'S' }), el('span', { className: 'brand-copy' }));
  brand.lastChild.append(el('strong', { text: 'Skill Compass' }), el('small', { text: '个人能力启动台' }));

  const nav = el('nav', { className: 'topnav', attributes: { 'aria-label': t('nav.aria') } });
  nav.append(navButton(t('nav.launch'), 'launch', '⌘'), navButton(t('nav.installed'), 'installed', '⬡'), navButton(t('nav.store'), 'store', '⌕'));
  const topActions = el('div', { className: 'top-actions' });
  const command = actionButton('⌘ K', 'command-key', () => {
    if (state.page !== 'launch') setPage('launch');
    globalThis.setTimeout(() => document.getElementById('task-search')?.focus(), 0);
  });
  const scope = el('select', { className: 'scope-select', attributes: { id: 'scope', 'aria-label': 'Skill 范围' } });
  scope.append(el('option', { text: '本地能力', attributes: { value: 'local' } }), el('option', { text: '含系统能力', attributes: { value: 'all' } }));
  scope.value = state.scopeAll ? 'all' : 'local';
  scope.addEventListener('change', async () => {
    state.scopeAll = scope.value === 'all';
    globalThis.history.replaceState({}, '', state.scopeAll ? '?all=1' : '/');
    await loadSkills();
  });
  const language = el('div', { className: 'language-switch', attributes: { role: 'group', 'aria-label': t('language.aria') } });
  for (const [locale, label] of [['zh-CN', '中'], ['en', 'EN']]) {
    const choice = actionButton(label, `language-option${state.locale === locale ? ' is-active' : ''}`, () => setLocale(locale));
    choice.dataset.locale = locale;
    choice.setAttribute('aria-pressed', state.locale === locale ? 'true' : 'false');
    language.append(choice);
  }
  topActions.append(command, scope, language, el('span', { className: 'sync-status', text: t('status.preparing'), attributes: { id: 'sync-status', role: 'status', 'aria-live': 'polite' } }));
  topbar.append(brand, nav, topActions);

  const workspace = el('div', { className: 'workspace' });
  workspace.append(
    el('aside', { className: 'sidebar', attributes: { id: 'sidebar', 'aria-label': '能力导航' } }),
    el('main', { className: 'main-column', attributes: { id: 'main-content', tabindex: '-1' } }),
    el('aside', { className: 'detail-panel', attributes: { id: 'detail-panel', 'aria-label': 'Skill 详情' } }),
  );
  const detailBackdrop = actionButton('关闭详情', 'detail-backdrop', () => closeDetail());
  detailBackdrop.id = 'detail-backdrop';
  detailBackdrop.hidden = true;
  const toastNode = el('p', { className: 'toast', attributes: { id: 'toast', role: 'status' } });
  toastNode.hidden = true;
  shell.append(topbar, workspace, detailBackdrop, toastNode);
  app.append(shell);
}

function sidebarSection(title) {
  const section = el('section', { className: 'sidebar-section' });
  section.append(el('h2', { text: title }));
  return section;
}

function sidebarLink(label, count, selected, onClick, glyph = '·') {
  const button = actionButton('', `sidebar-link${selected ? ' is-selected' : ''}`, onClick);
  button.append(el('span', { className: 'sidebar-glyph', text: glyph }), el('span', { className: 'sidebar-label', text: label }));
  if (Number.isFinite(count)) button.append(el('span', { className: 'sidebar-count', text: String(count) }));
  return button;
}

function renderSidebar() {
  const root = document.getElementById('sidebar');
  const skills = joinedSkills();
  const counts = categoryCounts(skills);
  root.replaceChildren();

  const workspace = sidebarSection('工作区');
  workspace.append(
    sidebarLink('启动台', null, state.page === 'launch' && !state.category && !state.memoryFilter, () => setPage('launch'), '⌘'),
    sidebarLink('已安装', state.skills.length, state.page === 'installed', () => setPage('installed'), '⬡'),
    sidebarLink('Skill 商店', null, state.page === 'store', () => setPage('store'), '⌕'),
  );
  if (state.page === 'store') {
    const browse = sidebarSection('浏览商店');
    browse.append(
      sidebarLink('商店首页', null, state.storeMode === 'home', () => showStoreView('home'), '⌂'),
      sidebarLink('全部热门', null, state.storeMode === 'popular', () => showStoreView('popular'), '↗'),
      sidebarLink('本周趋势', null, state.storeMode === 'trending', () => showStoreView('trending'), '◷'),
      sidebarLink('快速上升', null, state.storeMode === 'hot', () => showStoreView('hot'), '⌁'),
    );
    const categories = sidebarSection('生态分类');
    for (const category of STORE_CATEGORIES) categories.append(sidebarLink(
      category.label,
      null,
      state.storeMode === `category:${category.id}`,
      () => showStoreCategory(category.id),
      category.glyph,
    ));
    const privacy = el('div', { className: 'privacy-note' });
    privacy.append(el('span', { text: '●' }), el('p', { text: '榜单使用公共数据；安装前仍会本地审计' }));
    root.append(workspace, browse, categories, privacy);
    return;
  }
  const map = sidebarSection('能力地图');
  CATEGORIES.forEach((category, index) => map.append(sidebarLink(category, counts[category], state.category === category, () => {
    state.page = 'launch'; state.category = category; state.memoryFilter = ''; state.taskQuery = ''; closeDetail(false); renderAll();
  }, categoryGlyphs[index])));

  const memory = sidebarSection('个人记忆');
  const recent = recentSkills(skills, 999).length;
  const favorite = favoriteSkills(skills, 999).length;
  const known = skills.filter((skill) => skill.known).length;
  memory.append(
    sidebarLink('收藏', favorite, state.memoryFilter === 'favorite', () => showMemory('favorite'), '♡'),
    sidebarLink('最近使用', recent, state.memoryFilter === 'recent', () => showMemory('recent'), '◷'),
    sidebarLink('已经认识', known, state.memoryFilter === 'known', () => showMemory('known'), '✓'),
  );
  const privacy = el('div', { className: 'privacy-note' });
  privacy.append(el('span', { text: '●' }), el('p', { text: '个人备注仅保存在这个浏览器' }));
  root.append(workspace, map, memory, privacy);
}

function showMemory(filter) {
  state.page = 'launch';
  state.category = '';
  state.memoryFilter = filter;
  state.taskQuery = '';
  closeDetail(false);
  renderAll();
}

function pageHeading(eyebrow, title, copy = '') {
  const header = el('header', { className: 'page-heading' });
  header.append(el('p', { className: 'eyebrow', text: eyebrow }), el('h1', { text: title }));
  if (copy) header.append(el('p', { className: 'heading-copy', text: copy }));
  return header;
}

function skillRow(skill, reason = '', compact = false) {
  const row = actionButton('', `skill-row${compact ? ' compact' : ''}`, (event) => setSelected({ type: 'local', id: skill.id }, event.currentTarget));
  row.dataset.skillId = skill.id;
  const icon = el('span', { className: 'skill-icon', text: text(skill.name, '?').slice(0, 1).toUpperCase() });
  const copy = el('span', { className: 'skill-row-copy' });
  copy.append(
    el('strong', { text: skill.name, translateText: false }),
    el('span', { text: localSkillSummary(skill, state.locale) || t('detail.noDescription'), translateText: false }),
  );
  const meta = el('span', { className: 'skill-row-meta' });
  if (skill.favorite) meta.append(el('span', { className: 'favorite-mark', text: '♡', attributes: { title: '已收藏' } }));
  if (skill.useCount) meta.append(el('span', { className: 'use-pill', text: t('count.uses', { count: skill.useCount }) }));
  meta.append(el('span', { className: 'chevron', text: '›' }));
  row.append(icon, copy, meta);
  if (reason) {
    const wrapper = el('div', { className: 'search-result' });
    wrapper.append(row, el('p', { className: 'match-reason', text: reason }));
    return wrapper;
  }
  return row;
}

function collection(title, subtitle = '') {
  const section = el('section', { className: 'collection' });
  const header = el('div', { className: 'section-heading' });
  header.append(el('h2', { text: title }));
  if (subtitle) header.append(el('span', { text: subtitle }));
  section.append(header);
  return section;
}

function renderSkillCollection(target, title, skills, empty, limit = 4) {
  const section = collection(title, skills.length ? t('count.items', { count: skills.length }) : '');
  const rows = el('div', { className: 'row-list' });
  for (const skill of skills.slice(0, limit)) rows.append(skillRow(skill, '', true));
  if (!rows.children.length) rows.append(el('p', { className: 'empty-copy', text: empty }));
  section.append(rows);
  target.append(section);
}

function renderLaunch(root) {
  const skills = joinedSkills();
  const hero = el('section', { className: 'task-hero' });
  hero.append(el('p', { className: 'eyebrow', text: '用任务找到能力，不必记住名字' }), el('h1', { text: '今天想完成什么？' }), el('p', { className: 'hero-copy', text: '描述你要做的事，我会从本地能力库中找出最匹配的 Skill。' }));
  const search = el('div', { className: 'task-search' });
  search.append(el('span', { className: 'search-glyph', text: '⌕' }));
  const input = el('input', { attributes: { id: 'task-search', type: 'search', value: state.taskQuery, placeholder: '例如：帮我设计 API、整理会议、分析数据…', autocomplete: 'off', 'aria-label': '搜索 Skill、场景或示例' } });
  input.value = state.taskQuery;
  input.addEventListener('input', () => {
    state.taskQuery = input.value;
    state.category = '';
    state.memoryFilter = '';
    renderLaunchResults();
  });
  search.append(input, el('kbd', { text: '⌘ K' }));
  hero.append(search);
  const shortcuts = el('div', { className: 'scenario-row' });
  for (const term of scenarioTerms) shortcuts.append(actionButton(term, 'scenario-chip', () => {
    state.taskQuery = term;
    state.category = '';
    state.memoryFilter = '';
    renderMain();
    document.getElementById('task-search')?.focus();
  }));
  hero.append(shortcuts);
  root.append(hero, el('div', { className: 'launch-results', attributes: { id: 'launch-results' } }));
  renderLaunchResults();
}

function renderLaunchResults() {
  const root = document.getElementById('launch-results');
  if (!root) return;
  root.replaceChildren();
  const skills = joinedSkills();
  const query = state.taskQuery.trim();

  if (query) {
    const results = searchSkills(skills, query);
    const section = collection('最匹配的能力', results.length ? t('count.priorityItems', { count: results.length }) : '');
    const list = el('div', { className: 'row-list search-list' });
    for (const result of results) {
      const reasons = Array.isArray(result.matchReasonCodes)
        ? result.matchReasonCodes.slice(0, 2).map((reason) => formatMatchReason(state.locale, reason))
        : result.matchReasons.slice(0, 2);
      list.append(skillRow(result.skill, reasons.join(' · ')));
    }
    if (!results.length) {
      const empty = el('div', { className: 'zero-state' });
      empty.append(el('span', { className: 'zero-icon', text: '⌕' }), el('h2', { text: '暂时没找到匹配项' }), el('p', { text: '试试描述目标或产物，例如“整理会议纪要”“优化 PostgreSQL 查询”。' }));
      const cats = el('div', { className: 'scenario-row centered' });
      for (const category of CATEGORIES) cats.append(actionButton(category, 'scenario-chip', () => { state.taskQuery = ''; state.category = category; renderMain(); }));
      empty.append(cats);
      list.append(empty);
    }
    section.append(list);
    root.append(section);
    return;
  }

  if (state.category) {
    const items = skillsForCategory(skills, state.category);
    const section = collection(state.category, t('count.skills', { count: items.length }));
    const rows = el('div', { className: 'row-list' });
    for (const skill of items) rows.append(skillRow(skill, '', true));
    section.append(rows);
    root.append(section);
    return;
  }

  if (state.memoryFilter) {
    const filters = {
      favorite: ['收藏', favoriteSkills(skills, 999), '还没有收藏。打开一个 Skill 后点“收藏”。'],
      recent: ['最近使用', recentSkills(skills, 999), '复制示例或点击“我用过”后会出现在这里。'],
      known: ['已经认识', skills.filter((skill) => skill.known), '标记“已认识”的 Skill 会集中在这里。'],
    };
    const [title, items, empty] = filters[state.memoryFilter];
    renderSkillCollection(root, title, items, empty, 999);
    return;
  }

  const overview = el('div', { className: 'overview-grid' });
  renderSkillCollection(overview, '最近使用', recentSkills(skills), '还没有使用记录，先从一个常用场景开始。');
  renderSkillCollection(overview, '收藏', favoriteSkills(skills), '收藏常用 Skill，下次会更快。');
  root.append(overview);

  const daily = dailySkill(skills);
  const spotlight = collection('今天认识一个 Skill', '每天一个，慢慢建立能力地图');
  if (daily) {
    const card = actionButton('', 'spotlight-card', (event) => setSelected({ type: 'local', id: daily.id }, event.currentTarget));
    card.dataset.skillId = daily.id;
    card.append(el('span', { className: 'spotlight-icon', text: daily.name.slice(0, 1).toUpperCase() }));
    const copy = el('span', { className: 'spotlight-copy' });
    copy.append(
      el('span', { className: 'soft-label', text: daily.category }),
      el('strong', { text: daily.name, translateText: false }),
      el('p', { text: localSkillSummary(daily, state.locale), translateText: false }),
    );
    card.append(copy, el('span', { className: 'spotlight-open', text: '认识一下  ↗' }));
    spotlight.append(card);
  }
  root.append(spotlight);

  const map = collection('能力地图', t('count.localSkills', { count: skills.length }));
  const grid = el('div', { className: 'category-grid' });
  const counts = categoryCounts(skills);
  CATEGORIES.forEach((category, index) => {
    const card = actionButton('', 'category-card', () => { state.category = category; renderAll(); });
    card.append(el('span', { className: 'category-icon', text: categoryGlyphs[index] }));
    const copy = el('span'); copy.append(el('strong', { text: category }), el('small', { text: t('count.skills', { count: counts[category] }) }));
    card.append(copy, el('span', { className: 'chevron', text: '›' }));
    grid.append(card);
  });
  map.append(grid);
  root.append(map);
}

function managementOf(skill) {
  return skill?.management && typeof skill.management === 'object' ? skill.management : {};
}

function renderInstalled(root) {
  const skills = joinedSkills();
  const managed = skills.filter((skill) => managementOf(skill).managed);
  const heading = pageHeading('本地能力库', '已安装', '查看来源、管理状态与恢复点。手动放入目录的 Skill 不会被自动更新。');
  const actions = el('div', { className: 'heading-actions' });
  const checkUpdates = actionButton(state.updateChecking ? '正在检查…' : '检查更新', 'button secondary', checkForUpdates);
  checkUpdates.disabled = state.updateChecking || managed.length === 0;
  const updateAll = actionButton(t('installed.updateAllCount', { count: managed.length }), 'button primary', (event) => {
    setSelected({ type: 'batch', action: 'updateAll', count: managed.length }, event.currentTarget);
    previewOperation('updateAll', {});
  });
  updateAll.disabled = managed.length === 0 || !state.session.capabilities.install;
  actions.append(checkUpdates, updateAll);
  heading.append(actions);
  root.append(heading);

  const stats = el('div', { className: 'stats-row' });
  for (const [value, label, tone] of [[skills.length, '全部 Skill', 'purple'], [managed.length, '可自动管理', 'green'], [skills.length - managed.length, '手动管理', 'gray'], [state.backups.length, '恢复点', 'amber']]) {
    const card = el('article', { className: `stat-card ${tone}` });
    card.append(el('strong', { text: String(value) }), el('span', { text: label }));
    stats.append(card);
  }
  root.append(stats);

  const installed = collection('本地 Skill', t('count.items', { count: skills.length }));
  const rows = el('div', { className: 'installed-list' });
  for (const skill of skills) {
    const management = managementOf(skill);
    const row = actionButton('', 'installed-row', (event) => setSelected({ type: 'local', id: skill.id }, event.currentTarget));
    row.dataset.skillId = skill.id;
    const icon = el('span', { className: 'skill-icon', text: skill.name.slice(0, 1).toUpperCase() });
    const copy = el('span', { className: 'installed-copy' });
    copy.append(
      el('strong', { text: skill.name, translateText: false }),
      el('small', {
        text: management.managed
          ? text(management.source, t('installed.sourceRecorded'))
          : `${skill.root} · ${t('installed.localDirectory')}`,
        translateText: false,
      }),
    );
    const badges = el('span', { className: 'installed-badges' });
    badges.append(el('span', { className: `status-badge ${management.managed ? 'managed' : 'manual'}`, text: management.managed ? '已管理' : '手动管理' }));
    if (management.managed) {
      const update = updateStatusPresentation(management.updateStatus);
      badges.append(el('span', { className: `update-badge ${update.tone}`, text: t(update.labelKey) }));
      badges.append(el('span', { className: 'agent-badge', text: array(management.agents).join(' · ') || 'Codex', translateText: false }));
    }
    row.append(icon, copy, badges, el('span', { className: 'chevron', text: '›' }));
    rows.append(row);
  }
  installed.append(rows);
  root.append(installed);

  const backups = collection('恢复点', state.backups.length
    ? t('installed.totalSize', { size: formatBytes(state.backups.reduce((sum, item) => sum + item.sizeBytes, 0)) })
    : '尚无备份');
  const backupRows = el('div', { className: 'backup-list' });
  for (const backup of state.backups) {
    const row = actionButton('', 'backup-row', (event) => setSelected({ type: 'backup', id: backup.id }, event.currentTarget));
    row.append(el('span', { className: 'backup-icon', text: '↶' }));
    const copy = el('span'); copy.append(
      el('strong', { text: shortDate(backup.createdAt) }),
      el('small', { text: t('installed.backupMeta', { operation: operationName(backup.action), count: backup.entryCount }) }),
    );
    row.append(copy, el('span', { className: 'backup-size', text: formatBytes(backup.sizeBytes) }), el('span', { className: 'chevron', text: '›' }));
    backupRows.append(row);
  }
  if (!state.backups.length) backupRows.append(el('p', { className: 'empty-copy', text: '首次安装、更新或卸载前会自动创建恢复点。' }));
  backups.append(backupRows);
  root.append(backups);
}

function remoteKey(skill) {
  return text(skill?.id) || `${text(skill?.source)}#${text(skill?.skillId || skill?.name)}`;
}

function remoteCompatibility(skill) {
  if (skill?.installed === true) return 'installed';
  if (skill?.installable === false) return 'browseOnly';
  return state.remoteCompatibility.get(remoteKey(skill)) || 'previewable';
}

function remoteStatusKey(skill) {
  return ({
    installed: 'remote.installed',
    browseOnly: 'remote.browseOnly',
    installable: 'remote.installable',
    manual: 'remote.manualRequired',
    previewable: 'remote.previewable',
  })[remoteCompatibility(skill)] || 'remote.previewable';
}

function remoteRow(skill) {
  const row = actionButton('', 'remote-row', (event) => setSelected({ type: 'remote', skill }, event.currentTarget));
  row.dataset.storeSkillId = skill.id;
  const icon = el('span', { className: 'remote-icon', text: '✦' });
  const copy = el('span', { className: 'remote-copy' });
  copy.append(
    el('strong', { text: skill.name, translateText: false }),
    el('small', { text: skill.source, translateText: false }),
  );
  const compatibility = remoteCompatibility(skill);
  const trust = trustPresentation(skill.trustLabel);
  const meta = el('span', { className: 'remote-meta' });
  meta.append(
    el('span', { text: t('count.installs', { count: formatCount(skill.installs) }) }),
    el('span', { className: `trust-badge ${trust.tone}`, text: t(trust.labelKey) }),
    el('span', {
      className: `status-badge ${compatibility === 'installed' ? 'managed' : ['installable', 'previewable'].includes(compatibility) ? 'available' : 'manual'}`,
      text: t(remoteStatusKey(skill)),
    }),
  );
  row.append(icon, copy, meta, el('span', { className: 'chevron', text: '›' }));
  return row;
}

function storeRows(skills, empty = '当前分组暂时没有可显示的 Skill。', className = 'remote-list') {
  const rows = el('div', { className });
  for (const item of skills) rows.append(remoteRow(item));
  if (!skills.length) rows.append(el('p', { className: 'empty-copy', text: empty }));
  return rows;
}

function appendStoreCollection(root, title, subtitle, skills, mode = '') {
  const section = collection(title, subtitle);
  if (mode) section.firstChild.append(actionButton('查看全部', 'text-button', () => showStoreView(mode)));
  section.append(storeRows(skills.slice(0, mode ? 6 : 50)));
  root.append(section);
}

function renderStoreHome(root) {
  const cache = cachePresentation(state.storeHome.cache);
  const cacheBanner = el('div', { className: `store-cache ${cache.tone}` });
  cacheBanner.append(el('strong', { text: t(cache.labelKey) }), el('span', { text: t(cache.messageKey) }));
  root.append(cacheBanner);

  const hero = el('section', { className: 'store-hero' });
  const heroCopy = el('div');
  heroCopy.append(el('p', { className: 'eyebrow', text: 'PUBLIC SKILL ECOSYSTEM' }), el('h2', { text: '从成熟能力开始，而不是从名字开始' }), el('p', { text: '热门、趋势和快速上升榜单来自公开生态；低热度与未知来源会明确提醒审查。' }));
  const heroStats = el('div', { className: 'store-hero-stats' });
  for (const [value, label] of [
    [state.storeHome.views.popular.length, '热门候选'],
    [state.storeHome.views.trending.length, '本周趋势'],
    [STORE_CATEGORIES.length, '生态分类'],
  ]) {
    const stat = el('div');
    stat.append(el('strong', { text: String(value) }), el('span', { text: label }));
    heroStats.append(stat);
  }
  hero.append(heroCopy, heroStats);
  root.append(hero);

  const trusted = [];
  const seen = new Set();
  for (const item of [...state.storeHome.views.popular, ...state.storeHome.views.trending, ...state.storeHome.views.hot]) {
    if (!seen.has(item.id) && ['official', 'popular'].includes(item.trustKind)) { seen.add(item.id); trusted.push(item); }
  }
  appendStoreCollection(root, '官方与高可信', '上游官方标记或高热度社区来源', trusted, 'trusted');

  const rankings = el('div', { className: 'store-ranking-grid' });
  for (const [title, subtitle, key] of [
    ['全部热门', '长期安装量', 'popular'],
    ['本周趋势', '最近 24 小时', 'trending'],
    ['快速上升', '此刻增长更快', 'hot'],
  ]) appendStoreCollection(rankings, title, subtitle, state.storeHome.views[key], key);
  root.append(rankings);

  const categories = collection('按领域探索', '八个常用生态方向');
  const grid = el('div', { className: 'store-category-grid' });
  for (const category of STORE_CATEGORIES) {
    const card = actionButton('', 'store-category-card', () => showStoreCategory(category.id));
    card.append(el('span', { className: 'store-category-icon', text: category.glyph }), el('span'));
    card.lastChild.append(el('strong', { text: category.label }), el('small', { text: category.query.split(' ').slice(0, 3).join(' · ') }));
    card.append(el('span', { className: 'chevron', text: '›' }));
    grid.append(card);
  }
  categories.append(grid);
  root.append(categories);
}

function renderStore(root) {
  root.append(pageHeading('公共能力目录', 'Skill 商店', '浏览公开榜单和生态分类，也可以搜索任意公开 Skill。安装前仍会下载到临时目录并完成静态审计。'));
  const searchCard = el('section', { className: 'discover-search-card store-search-card' });
  const searching = state.storeSearchStatus === 'loading';
  const duplicatePending = isDuplicatePendingSearch(
    state.storeSearchStatus,
    state.storeSearchActiveQuery,
    state.storeQuery,
  );
  const searchForm = el('form', { className: 'discover-form', attributes: { 'aria-busy': searching ? 'true' : 'false' } });
  const searchInput = el('input', { attributes: { id: 'store-search', type: 'search', value: state.storeQuery, placeholder: '搜索任意公开 Skill，例如 react、security、pdf', 'aria-label': '搜索商店 Skill' } });
  searchInput.value = state.storeQuery;
  const searchButton = actionButton(
    duplicatePending ? t('store.search.buttonLoading') : t('store.search.button'),
    `button primary${duplicatePending ? ' is-loading' : ''}`,
    null,
    'submit',
  );
  searchButton.disabled = duplicatePending;
  searchForm.append(el('span', { className: 'search-glyph', text: '⌕' }), searchInput, searchButton);
  searchForm.addEventListener('submit', (event) => { event.preventDefault(); state.storeQuery = searchInput.value; runStoreSearch(); });
  searchInput.addEventListener('input', () => {
    state.storeQuery = searchInput.value;
    if (!searchInput.value) {
      state.storeQuery = '';
      state.remoteResults = [];
      state.storeMessage = '';
      state.storeMode = 'home';
      storeSearchController.clear();
      renderAll();
      return;
    }
    const duplicate = isDuplicatePendingSearch(state.storeSearchStatus, state.storeSearchActiveQuery, searchInput.value);
    searchButton.disabled = duplicate;
    searchButton.classList.toggle('is-loading', duplicate);
    searchButton.textContent = duplicate ? t('store.search.buttonLoading') : t('store.search.button');
  });
  searchCard.append(searchForm);

  const divider = el('div', { className: 'form-divider' }); divider.append(el('span'), el('small', { text: '或者从公开 GitHub 安装' }), el('span'));
  const githubForm = el('form', { className: 'github-form' });
  const source = el('input', { attributes: { name: 'source', type: 'url', placeholder: 'https://github.com/owner/repo', 'aria-label': '公开 GitHub 仓库地址', required: 'true' } });
  const skill = el('input', { attributes: { name: 'skill', placeholder: 'Skill 名称', 'aria-label': 'Skill 名称', required: 'true', pattern: SKILL_NAME_PATTERN } });
  githubForm.append(source, skill, actionButton('检查来源', 'button secondary', null, 'submit'));
  githubForm.addEventListener('submit', (event) => {
    event.preventDefault();
    const remote = {
      id: `${source.value}#${skill.value}`,
      skillId: skill.value.trim(),
      name: skill.value.trim(),
      source: source.value.trim(),
      description: '来自你提供的公开 GitHub 仓库',
      installs: 0,
      trustLabel: '需审查',
      trustReason: '手动提供的来源尚未经过商店元数据核对',
      installable: true,
      installed: false,
      manualSource: true,
      url: '',
    };
    setSelected({ type: 'remote', skill: remote }, event.submitter);
  });
  searchCard.append(divider, githubForm);
  root.append(searchCard);

  const capability = el('div', { className: `capability-banner ${state.session.capabilities.install ? 'ready' : 'limited'}` });
  capability.append(
    el('span', { text: state.session.capabilities.install ? '●' : '!' }),
    el('p', {
      text: state.session.capabilities.install
        ? t('store.capabilityStatus', { version: state.session.capabilities.cliVersion || '1.5.9' })
        : t('store.capabilityLimited'),
    }),
  );
  root.append(capability);

  if (state.storeMode === 'search') {
    if (searching) {
      root.append(renderStoreSearchLoading(document, {
        title: t('store.search.loadingTitle'),
        copy: t('store.search.loadingCopy'),
      }));
      return;
    }
    const results = collection('搜索结果', state.remoteResults.length ? t('count.publicSkills', { count: state.remoteResults.length }) : '');
    const searchMessage = state.storeSearchStatus === 'error'
      ? `${t('store.search.error')}：${state.storeSearchError?.message || t('error.unknown')}`
      : state.storeSearchStatus === 'empty' ? t('store.search.empty') : state.storeMessage;
    const rows = storeRows(state.remoteResults, searchMessage || t('store.search.empty'), 'remote-list store-search-results');
    if (searchMessage && state.remoteResults.length) rows.prepend(el('p', { className: 'empty-copy', text: searchMessage }));
    results.append(rows);
    root.append(results);
    return;
  }

  if (state.storeLoading && !state.storeLoaded) {
    const loading = el('div', { className: 'store-loading' });
    loading.append(el('span', { className: 'loading-orb' }), el('strong', { text: '正在获取公共榜单' }), el('p', { text: '本地启动台仍可离线使用。' }));
    root.append(loading);
    return;
  }
  if (state.storeMessage && !state.storeLoaded) {
    const unavailable = el('div', { className: 'discover-intro store-unavailable' });
    unavailable.append(el('span', { className: 'zero-icon', text: '⌁' }), el('h2', { text: '商店暂时无法连接' }), el('p', { text: state.storeMessage }), actionButton('重新加载', 'button secondary', () => loadStoreHome(true)));
    root.append(unavailable);
    return;
  }
  if (state.storeMode === 'home') {
    renderStoreHome(root);
    return;
  }
  const categoryId = state.storeMode.startsWith('category:') ? state.storeMode.slice('category:'.length) : '';
  const category = STORE_CATEGORIES.find((item) => item.id === categoryId);
  const titles = { popular: '全部热门', trending: '本周趋势', hot: '快速上升', trusted: '官方与高可信' };
  const title = category?.label || titles[state.storeMode] || '商店列表';
  const results = collection(title, t('count.publicSkills', { count: state.storeList.skills.length }));
  results.append(storeRows(state.storeList.skills, state.storeMessage || '当前列表暂时没有结果。'));
  root.append(results);
}

function runStoreSearch() {
  const query = state.storeQuery.trim();
  state.storeMode = 'search';
  if (query.length < 2) {
    state.storeSearchStatus = 'error';
    state.storeSearchError = new Error(t('store.search.tooShort'));
    state.remoteResults = [];
    renderMain();
    return;
  }
  void storeSearchController.run(query);
}

async function loadStoreHome(force = false) {
  if ((state.storeLoaded && !force) || state.storeLoading) return;
  state.storeLoading = true;
  state.storeMessage = '';
  renderMain();
  try {
    state.storeHome = normalizeStoreHome(await api.storeHome());
    state.storeLoaded = true;
  } catch (error) {
    state.storeMessage = t('error.storeHome', { message: error.message });
  } finally {
    state.storeLoading = false;
    renderAll();
  }
}

async function loadStoreList(options) {
  if (state.storeLoading) return;
  state.storeLoading = true;
  state.storeMessage = '';
  state.storeList = normalizeStoreList({});
  renderAll();
  try {
    state.storeList = normalizeStoreList(await api.storeList({ ...options, limit: 30 }));
  } catch (error) {
    state.storeMessage = t('error.storeList', { message: error.message });
  } finally {
    state.storeLoading = false;
    renderAll();
  }
}

function showStoreView(view) {
  state.page = 'store';
  state.storeQuery = '';
  state.remoteResults = [];
  state.storeMessage = '';
  storeSearchController.clear();
  closeDetail(false);
  if (view === 'home') {
    state.storeMode = 'home';
    renderAll();
    void loadStoreHome();
    return;
  }
  state.storeMode = view;
  if (view === 'trusted') {
    const seen = new Set();
    const skills = [...state.storeHome.views.popular, ...state.storeHome.views.trending, ...state.storeHome.views.hot].filter((item) => {
      if (seen.has(item.id) || !['official', 'popular'].includes(item.trustKind)) return false;
      seen.add(item.id); return true;
    });
    state.storeList = normalizeStoreList({ view, skills, cache: state.storeHome.cache });
    renderAll();
    return;
  }
  void loadStoreList({ view });
}

function showStoreCategory(categoryId) {
  state.page = 'store';
  state.storeQuery = '';
  state.remoteResults = [];
  storeSearchController.clear();
  state.storeMode = `category:${categoryId}`;
  closeDetail(false);
  void loadStoreList({ category: categoryId });
}

async function checkForUpdates() {
  if (state.updateChecking) return;
  state.updateChecking = true;
  renderMain();
  try {
    const payload = await api.skills(state.scopeAll, true);
    state.skills = Array.isArray(payload?.skills) ? payload.skills.filter((skill) => skill && typeof skill.id === 'string') : state.skills;
    const managed = state.skills.map(managementOf).filter((item) => item.managed);
    const available = managed.filter((item) => item.updateStatus === 'available').length;
    const unknown = managed.filter((item) => item.updateStatus === 'unknown').length;
    toast(available
      ? t('status.updatesAvailable', { count: available })
      : unknown ? t('status.updatesUnknown') : t('status.allCurrent'));
  } catch (error) {
    toast(t('error.updateCheck', { message: error.message }));
  } finally {
    state.updateChecking = false;
    renderAll();
  }
}

function renderMain() {
  const root = document.getElementById('main-content');
  if (!root) return;
  root.replaceChildren();
  if (state.loading && !state.skills.length) {
    const loading = el('div', { className: 'loading-state' });
    loading.append(el('span', { className: 'loading-orb' }), el('h1', { text: '正在整理你的能力地图' }), el('p', { text: '扫描本地 Skill 与个人记忆…' }));
    root.append(loading);
    return;
  }
  if (state.page === 'installed') renderInstalled(root);
  else if (state.page === 'store') renderStore(root);
  else renderLaunch(root);
}

function detailHeader(kicker, title, status = '', rawTitle = false) {
  const header = el('header', { className: 'detail-header' });
  const close = actionButton('×', 'detail-close', () => closeDetail());
  close.id = 'detail-close'; close.setAttribute('aria-label', t('app.closeDetail'));
  header.append(
    el('p', { className: 'eyebrow', text: kicker }),
    el('h2', { text: title, translateText: !rawTitle }),
  );
  if (status) header.append(el('span', { className: 'detail-status', text: status }));
  header.append(close);
  return header;
}

function detailSection(title) {
  const section = el('section', { className: 'detail-section' });
  if (title) section.append(el('h3', { text: title }));
  return section;
}

function appendFacts(parent, title, values, fallback) {
  const section = detailSection(title);
  const list = el('ul', { className: 'fact-list' });
  for (const value of array(values)) list.append(el('li', { text: value, translateText: false }));
  if (!list.children.length) list.append(el('li', { className: 'muted', text: fallback }));
  section.append(list);
  parent.append(section);
}

function persistSkill(nextState, skillId, message = '') {
  saveUser(nextState);
  renderSidebar();
  renderMain();
  renderDetail();
  if (message) toast(message);
  state.selected = { type: 'local', id: skillId };
}

function renderLocalDetail(root, skill) {
  const management = managementOf(skill);
  root.append(detailHeader(skill.category, skill.name, skill.metadataStatus === 'derived' ? '自动摘要' : '本地', true));
  const intro = el('section', { className: 'detail-intro' });
  intro.append(
    el('div', { className: 'detail-skill-icon', text: skill.name.slice(0, 1).toUpperCase(), translateText: false }),
    el('p', { text: localSkillSummary(skill, state.locale) || t('detail.noSummary'), translateText: false }),
  );
  root.append(intro);

  const memory = detailSection('个人记忆');
  const memoryStats = el('div', { className: 'memory-stats' });
  for (const [value, label] of [
    [skill.useCount || 0, t('detail.usageCount')],
    [t(skill.known ? 'detail.known' : 'detail.learning'), t('detail.familiarity')],
    [skill.lastUsedAt ? shortDate(skill.lastUsedAt) : t('detail.never'), t('detail.recentUse')],
  ]) {
    const item = el('div'); item.append(el('strong', { text: String(value) }), el('span', { text: label })); memoryStats.append(item);
  }
  const memoryActions = el('div', { className: 'detail-actions' });
  memoryActions.append(
    actionButton(skill.favorite ? '取消收藏' : '♡ 收藏', 'button secondary', () => persistSkill(toggleFavorite(state.user, skill.id), skill.id)),
    actionButton('我用过', 'button secondary', () => persistSkill(markUsed(state.user, skill.id), skill.id, '已记入最近使用')),
    actionButton(skill.known ? '标为待认识' : '✓ 已认识', 'button secondary', () => persistSkill(toggleKnown(state.user, skill.id), skill.id)),
  );
  memory.append(memoryStats, memoryActions);
  root.append(memory);

  appendFacts(root, t('detail.suitable'), skill.useCases, t('detail.suitableFallback'));
  appendFacts(root, t('detail.unsuitable'), skill.notFor, t('detail.unsuitableFallback'));

  const exampleText = array(skill.examples)[0] || skill.trigger || t('detail.defaultPrompt', { name: skill.name });
  const example = detailSection('示例触发语');
  example.append(el('p', { className: 'example-box', text: exampleText, translateText: false }), actionButton('复制触发语', 'button primary wide', async () => {
    try {
      await globalThis.navigator.clipboard.writeText(exampleText);
      persistSkill(markUsed(state.user, skill.id), skill.id, t('detail.copiedUsed'));
    } catch { toast('复制失败，请手动选择文本'); }
  }));
  root.append(example);

  const notes = detailSection('我的备注');
  const note = el('textarea', { attributes: { maxlength: '2000', placeholder: t('detail.notesPlaceholderShort'), 'aria-label': t('detail.notesAria') } });
  note.value = skill.note;
  note.addEventListener('change', () => { saveUser(updateNote(state.user, skill.id, note.value)); toast('备注已保存在当前浏览器'); });
  notes.append(note, el('small', { className: 'muted', text: '离开输入框时自动保存，不会上传。' }));
  root.append(notes);

  const related = relatedSkills(skill, joinedSkills());
  if (related.length) {
    const section = detailSection('相关 Skill');
    const chips = el('div', { className: 'related-list' });
    for (const item of related) chips.append(actionButton(item.name, 'related-chip', (event) => setSelected({ type: 'local', id: item.id }, event.currentTarget), 'button', false));
    section.append(chips); root.append(section);
  }

  if (state.page === 'installed') {
    const lifecycle = detailSection('安装管理');
    const source = el('div', { className: 'management-card' });
    source.append(el('span', { className: `status-dot ${management.managed ? 'managed' : 'manual'}` }), el('div'));
    source.lastChild.append(
      el('strong', { text: management.managed ? '由 skills CLI 管理' : '手动管理' }),
      el('small', {
        text: management.managed ? text(management.source, t('installed.sourceRecorded')) : t('detail.noSource'),
        translateText: !management.managed,
      }),
    );
    lifecycle.append(source);
    if (management.managed) {
      const actions = el('div', { className: 'detail-actions stacked' });
      const agents = array(management.agents).filter((item) => ['codex', 'claude-code', 'cursor'].includes(item));
      const update = actionButton('预览更新', 'button primary wide', () => previewOperation('update', { skillId: skill.id, agents }));
      const remove = actionButton('预览卸载', 'button danger subtle wide', () => previewOperation('uninstall', { skillId: skill.id, agents }));
      update.disabled = !state.session.capabilities.install;
      remove.disabled = !state.session.capabilities.install;
      actions.append(update, remove); lifecycle.append(actions);
    }
    root.append(lifecycle);
  }

  const technical = el('details', { className: 'technical-detail' });
  technical.append(el('summary', { text: '技术信息' }));
  for (const [label, value] of [['来源范围', skill.root], ['更新时间', skill.updatedAt], ['标签', array(skill.tags).join('、') || t('detail.none')], ['路径', skill.path || t('detail.none')]]) {
    technical.append(el('p', {
      text: `${translateUi(state.locale, label)}: ${value}`,
      translateText: false,
    }));
  }
  root.append(technical);
  renderPreview(root);
}

function renderAgentSelector(parent) {
  const section = detailSection('安装到');
  const list = el('div', { className: 'agent-list' });
  for (const agent of state.agents) {
    const label = el('label', { className: `agent-option${agent.available ? '' : ' disabled'}` });
    const input = el('input', { attributes: { type: 'checkbox', value: agent.id } });
    input.checked = state.selectedAgents.has(agent.id);
    input.disabled = !agent.available;
    input.addEventListener('change', () => { if (input.checked) state.selectedAgents.add(agent.id); else state.selectedAgents.delete(agent.id); });
    const copy = el('span'); copy.append(
      el('strong', { text: agent.name, translateText: false }),
      el('small', { text: agent.detected ? '已检测到' : '未检测到配置目录' }),
    );
    label.append(input, copy); list.append(label);
  }
  section.append(list); parent.append(section);
}

function renderManualGuide(root, details) {
  const reason = manualReasonPresentation(details.reason);
  const guide = details.guide;
  const section = detailSection(t('manual.title'));
  section.className += ' manual-guide';

  const reasonCard = el('div', { className: `manual-reason ${reason.tone}` });
  reasonCard.append(
    el('span', { className: 'manual-reason-icon', text: '!' }),
    el('div'),
  );
  reasonCard.lastChild.append(
    el('strong', { text: t(reason.titleKey) }),
    el('p', { text: t(reason.copyKey) }),
  );
  section.append(reasonCard, el('p', { className: 'manual-upstream-warning', text: t('manual.upstreamWarning') }));

  const observedRows = [];
  if (details.observed.file && Number.isSafeInteger(details.observed.bytes)) {
    observedRows.push(t('manual.observedFile', {
      file: details.observed.file,
      size: formatBytes(details.observed.bytes),
    }));
  } else if (Number.isSafeInteger(details.observed.bytes)) {
    observedRows.push(t('manual.observedSize', { size: formatBytes(details.observed.bytes) }));
  }
  if (Number.isSafeInteger(details.limits.fileBytes)) {
    observedRows.push(t('manual.fileLimit', { size: formatBytes(details.limits.fileBytes) }));
  }
  if (Number.isSafeInteger(details.limits.totalBytes)) {
    observedRows.push(t('manual.totalLimit', { size: formatBytes(details.limits.totalBytes) }));
  }
  if (Number.isSafeInteger(details.limits.archiveBytes)) {
    observedRows.push(t('manual.archiveLimit', { size: formatBytes(details.limits.archiveBytes) }));
  }
  if (observedRows.length) {
    const facts = el('div', { className: 'manual-facts' });
    facts.append(el('strong', { text: t('manual.blockedDetails') }));
    for (const row of observedRows) facts.append(el('span', { text: row, translateText: false }));
    section.append(facts);
  }

  const requirements = el('div', { className: 'manual-subsection' });
  requirements.append(el('h4', { text: t('manual.requirements') }));
  if (guide.requirements.length) {
    const list = el('ul', { className: 'manual-requirements' });
    for (const requirement of guide.requirements) list.append(el('li', { text: requirement, translateText: false }));
    requirements.append(list);
  } else {
    requirements.append(el('p', { className: 'muted', text: t('manual.noRequirements') }));
  }
  section.append(requirements);

  const commands = el('div', { className: 'manual-subsection' });
  commands.append(el('h4', { text: t('manual.commands') }));
  if (guide.commands.length) {
    const list = el('div', { className: 'manual-command-list' });
    for (const command of guide.commands) {
      const card = el('div', { className: `manual-command ${command.risk}` });
      const heading = el('div', { className: 'manual-command-heading' });
      heading.append(
        el('span', { className: `manual-risk ${command.risk}`, text: t(`manual.command.${command.risk}`) }),
        actionButton(
          command.copyAllowed ? t('manual.copy') : t('manual.copyDisabled'),
          'button secondary small',
          command.copyAllowed ? async () => {
            try {
              await globalThis.navigator.clipboard.writeText(command.command);
              toast(t('manual.copied'));
            } catch {
              toast(t('manual.copyFailed'));
            }
          } : null,
          'button',
          false,
        ),
      );
      heading.lastChild.disabled = !command.copyAllowed;
      card.append(heading, el('pre', { text: command.command, translateText: false }));
      list.append(card);
    }
    commands.append(list);
  } else {
    commands.append(el('p', { className: 'muted', text: t('manual.noCommands') }));
  }
  section.append(commands);

  if (guide.truncated) section.append(el('p', { className: 'manual-truncated', text: t('manual.truncated') }));
  if (guide.status === 'unavailable') section.append(el('p', { className: 'manual-truncated', text: t('manual.guideUnavailable') }));
  const documentationUrl = guide.readmeUrl || guide.sourceUrl;
  if (documentationUrl) {
    section.append(el('a', {
      className: 'button primary wide manual-doc-link',
      text: t(guide.readmeUrl ? 'manual.openDocs' : 'manual.openRepo'),
      attributes: { target: '_blank', rel: 'noopener noreferrer', href: documentationUrl },
    }));
  }
  root.append(section);
}

function renderRemoteDetail(root, skill) {
  const installed = skill.installed === true;
  const trust = trustPresentation(skill.trustLabel);
  const compatibility = remoteCompatibility(skill);
  const manualGuide = state.manualGuides.get(remoteKey(skill));
  const detail = state.remoteDetails.get(skill.id);
  const description = detail?.description || skill.description;
  root.append(detailHeader('公开 Skill', skill.name, t(remoteStatusKey(skill)), true));
  const intro = el('section', { className: 'detail-intro remote' });
  intro.append(el('div', { className: 'detail-skill-icon', text: '✦' }), el('div'));
  intro.lastChild.append(
    el('p', {
      text: skill.manualSource ? t('store.manualDescription') : text(description, t('detail.upstreamMissing')),
      translateText: false,
    }),
    el('small', {
      text: `${skill.source} · ${t('count.installs', { count: formatCount(skill.installs) })}`,
      translateText: false,
    }),
  );
  if (state.remoteDetailLoading === skill.id) intro.lastChild.append(el('small', { className: 'detail-loading-copy', text: '正在读取公开详情…' }));
  root.append(intro);
  const trustSection = detailSection('来源可信度');
  const trustCard = el('div', { className: `trust-card ${trust.tone}` });
  trustCard.append(
    el('span', { className: `trust-badge ${trust.tone}`, text: t(trust.labelKey) }),
    el('p', {
      text: state.locale === 'en' ? t(trust.explanationKey) : text(skill.trustReason, t(trust.explanationKey)),
      translateText: false,
    }),
  );
  trustSection.append(trustCard);
  root.append(trustSection);
  const source = detailSection('来源');
  source.append(
    el('p', { className: 'source-box', text: skill.source, translateText: false }),
    el('p', {
      className: 'muted',
      text: skill.installable === false
        ? state.locale === 'en' ? t('detail.browseOnly') : text(skill.installReason, t('detail.browseOnly'))
        : t('detail.publicOnly'),
      translateText: false,
    }),
  );
  root.append(source);
  if (manualGuide) {
    renderManualGuide(root, manualGuide);
    return;
  }
  renderAgentSelector(root);
  const security = detailSection('安装前检查');
  const checks = el('ul', { className: 'check-list' });
  for (const item of ['固定到 Git commit，执行前内容不可漂移', '单文件不超过 2 MB，总量不超过 20 MB', '检查提权、破坏性命令、凭据路径与可疑上传', '高风险结果禁止通过页面安装']) checks.append(el('li', { text: item }));
  security.append(checks);
  const preview = actionButton(skill.installable === false ? '该来源仅支持浏览' : '下载并预览安装', 'button primary wide', () => previewOperation('install', { source: skill.source, skill: skill.skillId || skill.name, agents: [...state.selectedAgents] }));
  preview.disabled = !state.session.capabilities.install || installed || state.previewLoading || skill.installable === false || compatibility === 'manual';
  security.append(preview);
  if (installed) security.append(el('p', { className: 'muted', text: '同一来源的 Skill 已安装，请在“已安装”页管理。' }));
  root.append(security);
  renderPreview(root);
}

async function loadRemoteDetail(skill) {
  if (!skill?.id || state.remoteDetails.has(skill.id) || state.remoteDetailLoading === skill.id) return;
  state.remoteDetailLoading = skill.id;
  renderDetail();
  try {
    const detail = normalizeStoreDetail(await api.storeDetail(skill.id));
    if (detail.id) state.remoteDetails.set(skill.id, detail);
  } catch {
    // Listing metadata remains useful when the optional public detail page is unavailable.
  } finally {
    if (state.remoteDetailLoading === skill.id) state.remoteDetailLoading = '';
    if (state.selected?.type === 'remote' && state.selected.skill?.id === skill.id) renderDetail();
  }
}

function renderBackupDetail(root, backup) {
  root.append(detailHeader('恢复点', shortDate(backup.createdAt), operationName(backup.action)));
  const intro = el('section', { className: 'detail-intro' });
  intro.append(el('div', { className: 'detail-skill-icon', text: '↶' }), el('p', {
    text: t('operation.backupDetail', { count: backup.entryCount, size: formatBytes(backup.sizeBytes) }),
  }));
  root.append(intro);
  const warning = el('div', { className: 'warning-card' });
  warning.append(el('strong', { text: '恢复会覆盖当前内容' }), el('p', { text: '先预览将覆盖的位置，再明确确认。备份不会自动删除。' }));
  root.append(warning, actionButton('预览恢复', 'button primary wide', () => previewOperation('restore', { backupId: backup.id })));
  renderPreview(root);
}

function renderBatchDetail(root, selected) {
  root.append(detailHeader('批量管理', '更新全部', t('count.items', { count: selected.count })));
  const intro = el('section', { className: 'detail-intro' });
  intro.append(el('div', { className: 'detail-skill-icon', text: '↻' }), el('p', { text: t('operation.batchCopy') }));
  root.append(intro);
  const note = el('div', { className: 'warning-card' });
  note.append(el('strong', { text: '手动管理的 Skill 不受影响' }), el('p', { text: t('operation.batchNote') }));
  root.append(note);
  renderPreview(root);
}

function operationName(action) {
  const key = ({
    install: 'operation.installBackup',
    update: 'operation.updateBackup',
    updateAll: 'operation.updateAllBackup',
    uninstall: 'operation.uninstallBackup',
    restore: 'operation.restoreBackup',
  })[action] || 'operation.genericBackup';
  return t(key);
}

function renderPreview(root) {
  if (state.previewLoading) {
    const loading = detailSection('正在生成安全预览');
    loading.append(el('div', { className: 'inline-loader' }), el('p', { className: 'muted', text: '正在解析来源、固定版本并检查文件…' }));
    root.append(loading); return;
  }
  if (!state.preview) return;
  const preview = state.preview;
  const risk = riskPresentation(preview.audit);
  const section = detailSection('执行预览');
  const header = el('div', { className: `risk-card ${risk.tone}` });
  header.append(el('span', { className: 'risk-icon', text: risk.blocked ? '×' : risk.requiresConfirmation ? '!' : '✓' }), el('div'));
  header.lastChild.append(
    el('strong', { text: t(risk.labelKey) }),
    el('p', { text: text(preview.summary, t('operation.affectsFiles', { operation: operationName(preview.action) })), translateText: false }),
  );
  section.append(header);

  const changes = Array.isArray(preview.changes) ? preview.changes : [];
  if (changes.length) {
    const list = el('ul', { className: 'change-list' });
    for (const change of changes.slice(0, 20)) list.append(el('li', {
      text: `${text(change.kind, 'change')} · ${displayPath(change.path) || t('operation.unknownLocation')}`,
      translateText: false,
    }));
    if (changes.length > 20) list.append(el('li', { text: t('operation.extraChanges', { count: changes.length - 20 }) }));
    section.append(list);
  }
  const findings = Array.isArray(preview.audit?.findings) ? preview.audit.findings : [];
  if (findings.length) {
    const findingsRoot = el('details', { className: 'findings' });
    findingsRoot.append(el('summary', { text: t('operation.auditFindings', { count: findings.length }) }));
    for (const finding of findings.slice(0, 30)) findingsRoot.append(el('p', {
      text: `${text(finding.severity, 'info').toUpperCase()} · ${text(finding.file, t('operation.file'))} · ${text(finding.message, t('operation.suspicious'))}`,
      translateText: false,
    }));
    section.append(findingsRoot);
  } else if (preview.action === 'install') {
    section.append(el('p', { className: 'audit-clear', text: '✓ 静态检查未发现已知危险模式，但这不等同于绝对安全。' }));
  }

  if (risk.requiresConfirmation) {
    const confirm = el('label', { className: 'confirm-risk' });
    const check = el('input', { attributes: { type: 'checkbox' } });
    check.checked = state.riskConfirmed;
    check.addEventListener('change', () => { state.riskConfirmed = check.checked; renderDetail(); });
    confirm.append(check, el('span', { text: t(preview.action === 'restore' ? 'operation.restoreConfirm' : 'operation.riskConfirm') }));
    section.append(confirm);
  }
  const execute = actionButton(
    risk.blocked ? t('operation.blocked') : t('operation.confirmVerb', { verb: operationVerb(preview.action) }),
    `button ${risk.blocked ? 'danger' : 'primary'} wide`,
    executePreview,
  );
  execute.disabled = risk.blocked || (risk.requiresConfirmation && !state.riskConfirmed) || Boolean(state.operation && !operationPresentation(state.operation).terminal);
  section.append(execute);
  root.append(section);
}

function operationVerb(action) {
  const key = ({
    install: 'operation.installVerb',
    update: 'operation.updateVerb',
    updateAll: 'operation.updateAllVerb',
    uninstall: 'operation.uninstallVerb',
    restore: 'operation.restoreVerb',
  })[action] || 'operation.executeVerb';
  return t(key);
}

function renderOperation(root) {
  if (!state.operation) return;
  const view = operationPresentation(state.operation);
  const panel = el('section', { className: `operation-panel ${view.status}` });
  const copy = el('div'); copy.append(
    el('strong', { text: t(view.labelKey) }),
    el('span', { text: view.message || t('operation.preparing'), translateText: false }),
  );
  const progress = el('div', { className: 'progress-track' });
  const bar = el('span', { className: 'progress-bar' }); bar.style.width = `${view.progress}%`; progress.append(bar);
  panel.append(copy, el('b', { text: `${view.progress}%` }), progress);
  if (view.terminal) panel.append(actionButton('关闭', 'button secondary small', () => { state.operation = null; renderAll(); }));
  root.prepend(panel);
}

function renderDetail() {
  const root = document.getElementById('detail-panel');
  if (!root) return;
  root.replaceChildren();
  root.classList.toggle('has-selection', Boolean(state.selected));
  if (!state.selected) {
    const skills = joinedSkills();
    const placeholder = el('div', { className: 'detail-placeholder' });
    placeholder.append(el('span', { className: 'placeholder-orb', text: 'S' }), el('h2', { text: '能力会留下记忆' }), el('p', { text: '选择一个 Skill，查看用途、触发语和个人备注。使用越多，启动台越懂你的习惯。' }));
    const stats = el('div', { className: 'placeholder-stats' });
    for (const [value, label] of [[favoriteSkills(skills, 999).length, '收藏'], [recentSkills(skills, 999).length, '用过'], [skills.filter((skill) => skill.known).length, '已认识']]) {
      const item = el('div'); item.append(el('strong', { text: String(value) }), el('span', { text: label })); stats.append(item);
    }
    placeholder.append(stats, el('small', { text: '个人记忆仅存于此浏览器' }));
    root.append(placeholder);
    return;
  }
  if (state.selected.type === 'local') {
    const skill = joinedSkills().find((item) => item.id === state.selected.id);
    if (skill) renderLocalDetail(root, skill); else closeDetail(false);
  } else if (state.selected.type === 'remote') {
    renderRemoteDetail(root, state.selected.skill);
  } else if (state.selected.type === 'backup') {
    const backup = state.backups.find((item) => item.id === state.selected.id);
    if (backup) renderBackupDetail(root, backup); else closeDetail(false);
  } else if (state.selected.type === 'batch') {
    renderBatchDetail(root, state.selected);
  }
}

async function previewOperation(action, input) {
  if (state.previewLoading) return;
  const selectedRemote = action === 'install' && state.selected?.type === 'remote'
    ? state.selected.skill
    : null;
  const selectedRemoteKey = selectedRemote ? remoteKey(selectedRemote) : '';
  let compatibilityChanged = false;
  state.preview = null;
  state.previewLoading = true;
  state.riskConfirmed = false;
  renderDetail();
  try {
    state.preview = await api.preview(buildPreviewBody(action, input));
    if (selectedRemoteKey) {
      state.manualGuides.delete(selectedRemoteKey);
      state.remoteCompatibility.set(selectedRemoteKey, 'installable');
      compatibilityChanged = true;
    }
  } catch (error) {
    if (error.code === 'manual_install_required' && selectedRemoteKey) {
      state.manualGuides.set(selectedRemoteKey, normalizeManualInstallDetails(error.details));
      state.remoteCompatibility.set(selectedRemoteKey, 'manual');
      compatibilityChanged = true;
    } else {
      toast(error.message);
    }
  } finally {
    state.previewLoading = false;
    if (compatibilityChanged && state.page === 'store') renderMain();
    renderDetail();
  }
}

async function executePreview() {
  if (!state.preview?.previewToken) return;
  try {
    state.operation = await api.execute(state.preview.previewToken, state.riskConfirmed);
    state.preview = null;
    renderAll();
    pollOperation(state.operation.operationId);
  } catch (error) { toast(error.message); }
}

async function pollOperation(operationId) {
  try {
    const operation = await api.operation(operationId);
    if (state.operation?.operationId !== operationId) return;
    state.operation = operation;
    renderAll();
    const view = operationPresentation(operation);
    if (!view.terminal) {
      globalThis.setTimeout(() => pollOperation(operationId), 700);
    } else if (view.success) {
      await Promise.all([loadSkills(false), loadBackups(false)]);
      toast('操作已完成，并创建了可恢复备份');
    }
  } catch (error) {
    state.operation = { ...state.operation, status: 'failed', progress: 100, error: error.message };
    renderAll();
  }
}

function syncTopbar() {
  for (const button of document.querySelectorAll('[data-page]')) button.setAttribute('aria-current', button.dataset.page === state.page ? 'page' : 'false');
  const status = document.getElementById('sync-status');
  if (status) status.textContent = state.loading ? t('status.syncing') : t('count.skills', { count: state.skills.length });
}

function renderAll() {
  syncTopbar();
  renderSidebar();
  renderMain();
  renderDetail();
  renderOperation(document.getElementById('main-content'));
}

async function loadSkills(render = true) {
  try {
    const payload = await api.skills(state.scopeAll);
    state.skills = Array.isArray(payload?.skills) ? payload.skills.filter((skill) => skill && typeof skill === 'object' && typeof skill.id === 'string') : [];
  } catch (error) {
    if (!state.skills.length) toast(t('error.localSkills', { message: error.message }));
  }
  if (render) renderAll();
}

async function loadBackups(render = true) {
  try { state.backups = normalizeBackups(await api.backups()); } catch { state.backups = []; }
  if (render) renderAll();
}

async function initialize() {
  applyDocumentLocale();
  buildShell();
  renderAll();
  const results = await Promise.allSettled([api.session(), api.agents(), api.skills(state.scopeAll), api.backups(), api.signature(state.scopeAll)]);
  if (results[0].status === 'fulfilled') state.session = normalizeSession(results[0].value);
  if (results[1].status === 'fulfilled') state.agents = normalizeAgents(results[1].value);
  if (results[2].status === 'fulfilled') state.skills = Array.isArray(results[2].value?.skills) ? results[2].value.skills.filter((skill) => skill && typeof skill.id === 'string') : [];
  if (results[3].status === 'fulfilled') state.backups = normalizeBackups(results[3].value);
  if (results[4].status === 'fulfilled') state.signature = text(results[4].value?.signature);
  state.selectedAgents = new Set(state.agents.filter((agent) => agent.available && (agent.default || agent.detected && agent.id === 'codex')).map((agent) => agent.id));
  if (!state.selectedAgents.size) {
    const first = state.agents.find((agent) => agent.available);
    if (first) state.selectedAgents.add(first.id);
  }
  state.loading = false;
  renderAll();
  if (results[2].status === 'rejected') toast('无法连接本地 Skill 服务，请稍后刷新');
  scheduleSignaturePoll();
}

let signatureTimer = null;
function scheduleSignaturePoll() {
  if (signatureTimer) globalThis.clearTimeout(signatureTimer);
  signatureTimer = globalThis.setTimeout(async () => {
    if (!document.hidden) {
      try {
        const payload = await api.signature(state.scopeAll);
        const next = text(payload?.signature);
        if (next && next !== state.signature) {
          state.signature = next;
          await Promise.all([loadSkills(false), loadBackups(false)]);
          renderAll();
        }
      } catch { /* offline local state remains usable */ }
    }
    scheduleSignaturePoll();
  }, 4000);
}

document.addEventListener('keydown', (event) => {
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault();
    if (state.page !== 'launch') setPage('launch');
    globalThis.setTimeout(() => document.getElementById('task-search')?.focus(), 0);
    return;
  }
  if (event.key === 'Escape') {
    if (state.selected) { event.preventDefault(); closeDetail(); return; }
    const storeSearch = document.getElementById('store-search');
    if (storeSearch?.value) {
      storeSearch.value = '';
      state.storeQuery = '';
      state.remoteResults = [];
      state.storeMessage = '';
      state.storeMode = 'home';
      storeSearchController.clear();
      renderAll();
      globalThis.setTimeout(() => document.getElementById('store-search')?.focus(), 0);
      return;
    }
    const search = document.getElementById('task-search');
    if (search?.value) { search.value = ''; state.taskQuery = ''; renderLaunchResults(); search.focus(); }
    return;
  }
  if (!['ArrowDown', 'ArrowUp', 'Enter'].includes(event.key)) return;
  const storeSearching = state.page === 'store' && state.storeMode === 'search' && state.storeQuery.trim();
  const results = [...document.querySelectorAll(storeSearching ? '.store-search-results .remote-row' : '.search-list .skill-row')];
  if (!results.length || (!storeSearching && !state.taskQuery.trim())) return;
  const current = results.indexOf(document.activeElement);
  if (event.key === 'Enter') {
    event.preventDefault();
    (current >= 0 ? results[current] : results[0]).click();
    return;
  }
  event.preventDefault();
  results[nextSearchIndex(current, results.length, event.key)].focus();
});

initialize();
