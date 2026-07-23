import assert from 'node:assert/strict';
import test from 'node:test';

import {
  DEFAULT_LOCALE,
  LEGACY_LOCALE_STORAGE_KEY,
  LOCALE_STORAGE_KEY,
  formatCompactNumber,
  formatMatchReason,
  formatShortDate,
  loadLocale,
  localSkillSummary,
  messageKeys,
  saveLocale,
  translate,
  translateUi,
} from '../scripts/static/i18n.mjs';
import { createMemoryStorage } from '../scripts/static/state.mjs';

test('locale storage uses the Skill Compass namespace and migrates the legacy preference', () => {
  const storage = createMemoryStorage();
  assert.equal(LOCALE_STORAGE_KEY, 'skill-compass:locale:v1');
  assert.equal(LEGACY_LOCALE_STORAGE_KEY, 'skill-help:locale:v1');
  storage.setItem(LEGACY_LOCALE_STORAGE_KEY, JSON.stringify({ version: 1, locale: 'en' }));

  assert.equal(loadLocale(storage), 'en');
  assert.deepEqual(JSON.parse(storage.getItem(LOCALE_STORAGE_KEY)), { version: 1, locale: 'en' });
});

test('Chinese and English dictionaries expose the same complete key set', () => {
  assert.deepEqual(messageKeys('zh-CN'), messageKeys('en'));
  assert.ok(messageKeys('en').includes('nav.store'));
  assert.ok(messageKeys('en').includes('store.search.loading'));
});

test('locale storage defaults to Chinese and ignores corrupt or unsupported values', () => {
  const storage = createMemoryStorage();
  assert.equal(loadLocale(storage), DEFAULT_LOCALE);

  storage.setItem(LOCALE_STORAGE_KEY, '{broken');
  assert.equal(loadLocale(storage), DEFAULT_LOCALE);

  storage.setItem(LOCALE_STORAGE_KEY, JSON.stringify({ version: 1, locale: 'fr' }));
  assert.equal(loadLocale(storage), DEFAULT_LOCALE);
});

test('locale storage persists only supported version 1 values', () => {
  const storage = createMemoryStorage();
  assert.equal(saveLocale(storage, 'en'), 'en');
  assert.deepEqual(JSON.parse(storage.getItem(LOCALE_STORAGE_KEY)), { version: 1, locale: 'en' });

  assert.equal(saveLocale(storage, 'unknown'), DEFAULT_LOCALE);
  assert.deepEqual(JSON.parse(storage.getItem(LOCALE_STORAGE_KEY)), { version: 1, locale: DEFAULT_LOCALE });
});

test('translations interpolate values and missing English entries fall back to Chinese', () => {
  assert.equal(translate('en', 'count.skills', { count: 12 }), '12 skills');
  assert.equal(translate('zh-CN', 'count.skills', { count: 12 }), '12 项能力');
  assert.equal(translate('en', 'missing.key'), 'missing.key');
});

test('semantic search reasons are formatted in the selected language', () => {
  const reason = { key: 'search.reason.mediumKeyword', values: { term: 'API' } };
  assert.equal(formatMatchReason('zh-CN', reason), '关键词“API”匹配别名、场景或示例');
  assert.equal(formatMatchReason('en', reason), '“API” matches an alias, use case, or example');
  assert.equal(formatMatchReason('en', { key: 'search.reason.exactName', values: {} }), 'Exact name match');
});

test('number and date formatting follow the selected locale', () => {
  assert.equal(formatCompactNumber('en', 12000), '12K');
  assert.equal(formatCompactNumber('zh-CN', 12000), '1.2万');
  assert.notEqual(
    formatShortDate('en', '2026-07-23T02:30:00Z'),
    formatShortDate('zh-CN', '2026-07-23T02:30:00Z'),
  );
});

test('local skill summaries prefer Chinese metadata in Chinese and source descriptions in English', () => {
  const skill = { summaryZh: '中文用途', description: 'English source description' };
  assert.equal(localSkillSummary(skill, 'zh-CN'), '中文用途');
  assert.equal(localSkillSummary(skill, 'en'), 'English source description');
  assert.equal(localSkillSummary({ summaryZh: '仅有中文' }, 'en'), '仅有中文');
  assert.equal(localSkillSummary({ description: 'Only source text' }, 'zh-CN'), 'Only source text');
});

test('fixed interface copy translates while unknown source content stays unchanged', () => {
  assert.equal(translateUi('en', 'Skill 商店'), 'Skill Store');
  assert.equal(translateUi('en', '开发与代码'), 'Development & Code');
  assert.equal(translateUi('en', '安装前检查'), 'Pre-install checks');
  assert.equal(translateUi('en', '用户自己写的备注'), '用户自己写的备注');
  assert.equal(translateUi('zh-CN', 'Skill 商店'), 'Skill 商店');
});

test('trust, cache and lifecycle semantic labels are available in both locales', () => {
  assert.equal(translate('en', 'trust.official.label'), 'Official');
  assert.equal(translate('en', 'cache.historical.label'), 'Historical data');
  assert.equal(translate('en', 'risk.medium'), 'Review required');
  assert.equal(translate('en', 'operation.running'), 'Running');
  assert.equal(translate('en', 'update.available'), 'Update available');
});

test('manual install reasons and command safety labels are bilingual', () => {
  assert.equal(translate('zh-CN', 'manual.title'), '手动安装指南');
  assert.equal(translate('en', 'manual.title'), 'Manual installation guide');
  assert.equal(translate('en', 'manual.reason.file.title'), 'A file exceeds the automatic-install limit');
  assert.equal(translate('en', 'manual.command.high'), 'High risk · copying disabled');
  assert.equal(translate('zh-CN', 'remote.previewable'), '可预览');
  assert.equal(translate('en', 'remote.manualRequired'), 'Manual install');
});
