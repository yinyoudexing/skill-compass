import assert from 'node:assert/strict';
import test from 'node:test';

import { renderSkillCard } from '../scripts/static/render.mjs';

class FakeElement {
  constructor(tagName) {
    this.tagName = tagName;
    this.children = [];
    this.text = '';
  }

  set innerHTML(_value) {
    throw new Error('renderSkillCard must not assign untrusted skill text through innerHTML');
  }

  set textContent(value) {
    this.text = String(value);
  }

  append(...children) {
    this.children.push(...children);
  }
}

function collectText(node) {
  return [node.text, ...node.children.flatMap(collectText)];
}

test('renderSkillCard writes malicious skill fields with textContent rather than HTML insertion', () => {
  const dangerous = '<img src=x onerror="window.__pwned=1">';
  const document = { createElement: (tagName) => new FakeElement(tagName) };

  const card = renderSkillCard(document, {
    name: dangerous,
    summaryZh: dangerous,
    description: dangerous,
    root: dangerous,
    tags: [dangerous],
  });

  assert.ok(card instanceof FakeElement);
  assert.ok(collectText(card).includes(dangerous));
});

test('renderSkillCard tolerates null, arrays, and malformed tags as empty skill data', () => {
  const document = { createElement: (tagName) => new FakeElement(tagName) };

  assert.doesNotThrow(() => renderSkillCard(document, null));
  assert.doesNotThrow(() => renderSkillCard(document, []));
  assert.doesNotThrow(() => renderSkillCard(document, { name: '安全', tags: { not: 'an array' } }));
});
