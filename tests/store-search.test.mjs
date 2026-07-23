import assert from 'node:assert/strict';
import test from 'node:test';

import {
  createStoreSearchController,
  isDuplicatePendingSearch,
} from '../scripts/static/store-search.mjs';

function deferred() {
  let resolve;
  let reject;
  const promise = new Promise((res, rej) => { resolve = res; reject = rej; });
  return { promise, resolve, reject };
}

test('search emits loading then success with normalized results', async () => {
  const states = [];
  const controller = createStoreSearchController({
    search: async () => ({ skills: [{ id: 'source/react', name: 'react' }] }),
    normalize: (payload) => payload.skills,
    onState: (state) => states.push(state),
  });

  await controller.run('react');

  assert.deepEqual(states.map((state) => state.status), ['loading', 'success']);
  assert.equal(states[0].query, 'react');
  assert.deepEqual(states[1].results, [{ id: 'source/react', name: 'react' }]);
});

test('empty and failed searches use distinct terminal states', async () => {
  const emptyStates = [];
  const empty = createStoreSearchController({
    search: async () => ({ skills: [] }),
    normalize: (payload) => payload.skills,
    onState: (state) => emptyStates.push(state),
  });
  await empty.run('nothing');
  assert.equal(emptyStates.at(-1).status, 'empty');

  const errorStates = [];
  const failed = createStoreSearchController({
    search: async () => { throw new Error('offline'); },
    normalize: () => [],
    onState: (state) => errorStates.push(state),
  });
  await failed.run('react');
  assert.equal(errorStates.at(-1).status, 'error');
  assert.equal(errorStates.at(-1).error.message, 'offline');
});

test('only the newest request may commit results', async () => {
  const first = deferred();
  const second = deferred();
  const requests = new Map([['first', first], ['second', second]]);
  const states = [];
  const controller = createStoreSearchController({
    search: (query) => requests.get(query).promise,
    normalize: (payload) => payload.skills,
    onState: (state) => states.push(state),
  });

  const firstRun = controller.run('first');
  const secondRun = controller.run('second');
  second.resolve({ skills: [{ id: 'new', name: 'new' }] });
  await secondRun;
  first.resolve({ skills: [{ id: 'old', name: 'old' }] });
  await firstRun;

  assert.equal(states.at(-1).query, 'second');
  assert.deepEqual(states.at(-1).results, [{ id: 'new', name: 'new' }]);
  assert.equal(states.filter((state) => state.status === 'success').length, 1);
});

test('an in-flight duplicate query reuses one request and clear invalidates pending work', async () => {
  const pending = deferred();
  let requestCount = 0;
  const states = [];
  const controller = createStoreSearchController({
    search: () => { requestCount += 1; return pending.promise; },
    normalize: (payload) => payload.skills,
    onState: (state) => states.push(state),
  });

  const first = controller.run('react');
  const duplicate = controller.run('react');
  assert.equal(requestCount, 1);
  assert.equal(first, duplicate);

  controller.clear();
  pending.resolve({ skills: [{ id: 'stale', name: 'stale' }] });
  await first;

  assert.equal(states.at(-1).status, 'idle');
  assert.deepEqual(states.at(-1).results, []);
});

test('only the same pending query disables another submit', () => {
  assert.equal(isDuplicatePendingSearch('loading', 'react', ' REACT '), true);
  assert.equal(isDuplicatePendingSearch('loading', 'react', 'vue'), false);
  assert.equal(isDuplicatePendingSearch('success', 'react', 'react'), false);
});
