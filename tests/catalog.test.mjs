import assert from 'node:assert/strict';
import test from 'node:test';

import {
  CATEGORIES,
  categoryCounts,
  dailySkill,
  favoriteSkills,
  homeCollections,
  joinUserState,
  recentSkills,
  relatedSkills,
  skillsForCategory,
} from '../scripts/static/catalog.mjs';

const skills = [
  { id: 'api', name: 'api-designer', category: '架构与运维', related: ['python'], summaryZh: '设计接口' },
  { id: 'python', name: 'python-pro', category: '开发与代码', related: ['api'], summaryZh: 'Python 开发' },
  { id: 'lark', name: 'lark-doc', category: '飞书办公', related: [], summaryZh: '飞书文档' },
];

test('joinUserState adds normalized local state without mutating API skill records', () => {
  const joined = joinUserState(skills, { skills: { api: { favorite: true, known: true, useCount: 2, lastUsedAt: '2026-07-20T10:00:00.000Z', note: '接口' } } });

  assert.equal(joined[0].favorite, true);
  assert.equal(joined[0].note, '接口');
  assert.equal(joined[1].favorite, false);
  assert.equal(skills[0].favorite, undefined);
});

test('recent and favorite skills are ranked from local state', () => {
  const joined = joinUserState(skills, { skills: {
    api: { favorite: true, useCount: 1, lastUsedAt: '2026-07-20T10:00:00.000Z' },
    python: { favorite: true, useCount: 5, lastUsedAt: '2026-07-21T10:00:00.000Z' },
  } });

  assert.deepEqual(recentSkills(joined).map((skill) => skill.id), ['python', 'api']);
  assert.deepEqual(favoriteSkills(joined).map((skill) => skill.id), ['python', 'api']);
});

test('daily skill is deterministic for a given date and excludes known skills when possible', () => {
  const joined = joinUserState(skills, { skills: { api: { known: true } } });
  const first = dailySkill(joined, '2026-07-21');
  const second = dailySkill(joined, '2026-07-21');

  assert.equal(first.id, second.id);
  assert.notEqual(first.id, 'api');
});

test('category counts keep all six fixed categories and filtering is compact', () => {
  const counts = categoryCounts(skills);

  assert.deepEqual(CATEGORIES, ['开发与代码', '架构与运维', '数据与 AI', '飞书办公', '内容与设计', '工作流与系统']);
  assert.equal(counts['开发与代码'], 1);
  assert.equal(counts['数据与 AI'], 0);
  assert.deepEqual(skillsForCategory(skills, '飞书办公').map((skill) => skill.id), ['lark']);
  assert.deepEqual(skillsForCategory(skills, '未知分类'), []);
});

test('related lookup resolves matching id or name, excluding the current skill', () => {
  assert.deepEqual(relatedSkills(skills[0], skills).map((skill) => skill.id), ['python']);
});

test('home collections remain bounded for a catalog of more than one hundred skills', () => {
  const large = Array.from({ length: 120 }, (_, index) => ({
    id: `skill-${index}`,
    name: `skill-${index}`,
    category: CATEGORIES[index % CATEGORIES.length],
    favorite: index < 10,
    lastUsedAt: `2026-07-20T10:${String(index % 60).padStart(2, '0')}:00.000Z`,
  }));
  const home = homeCollections(large, '2026-07-21');

  assert.ok(home.recent.length <= 4);
  assert.ok(home.favorites.length <= 4);
  assert.equal(home.daily.length, 1);
  assert.equal(home.categories.length, 6);
  assert.ok(home.recent.length + home.favorites.length + home.daily.length < large.length);
});
