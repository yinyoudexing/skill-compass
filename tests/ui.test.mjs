import assert from 'node:assert/strict';
import test from 'node:test';

import { readFile } from 'node:fs/promises';

import {
  createButton,
  createDetailFocusState,
  nextSearchIndex,
  renderSearchResults,
  renderSkillButton,
  renderStoreSearchLoading,
} from '../scripts/static/views.mjs';
import { translateUi } from '../scripts/static/i18n.mjs';

class FakeElement {
  constructor(tagName) {
    this.tagName = tagName;
    this.children = [];
    this.attributes = {};
    this.dataset = {};
    this.listeners = {};
    this.text = '';
  }

  set innerHTML(_value) { throw new Error('views must not use innerHTML for skill data'); }
  set textContent(value) { this.text = String(value); }
  append(...children) { this.children.push(...children); }
  setAttribute(name, value) { this.attributes[name] = String(value); }
  addEventListener(name, handler) { this.listeners[name] = handler; }
}

const document = { createElement: (tagName) => new FakeElement(tagName) };

function textOf(node) {
  return [node.text, ...node.children.flatMap(textOf)];
}

test('skill button keeps untrusted API text as textContent and exposes an accessible action', () => {
  const dangerous = '<img src=x onerror=alert(1)>';
  const button = renderSkillButton(document, { id: 'unsafe', name: dangerous, summaryZh: dangerous }, () => {});

  assert.equal(button.tagName, 'button');
  assert.equal(button.attributes.type, 'button');
  assert.ok(textOf(button).includes(dangerous));
});

test('form buttons can opt into submit semantics while ordinary actions stay non-submitting', () => {
  const ordinary = createButton(document, '普通操作');
  const submit = createButton(document, '搜索', { type: 'submit' });

  assert.equal(ordinary.attributes.type, 'button');
  assert.equal(submit.attributes.type, 'submit');
});

test('search results render match reasons and no-result friendly state without HTML interpolation', () => {
  const list = new FakeElement('section');
  renderSearchResults(document, list, [{ skill: { id: 'api', name: 'api-designer', summaryZh: '设计接口' }, matchReasons: ['关键词“接口”匹配别名'] }], () => {});
  assert.ok(textOf(list).some((text) => text.includes('关键词“接口”')));

  const empty = new FakeElement('section');
  renderSearchResults(document, empty, [], () => {});
  assert.ok(textOf(empty).some((text) => text.includes('没有找到')));
});

test('keyboard result navigation wraps and starts from the correct edge', () => {
  assert.equal(nextSearchIndex(-1, 5, 'ArrowDown'), 0);
  assert.equal(nextSearchIndex(-1, 5, 'ArrowUp'), 4);
  assert.equal(nextSearchIndex(4, 5, 'ArrowDown'), 0);
  assert.equal(nextSearchIndex(0, 5, 'ArrowUp'), 4);
});

test('store search loading renders five accessible skeleton rows', () => {
  const loading = renderStoreSearchLoading(document, {
    title: '正在联网搜索',
    copy: '正在查询公共 Skill 目录…',
  });

  assert.equal(loading.attributes.role, 'status');
  assert.equal(loading.attributes['aria-live'], 'polite');
  assert.equal(loading.attributes['aria-busy'], 'true');
  assert.equal(loading.children.at(-1).children.length, 5);
  assert.ok(textOf(loading).includes('正在联网搜索'));
});

test('switching from a related skill detail restores the original card after closing', () => {
  const originalCard = { focusCount: 0, focus() { this.focusCount += 1; } };
  const relatedButton = { focusCount: 0, focus() { this.focusCount += 1; } };
  const focusState = createDetailFocusState();

  focusState.open(originalCard);
  focusState.open(relatedButton, { preserveRestoreTarget: true });
  focusState.close();

  assert.equal(originalCard.focusCount, 1);
  assert.equal(relatedButton.focusCount, 0);
});

test('closing after a detail action rerenders the content and focuses the current original card', () => {
  const staleCard = { focusCount: 0, isConnected: false, focus() { this.focusCount += 1; } };
  const currentCard = { focusCount: 0, focus() { this.focusCount += 1; } };
  const focusState = createDetailFocusState({ resolveTarget: (id) => id === 'api' ? currentCard : null });

  focusState.open({ skillId: 'api', fallback: staleCard });
  focusState.close();

  assert.equal(currentCard.focusCount, 1);
  assert.equal(staleCard.focusCount, 0);
});

test('closing a removed daily card detail falls back when its original card is disconnected', () => {
  const staleDailyCard = { focusCount: 0, isConnected: false, focus() { this.focusCount += 1; } };
  const fallback = { focusCount: 0, focus() { this.focusCount += 1; } };
  const focusState = createDetailFocusState({ resolveTarget: () => null, fallbackTarget: fallback });

  focusState.open({ skillId: 'daily', fallback: staleDailyCard });
  focusState.close();

  assert.equal(staleDailyCard.focusCount, 0);
  assert.equal(fallback.focusCount, 1);
});

test('static shell avoids a noisy main live region and provides an accessible search label', async () => {
  const index = await readFile(new URL('../scripts/static/index.html', import.meta.url), 'utf8');
  const app = await readFile(new URL('../scripts/static/app.mjs', import.meta.url), 'utf8');

  assert.ok(!index.includes('aria-live'));
  assert.ok(index.includes('rel="icon" href="data:image/svg+xml'));
  assert.ok(app.includes("'aria-label': '搜索 Skill、场景或示例'"));
});

test('store replaces discover with rankings, categories, cache state and accessible search', async () => {
  const app = await readFile(new URL('../scripts/static/app.mjs', import.meta.url), 'utf8');
  const styles = await readFile(new URL('../scripts/static/styles.css', import.meta.url), 'utf8');

  assert.ok(app.includes("navButton(t('nav.store'), 'store'"));
  assert.ok(!app.includes("navButton('发现', 'discover'"));
  assert.ok(app.includes('function renderStore('));
  assert.ok(app.includes('api.storeHome()'));
  assert.ok(app.includes('api.storeList('));
  assert.ok(app.includes("'aria-label': '搜索商店 Skill'"));
  assert.ok(app.includes('STORE_CATEGORIES'));
  assert.ok(styles.includes('.store-hero'));
  assert.ok(styles.includes('.trust-badge'));
  assert.ok(styles.includes('.store-category-grid'));
});

test('store search and language controls expose loading, persistence and horizontal button styles', async () => {
  const app = await readFile(new URL('../scripts/static/app.mjs', import.meta.url), 'utf8');
  const styles = await readFile(new URL('../scripts/static/styles.css', import.meta.url), 'utf8');

  assert.ok(app.includes('createStoreSearchController'));
  assert.ok(app.includes('renderStoreSearchLoading'));
  assert.ok(app.includes("'aria-busy'"));
  assert.ok(app.includes('loadLocale(storage)'));
  assert.ok(app.includes('saveLocale(storage'));
  assert.ok(app.includes('language-switch'));
  assert.ok(app.includes('document.documentElement.lang'));
  assert.match(styles, /\.discover-form \.button[^}]*white-space:\s*nowrap/);
  assert.match(styles, /\.discover-form \.button[^}]*min-width:\s*80px/);
  assert.match(styles, /\.discover-form \.button[^}]*flex:\s*0 0 auto/);
  assert.ok(styles.includes('.store-search-skeleton'));
  assert.ok(!app.includes("setAttribute('aria-label', '关闭详情')"));
});

test('manual installation guide is rendered inline with safe copy and official documentation actions', async () => {
  const app = await readFile(new URL('../scripts/static/app.mjs', import.meta.url), 'utf8');
  const styles = await readFile(new URL('../scripts/static/styles.css', import.meta.url), 'utf8');

  assert.ok(app.includes('normalizeManualInstallDetails'));
  assert.ok(app.includes('manualGuides: new Map()'));
  assert.ok(app.includes("error.code === 'manual_install_required'"));
  assert.ok(app.includes('function renderManualGuide('));
  assert.ok(app.includes('command.copyAllowed'));
  assert.ok(app.includes("target: '_blank', rel: 'noopener noreferrer'"));
  assert.ok(styles.includes('.manual-guide'));
  assert.ok(styles.includes('.manual-command'));
});

test('a selected mobile detail panel remains visible after a viewport resize', async () => {
  const styles = await readFile(new URL('../scripts/static/styles.css', import.meta.url), 'utf8');
  assert.match(styles, /\.detail-panel\.has-selection\s*\{\s*transform:\s*translateY\(0\);\s*\}/);
});

test('every fixed Chinese string literal in the app has an English interface translation', async () => {
  const app = await readFile(new URL('../scripts/static/app.mjs', import.meta.url), 'utf8');
  const literals = [...app.matchAll(/['"]([^'"\n]*[\u3400-\u9fff][^'"\n]*)['"]/gu)].map((match) => match[1]);
  const deliberateLanguageLabels = new Set(['中']);
  const untranslated = [...new Set(literals.filter((value) => (
    !deliberateLanguageLabels.has(value) && translateUi('en', value) === value
  )))].sort();

  assert.deepEqual(untranslated, []);
});

test('dynamic interface messages do not bypass the translation dictionary', async () => {
  const app = await readFile(new URL('../scripts/static/app.mjs', import.meta.url), 'utf8');
  const chineseTemplates = [...app.matchAll(/`([^`\n]*[\u3400-\u9fff][^`\n]*)`/gu)]
    .map((match) => match[1])
    .sort();

  assert.deepEqual(chineseTemplates, []);
});
