import assert from 'node:assert/strict';
import test from 'node:test';

import { createLoadCoordinator, createPollingScheduler, createSignatureController, createToastController } from '../scripts/static/controllers.mjs';

function deferred() {
  let resolve;
  let reject;
  const promise = new Promise((res, rej) => { resolve = res; reject = rej; });
  return { promise, resolve, reject };
}

test('load coordinator commits only the latest scope response and ignores an older failure', async () => {
  const pending = new Map();
  const commits = [];
  const failures = [];
  const coordinator = createLoadCoordinator({
    request: (scope) => pending.get(scope).promise,
    onCommit: (skills, scope) => commits.push([scope, skills]),
    onInitialFailure: () => failures.push('initial'),
  });
  pending.set('common', deferred());
  pending.set('all', deferred());

  const common = coordinator.load('common');
  const all = coordinator.load('all');
  pending.get('common').reject(new Error('stale failure'));
  pending.get('all').resolve(['all-skill']);
  await Promise.all([common, all]);

  assert.deepEqual(commits, [['all', ['all-skill']]]);
  assert.deepEqual(failures, []);
});

test('a failed scope switch rolls back to the last committed scope while retaining its skills', async () => {
  const pending = new Map([['common', deferred()], ['all', deferred()]]);
  const commits = [];
  const rollbacks = [];
  const coordinator = createLoadCoordinator({
    request: (scope) => pending.get(scope).promise,
    onCommit: (skills, scope) => commits.push([scope, skills]),
    onScopeRollback: (scope) => rollbacks.push(scope),
  });

  const common = coordinator.load('common');
  pending.get('common').resolve(['common-skill']);
  await common;
  const all = coordinator.load('all');
  pending.get('all').reject(new Error('all unavailable'));
  await all;

  assert.deepEqual(commits, [['common', ['common-skill']]]);
  assert.deepEqual(rollbacks, ['common']);
});

test('signature controller commits a new signature only after its skill refresh succeeds', async () => {
  const signatures = ['new', 'new'];
  const committed = [];
  const refreshes = [false, true];
  const controller = createSignatureController({
    requestSignature: async () => signatures.shift(),
    refresh: async () => refreshes.shift(),
    onCommit: (signature) => committed.push(signature),
  });
  controller.setSignature('old');

  await controller.poll('all');
  assert.equal(controller.signature(), 'old');
  await controller.poll('all');
  assert.equal(controller.signature(), 'new');
  assert.deepEqual(committed, ['new']);
});

test('polling scheduler pauses while hidden, resumes on visibility, and never overlaps ticks', async () => {
  const timers = [];
  let hidden = true;
  const tick = deferred();
  let calls = 0;
  const scheduler = createPollingScheduler({
    run: () => { calls += 1; return tick.promise; },
    isHidden: () => hidden,
    setTimeoutFn: (callback) => { timers.push(callback); return callback; },
    clearTimeoutFn: () => {},
  });
  scheduler.start();
  assert.equal(timers.length, 0);
  hidden = false;
  scheduler.visibilityChanged();
  assert.equal(timers.length, 1);
  const scheduled = timers.shift();
  const running = scheduled();
  scheduler.visibilityChanged();
  assert.equal(calls, 1);
  assert.equal(timers.length, 0);
  tick.resolve();
  await running;
  assert.equal(timers.length, 1);
});

test('polling scheduler clears a pending timer when the document becomes hidden', () => {
  const cleared = [];
  const timers = [];
  let hidden = false;
  const scheduler = createPollingScheduler({
    run: async () => {},
    isHidden: () => hidden,
    setTimeoutFn: (callback) => { const timer = { callback }; timers.push(timer); return timer; },
    clearTimeoutFn: (timer) => cleared.push(timer),
  });

  scheduler.start();
  hidden = true;
  scheduler.visibilityChanged();

  assert.deepEqual(cleared, [timers[0]]);
});

test('a new toast cancels the prior dismissal timer', () => {
  const cleared = [];
  const scheduled = [];
  const visible = [];
  const toast = createToastController({
    show: (message) => visible.push(message),
    hide: () => visible.push('hidden'),
    setTimeoutFn: (callback) => { const timer = { callback }; scheduled.push(timer); return timer; },
    clearTimeoutFn: (timer) => cleared.push(timer),
  });

  toast.show('first');
  const firstTimer = scheduled[0];
  toast.show('second');

  assert.deepEqual(cleared, [firstTimer]);
  scheduled[1].callback();
  assert.deepEqual(visible, ['first', 'second', 'hidden']);
});
