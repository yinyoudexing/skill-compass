import assert from 'node:assert/strict';
import test from 'node:test';

import { scoreSkill, searchSkills } from '../scripts/static/search.mjs';

const apiSkill = {
  id: 'api',
  name: 'api-designer',
  aliases: ['接口设计'],
  useCases: ['设计 REST API'],
  examples: ['为订单服务编写 OpenAPI 契约'],
  category: '架构与运维',
  tags: ['REST', 'OpenAPI'],
  description: 'Design resource-oriented APIs',
  path: '~/.agents/skills/api-designer/SKILL.md',
  lastUsedAt: '2026-07-20T10:00:00Z',
  updatedAt: '2026-07-22T10:00:00Z',
};

const freshLowScoreSkill = {
  ...apiSkill,
  id: 'fresh-low-score',
  name: 'fresh-low-score',
  aliases: [],
  useCases: [],
  tags: ['接口设计'],
  lastUsedAt: '2026-07-22T10:00:00Z',
  updatedAt: '2026-07-19T10:00:00Z',
};

test('exact name or alias match receives 100 points and explains why', () => {
  const byName = scoreSkill(apiSkill, 'api-designer');
  const byAlias = scoreSkill(apiSkill, '接口设计');

  assert.equal(byName.score, 100);
  assert.equal(byAlias.score, 100);
  assert.ok(byName.matchReasons.some((reason) => reason.includes('名称')));
  assert.ok(byAlias.matchReasons.some((reason) => reason.includes('别名')));
  assert.deepEqual(byName.matchReasonCodes, [{ key: 'search.reason.exactName', values: {} }]);
  assert.deepEqual(byAlias.matchReasonCodes, [{ key: 'search.reason.exactAlias', values: {} }]);
});

test('a complete use-case sentence receives 60 points', () => {
  const result = scoreSkill(apiSkill, '设计 REST API');

  assert.equal(result.score, 60);
  assert.ok(result.matchReasons.some((reason) => reason.includes('场景')));
});

test('a complete example sentence receives 60 points', () => {
  const result = scoreSkill(apiSkill, '为订单服务编写 OpenAPI 契约');

  assert.equal(result.score, 60);
  assert.ok(result.matchReasons.some((reason) => reason.includes('示例')));
});

test('keywords are weighted and an all-words match receives the 20-point bonus', () => {
  const tagOnlySkill = { ...apiSkill, useCases: [], examples: [] };
  const oneWord = scoreSkill(tagOnlySkill, 'OpenAPI');
  const allWords = scoreSkill(tagOnlySkill, 'REST OpenAPI');

  assert.equal(oneWord.score, 10);
  assert.equal(allWords.score, 40);
  assert.ok(allWords.matchReasons.some((reason) => reason.includes('全部关键词')));
  assert.equal(allWords.matchReasonCodes.at(-1).key, 'search.reason.allKeywords');
});

test('alias, use-case, and example keywords each receive 20 points', () => {
  const alias = scoreSkill({ ...apiSkill, aliases: ['api contract'] }, 'contract');
  const useCase = scoreSkill({ ...apiSkill, aliases: [] }, '设计');
  const example = scoreSkill(apiSkill, '订单服务');

  assert.equal(alias.score, 20);
  assert.equal(useCase.score, 20);
  assert.equal(example.score, 20);
});

test('description and path keywords each receive 2 points', () => {
  assert.equal(scoreSkill(apiSkill, 'resource-oriented').score, 2);
  assert.equal(scoreSkill(apiSkill, 'agents').score, 2);
});

test('a keyword found in several fields uses only its highest 20-point weight', () => {
  const result = scoreSkill({
    ...apiSkill,
    aliases: ['api contract'],
    useCases: ['设计 contract'],
    examples: ['编写 contract 示例'],
    tags: ['contract'],
    description: 'contract details',
    path: '/contract/SKILL.md',
  }, 'contract');

  assert.equal(result.score, 20);
});

test('search returns at most five skills sorted by score, then recent use, then name', () => {
  const skills = [
    apiSkill,
    { ...apiSkill, id: 'z', name: 'zebra', aliases: ['接口设计'], lastUsedAt: '2026-07-21T10:00:00Z', updatedAt: '2026-07-30T10:00:00Z' },
    { ...apiSkill, id: 'a', name: 'alpha', aliases: ['接口设计'], lastUsedAt: '2026-07-21T10:00:00Z', updatedAt: '2026-07-01T10:00:00Z' },
    { ...apiSkill, id: 'older', name: 'older', aliases: ['接口设计'], lastUsedAt: '2026-07-19T10:00:00Z' },
    { ...apiSkill, id: 'four', name: 'four', aliases: ['接口设计'] },
    { ...apiSkill, id: 'five', name: 'five', aliases: ['接口设计'] },
    { ...apiSkill, id: 'six', name: 'six', aliases: ['接口设计'] },
  ];

  const results = searchSkills(skills, '接口设计');

  assert.equal(results.length, 5);
  assert.deepEqual(
    results.map((result) => result.skill.name),
    ['alpha', 'zebra', 'api-designer', 'five', 'four'],
  );
  assert.ok(results.every((result) => result.matchReasons.length > 0));
});

test('a more recently used low-score match remains behind an older high-score match', () => {
  const results = searchSkills([freshLowScoreSkill, apiSkill], '接口设计');

  assert.deepEqual(results.map((result) => result.skill.id), ['api', 'fresh-low-score']);
  assert.ok(results[0].score > results[1].score);
});

test('search returns no results for an unrelated query', () => {
  assert.deepEqual(searchSkills([apiSkill], '量子计算'), []);
});

test('search returns no results for an empty query', () => {
  assert.deepEqual(searchSkills([apiSkill], '   '), []);
});

test('search breaks final ties by id and then path', () => {
  const skills = [
    { ...apiSkill, id: 'b', name: 'same', aliases: ['匹配'], path: '/a' },
    { ...apiSkill, id: 'a', name: 'same', aliases: ['匹配'], path: '/z' },
    { ...apiSkill, id: 'same', name: 'same', aliases: ['匹配'], path: '/z' },
    { ...apiSkill, id: 'same', name: 'same', aliases: ['匹配'], path: '/a' },
  ];

  const results = searchSkills(skills, '匹配');

  assert.deepEqual(results.map((result) => [result.skill.id, result.skill.path]), [
    ['a', '/z'],
    ['b', '/a'],
    ['same', '/a'],
    ['same', '/z'],
  ]);
});

test('search treats non-UTC timestamps as missing when breaking score ties', () => {
  const results = searchSkills([
    { ...apiSkill, id: 'invalid', name: 'invalid', aliases: ['匹配'], lastUsedAt: '2099-01-01T00:00:00.000' },
    { ...apiSkill, id: 'valid', name: 'valid', aliases: ['匹配'], lastUsedAt: '2026-01-01T00:00:00.000Z' },
  ], '匹配');

  assert.deepEqual(results.map((result) => result.skill.id), ['valid', 'invalid']);
});

test('CJK bigram terms find reversed continuous text without an all-terms bonus', () => {
  const result = scoreSkill({ ...apiSkill, aliases: ['接口设计'], useCases: [], examples: [] }, '设计接口');

  assert.equal(result.score, 40);
  assert.ok(!result.matchReasons.some((reason) => reason.includes('全部关键词')));
});

test('CJK bigram terms are deduplicated for repeated text', () => {
  const result = scoreSkill({ ...apiSkill, aliases: ['接口'], useCases: [], examples: [] }, '接口接口');

  assert.equal(result.score, 20);
  assert.ok(!result.matchReasons.some((reason) => reason.includes('全部关键词')));
});

test('high-weight CJK bigrams outrank a low-weight full description match', () => {
  const result = scoreSkill({
    ...apiSkill,
    aliases: ['接口', '设计'],
    useCases: [],
    examples: [],
    description: '接口设计',
  }, '接口设计');

  assert.ok(result.score >= 40);
  assert.ok(result.matchReasons.some((reason) => reason.includes('别名')));
});
