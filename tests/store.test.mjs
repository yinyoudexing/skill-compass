import assert from 'node:assert/strict';
import test from 'node:test';

import {
  STORE_CATEGORIES,
  cachePresentation,
  normalizeStoreDetail,
  normalizeStoreHome,
  normalizeStoreList,
  normalizeStoreSkill,
  trustPresentation,
} from '../scripts/static/store.mjs';


test('store skill normalization keeps only the public display and lifecycle contract', () => {
  const skill = normalizeStoreSkill({
    id: 'owner/repo/demo', skillId: 'demo', name: '<img src=x>', source: 'owner/repo', installs: 12000,
    weeklyInstalls: [1, -2, '3', 4], isOfficial: false, trustLabel: '热门社区', trustReason: '<b>community</b>',
    installable: true, installReason: '', installed: true, installedId: 'agents:demo', description: '<script>alert(1)</script>',
    url: 'https://skills.sh/owner/repo/demo', injected: 'ignore',
  });

  assert.deepEqual(skill, {
    id: 'owner/repo/demo', skillId: 'demo', name: '<img src=x>', source: 'owner/repo', installs: 12000,
    weeklyInstalls: [1, 4], isOfficial: false, trustLabel: '热门社区', trustKind: 'popular', trustReason: '<b>community</b>',
    installable: true, installReason: '', installed: true, installedId: 'agents:demo', description: '<script>alert(1)</script>',
    url: 'https://skills.sh/owner/repo/demo',
  });
  assert.equal(normalizeStoreSkill({ id: '../escape', name: 'bad', source: '../repo' }), null);
});

test('store home is bounded, uses the eight ecosystem categories and normalizes cache state', () => {
  const raw = Array.from({ length: 20 }, (_, index) => ({
    id: `owner/repo/skill-${index}`, skillId: `skill-${index}`, name: `skill-${index}`, source: 'owner/repo', installs: index,
  }));
  const home = normalizeStoreHome({
    views: { popular: raw, trending: raw.slice(0, 2), hot: [null, raw[0]] },
    categories: [{ id: 'frontend', label: '<b>前端</b>', glyph: '<>' }, { id: 'unknown', label: 'unknown' }],
    cache: { status: 'stale', fetchedAt: '2026-07-23T00:00:00Z', ageSeconds: 2000 },
  });

  assert.equal(home.views.popular.length, 12);
  assert.equal(home.views.hot.length, 1);
  assert.equal(home.categories.length, STORE_CATEGORIES.length);
  assert.equal(home.categories[0].label, '前端开发');
  assert.deepEqual(home.cache, { status: 'stale', fetchedAt: '2026-07-23T00:00:00Z', ageSeconds: 2000 });
});

test('store list and detail reject malformed records without losing useful cache metadata', () => {
  const listed = normalizeStoreList({ category: 'frontend', skills: [
    { id: 'owner/repo/demo', skillId: 'demo', name: 'demo', source: 'owner/repo', installs: 4 },
    { id: '', name: 'bad', source: 'owner/repo' },
  ], cache: { status: 'fresh', fetchedAt: '2026-07-23T00:00:00Z', ageSeconds: 2 } });
  const detail = normalizeStoreDetail({
    id: 'owner/repo/demo', source: 'owner/repo', skillId: 'demo', description: '<img>', cache: { status: 'historical' }, extra: true,
  });

  assert.equal(listed.skills.length, 1);
  assert.equal(listed.category, 'frontend');
  assert.deepEqual(detail, { id: 'owner/repo/demo', source: 'owner/repo', skillId: 'demo', description: '<img>', cache: { status: 'historical', fetchedAt: '', ageSeconds: 0 } });
});

test('trust and cache presentations explain status without overstating safety', () => {
  assert.deepEqual(trustPresentation('官方'), {
    kind: 'official', label: '官方', labelKey: 'trust.official.label', tone: 'official',
    explanation: '上游明确标记为官方来源，安装前仍会执行本地审计。',
    explanationKey: 'trust.official.explanation',
  });
  assert.equal(trustPresentation('热门社区').tone, 'popular');
  assert.equal(trustPresentation('unexpected').label, '需审查');
  assert.deepEqual(cachePresentation({ status: 'historical', fetchedAt: '2026-07-01T00:00:00Z' }), {
    status: 'historical', label: '历史数据', labelKey: 'cache.historical.label', tone: 'warning',
    message: '当前展示的是超过 7 天的本地缓存，安装时仍会重新下载最新内容。',
    messageKey: 'cache.historical.message', fetchedAt: '2026-07-01T00:00:00Z',
  });
});
