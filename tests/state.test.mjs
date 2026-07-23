import assert from 'node:assert/strict';
import test from 'node:test';

import {
  LEGACY_STORAGE_KEY,
  STORAGE_KEY,
  createMemoryStorage,
  loadUserState,
  saveUserState,
  markUsed,
  toggleFavorite,
  toggleKnown,
  updateNote,
} from '../scripts/static/state.mjs';

test('storage uses the Skill Compass namespace', () => {
  assert.equal(STORAGE_KEY, 'skill-compass:user-state:v1');
  assert.equal(LEGACY_STORAGE_KEY, 'skill-help:user-state:v1');
});

test('legacy user state migrates once when the new key is absent', () => {
  const storage = createMemoryStorage();
  storage.setItem(LEGACY_STORAGE_KEY, JSON.stringify({
    version: 1,
    skills: {
      api: {
        useCount: 2,
        lastUsedAt: '2026-07-21T09:30:00.000Z',
        favorite: true,
        known: false,
        note: '旧版笔记',
      },
    },
  }));

  const state = loadUserState(storage);

  assert.equal(state.skills.api.note, '旧版笔记');
  assert.deepEqual(JSON.parse(storage.getItem(STORAGE_KEY)), state);
  assert.notEqual(storage.getItem(LEGACY_STORAGE_KEY), null);
});

test('a new state uses the version 1 schema', () => {
  const state = loadUserState(createMemoryStorage());

  assert.deepEqual(state, { version: 1, skills: {} });
});

test('corrupt saved JSON recovers to an empty version 1 state', () => {
  const storage = createMemoryStorage();
  storage.setItem(STORAGE_KEY, '{not json');

  assert.deepEqual(loadUserState(storage), { version: 1, skills: {} });
});

test('markUsed increments count and records the supplied use time', () => {
  const usedAt = '2026-07-21T09:30:00.000Z';
  const state = markUsed(loadUserState(createMemoryStorage()), 'api-designer', usedAt);

  assert.deepEqual(state.skills['api-designer'], { useCount: 1, lastUsedAt: usedAt, favorite: false, known: false, note: '' });
  assert.equal(markUsed(state, 'api-designer', usedAt).skills['api-designer'].useCount, 2);
});

test('favorite and note updates preserve the other user fields', () => {
  let state = loadUserState(createMemoryStorage());
  state = toggleFavorite(state, 'api-designer');
  state = updateNote(state, 'api-designer', '先用于订单接口');

  assert.deepEqual(state.skills['api-designer'], {
    useCount: 0,
    lastUsedAt: null,
    favorite: true,
    known: false,
    note: '先用于订单接口',
  });
});

test('known toggle preserves the other user fields', () => {
  let state = markUsed(loadUserState(createMemoryStorage()), 'api-designer', '2026-07-21T09:30:00.000Z');
  state = toggleFavorite(state, 'api-designer');
  state = updateNote(state, 'api-designer', '先用于订单接口');
  state = toggleKnown(state, 'api-designer');

  assert.deepEqual(state.skills['api-designer'], {
    useCount: 1,
    lastUsedAt: '2026-07-21T09:30:00.000Z',
    favorite: true,
    known: true,
    note: '先用于订单接口',
  });
  assert.equal(toggleKnown(state, 'api-designer').skills['api-designer'].known, false);
});

test('save/load strips unknown top-level and per-skill fields', () => {
  const storage = createMemoryStorage();
  saveUserState(storage, {
    version: 999,
    ignored: true,
    skills: {
      api: { useCount: 3, lastUsedAt: '2026-07-21T09:30:00.000Z', favorite: true, known: true, note: '保留', injected: '<script>' },
    },
  });

  assert.deepEqual(loadUserState(storage), {
    version: 1,
    skills: {
      api: { useCount: 3, lastUsedAt: '2026-07-21T09:30:00.000Z', favorite: true, known: true, note: '保留' },
    },
  });
});

test('load strips injected fields from untrusted storage JSON directly', () => {
  const storage = createMemoryStorage();
  storage.setItem(STORAGE_KEY, JSON.stringify({
    version: 1,
    untrustedTopLevel: true,
    skills: {
      api: {
        useCount: 3,
        lastUsedAt: '2026-07-21T09:30:00.000Z',
        favorite: true,
        known: true,
        note: '保留',
        injected: '<script>window.pwned = true</script>',
      },
    },
  }));

  assert.deepEqual(loadUserState(storage), {
    version: 1,
    skills: {
      api: { useCount: 3, lastUsedAt: '2026-07-21T09:30:00.000Z', favorite: true, known: true, note: '保留' },
    },
  });
});

test('load retains an own __proto__ skill record without changing the skills prototype', () => {
  const storage = createMemoryStorage();
  storage.setItem(STORAGE_KEY, '{"version":1,"skills":{"__proto__":{"useCount":3,"lastUsedAt":"2026-07-21T09:30:00.000Z","favorite":true,"known":true,"note":"保留","injected":true}}}');

  const state = loadUserState(storage);

  assert.equal(Object.getPrototypeOf(state.skills), Object.prototype);
  assert.ok(Object.hasOwn(state.skills, '__proto__'));
  assert.deepEqual(state.skills.__proto__, {
    useCount: 3,
    lastUsedAt: '2026-07-21T09:30:00.000Z',
    favorite: true,
    known: true,
    note: '保留',
  });
});

test('storage access failures recover without throwing', () => {
  const unavailableStorage = {
    getItem() { throw new Error('blocked'); },
    setItem() { throw new Error('blocked'); },
  };

  assert.deepEqual(loadUserState(unavailableStorage), { version: 1, skills: {} });
  assert.doesNotThrow(() => saveUserState(unavailableStorage, { version: 1, skills: {} }));
});

test('state updates do not mutate their input state', () => {
  const input = {
    version: 1,
    skills: {
      api: { useCount: 2, lastUsedAt: '2026-07-20T10:00:00.000Z', favorite: false, known: false, note: '原笔记' },
    },
  };
  const expectedInput = structuredClone(input);

  for (const update of [
    (state) => markUsed(state, 'api', '2026-07-21T10:00:00.000Z'),
    (state) => toggleFavorite(state, 'api'),
    (state) => toggleKnown(state, 'api'),
    (state) => updateNote(state, 'api', '新笔记'),
  ]) {
    const result = update(input);
    assert.notStrictEqual(result, input);
    assert.notStrictEqual(result.skills, input.skills);
    assert.deepEqual(input, expectedInput);
  }
});

test('markUsed saturates at the maximum safe count through save and load', () => {
  const storage = createMemoryStorage();
  const state = markUsed({
    version: 1,
    skills: {
      api: { useCount: Number.MAX_SAFE_INTEGER, lastUsedAt: null, favorite: false, known: false, note: '' },
    },
  }, 'api', '2026-07-21T09:30:00.000Z');

  assert.equal(state.skills.api.useCount, Number.MAX_SAFE_INTEGER);
  saveUserState(storage, state);
  assert.equal(loadUserState(storage).skills.api.useCount, Number.MAX_SAFE_INTEGER);
});

test('state normalization ignores overlong ids and truncates notes', () => {
  const state = loadUserState(createMemoryStorage());
  const overlongId = 'x'.repeat(257);

  assert.deepEqual(markUsed(state, overlongId), state);
  assert.equal(updateNote(state, 'api', '字'.repeat(2001)).skills.api.note.length, 2000);
});

test('load retains the 300 most recently used skills', () => {
  const storage = createMemoryStorage();
  const skills = {};
  for (let index = 0; index <= 300; index += 1) {
    const id = `skill-${String(index).padStart(3, '0')}`;
    skills[id] = {
      useCount: index,
      lastUsedAt: new Date(Date.UTC(2026, 0, 1) + index * 1000).toISOString(),
      favorite: false,
      known: false,
      note: '',
    };
  }
  storage.setItem(STORAGE_KEY, JSON.stringify({ version: 1, skills }));

  const state = loadUserState(storage);

  assert.equal(Object.keys(state.skills).length, 300);
  assert.ok(Object.hasOwn(state.skills, 'skill-300'));
  assert.ok(!Object.hasOwn(state.skills, 'skill-000'));
});

test('save evicts lowest-priority records until the serialized state fits the byte limit', () => {
  const storage = createMemoryStorage();
  const skills = {};
  for (let index = 0; index < 300; index += 1) {
    const id = `skill-${String(index).padStart(3, '0')}`;
    skills[id] = {
      useCount: index,
      lastUsedAt: new Date(Date.UTC(2026, 0, 1) + index * 1000).toISOString(),
      favorite: false,
      known: false,
      note: '字'.repeat(2000),
    };
  }

  saveUserState(storage, { version: 1, skills });
  const serialized = storage.getItem(STORAGE_KEY);

  assert.ok(new TextEncoder().encode(serialized).length <= 750000);
  assert.ok(Object.keys(loadUserState(storage).skills).length < 300);
});

test('only strict UTC ISO timestamps are retained', () => {
  const storage = createMemoryStorage();
  storage.setItem(STORAGE_KEY, JSON.stringify({
    version: 1,
    skills: {
      valid: { useCount: 0, lastUsedAt: '2026-07-21T09:30:00.000Z', favorite: false, known: false, note: '' },
      noTimezone: { useCount: 0, lastUsedAt: '2026-07-21T09:30:00.000', favorite: false, known: false, note: '' },
      nonStandard: { useCount: 0, lastUsedAt: '2026/07/21 09:30:00Z', favorite: false, known: false, note: '' },
    },
  }));

  const state = loadUserState(storage);
  assert.equal(state.skills.valid.lastUsedAt, '2026-07-21T09:30:00.000Z');
  assert.equal(state.skills.noTimezone.lastUsedAt, null);
  assert.equal(state.skills.nonStandard.lastUsedAt, null);
  assert.equal(markUsed(state, 'valid', '2026-07-21T09:30:00').skills.valid.lastUsedAt, null);
});

test('first use of special skill ids creates own records without prototype leakage', () => {
  let state = loadUserState(createMemoryStorage());
  for (const id of ['__proto__', 'constructor', 'toString']) {
    state = markUsed(state, id, '2026-07-21T09:30:00.000Z');
    assert.ok(Object.hasOwn(state.skills, id));
    assert.equal(state.skills[id].useCount, 1);
  }

  assert.equal(Object.getPrototypeOf(state.skills), Object.prototype);
});

test('epoch timestamps rank ahead of null timestamps during capacity trimming', () => {
  const storage = createMemoryStorage();
  const skills = {
    'z-epoch': { useCount: 0, lastUsedAt: '1970-01-01T00:00:00.000Z', favorite: false, known: false, note: '' },
  };
  for (let index = 0; index < 300; index += 1) {
    skills[`null-${String(index).padStart(3, '0')}`] = {
      useCount: 0,
      lastUsedAt: null,
      favorite: false,
      known: false,
      note: '',
    };
  }
  storage.setItem(STORAGE_KEY, JSON.stringify({ version: 1, skills }));

  const state = loadUserState(storage);

  assert.equal(Object.keys(state.skills).length, 300);
  assert.ok(Object.hasOwn(state.skills, 'z-epoch'));
  assert.ok(!Object.hasOwn(state.skills, 'null-299'));
});
