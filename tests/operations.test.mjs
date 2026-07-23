import assert from 'node:assert/strict';
import test from 'node:test';

import {
  buildPreviewBody,
  displayPath,
  normalizeAgents,
  normalizeBackups,
  normalizeRemoteResults,
  normalizeSession,
  operationPresentation,
  riskPresentation,
  SKILL_NAME_PATTERN,
  updateStatusPresentation,
} from '../scripts/static/operations.mjs';
import { createApiClient } from '../scripts/static/api.mjs';

test('session and agent payloads are reduced to supported browser capabilities', () => {
  const session = normalizeSession({
    csrfToken: 'token-123',
    capabilities: { cliVersion: '1.5.9', install: true, publicSourcesOnly: true, extra: '<script>' },
  });
  const agents = normalizeAgents({ agents: [
    { id: 'codex', name: 'Codex', detected: true, available: true, default: true, globalRoot: '/secret/path' },
    { id: 'unknown', name: 'Unknown', detected: true, available: true },
    null,
  ] });

  assert.deepEqual(session, {
    csrfToken: 'token-123',
    capabilities: { cliVersion: '1.5.9', install: true, publicSourcesOnly: true },
  });
  assert.deepEqual(agents, [
    { id: 'codex', name: 'Codex', detected: true, available: true, default: true },
  ]);
});

test('remote discovery and backup payloads ignore malformed records', () => {
  const results = normalizeRemoteResults({ skills: [
    { id: 'owner/repo/demo', name: 'demo', source: 'owner/repo', installs: 12, url: 'https://skills.sh/owner/repo/demo', description: 'Demo skill' },
    { id: '', name: '<img>', source: 'owner/repo' },
  ] });
  const backups = normalizeBackups({ backups: [
    { id: '20260722-120000-abcd1234', action: 'update', createdAt: '2026-07-22T04:00:00Z', sizeBytes: 1234, entries: [{ original: '/private/value' }] },
    { id: '../escape', action: 'restore' },
  ] });

  assert.equal(results.length, 1);
  assert.equal(results[0].installs, 12);
  assert.equal(backups.length, 1);
  assert.deepEqual(backups[0], {
    id: '20260722-120000-abcd1234', action: 'update', createdAt: '2026-07-22T04:00:00Z', sizeBytes: 1234, entryCount: 1,
  });
});

test('preview requests only include fields used by the selected operation', () => {
  assert.deepEqual(buildPreviewBody('install', {
    source: 'owner/repo', skill: 'demo', agents: ['codex'], backupId: 'ignore', unexpected: 'ignore',
  }), { action: 'install', source: 'owner/repo', skill: 'demo', agents: ['codex'] });
  assert.deepEqual(buildPreviewBody('restore', { backupId: 'backup-1', skill: 'ignore' }), {
    action: 'restore', backupId: 'backup-1',
  });
  assert.throws(() => buildPreviewBody('destroy', {}), /不支持/);
});

test('the browser skill-name pattern escapes the hyphen for HTML pattern v-mode', () => {
  assert.equal(SKILL_NAME_PATTERN, '[A-Za-z0-9][A-Za-z0-9_.\\-]{0,99}');
});

test('preview paths hide the local account name without changing non-home paths', () => {
  assert.equal(displayPath('/Users/alice/.agents/skills/demo'), '~/.agents/skills/demo');
  assert.equal(displayPath('/home/alice/.codex/skills/demo'), '~/.codex/skills/demo');
  assert.equal(displayPath('/private/tmp/demo'), '/private/tmp/demo');
});

test('risk and operation presentations expose confirmation, blocked and terminal states', () => {
  assert.deepEqual(riskPresentation({ level: 'medium', findings: [{}] }), {
    level: 'medium', label: '需要确认', labelKey: 'risk.medium', tone: 'warning',
    blocked: false, requiresConfirmation: true, findingCount: 1,
  });
  assert.equal(riskPresentation({ level: 'high', findings: [] }).blocked, true);
  assert.equal(riskPresentation({ level: 'low' }).label, '低风险');

  const running = operationPresentation({ status: 'running', phase: 'backup', progress: 46, message: '正在备份' });
  const failed = operationPresentation({ status: 'failed', progress: 100, error: '失败' });
  assert.deepEqual(running, {
    status: 'running', label: '正在执行', labelKey: 'operation.running', progress: 46,
    message: '正在备份', terminal: false, success: false,
  });
  assert.equal(failed.terminal, true);
  assert.equal(failed.success, false);
  assert.equal(failed.message, '失败');
});

test('managed update states have concise labels for the installed list', () => {
  assert.deepEqual(updateStatusPresentation('available'), {
    status: 'available', label: '有更新', labelKey: 'update.available', tone: 'warning',
  });
  assert.equal(updateStatusPresentation('current').label, '已是最新');
  assert.equal(updateStatusPresentation('missing').tone, 'danger');
  assert.equal(updateStatusPresentation('unexpected').status, 'unknown');
});

test('API client sends the session token only to same-origin JSON mutations', async () => {
  const calls = [];
  const fetchFn = async (url, options = {}) => {
    calls.push({ url, options });
    if (url === '/api/session') return response({ csrfToken: 'csrf-token', capabilities: { install: true } });
    if (url === '/api/operations/preview') return response({ previewToken: 'preview-1' });
    if (url === '/api/operations/execute') return response({ operationId: 'op-1' }, 202);
    return response({});
  };
  const client = createApiClient(fetchFn);

  await client.session();
  await client.preview({ action: 'install', source: 'owner/repo', skill: 'demo', agents: ['codex'] });
  await client.execute('preview-1', true);

  assert.equal(calls[0].options.method, undefined);
  assert.equal(calls[1].options.method, 'POST');
  assert.equal(calls[1].options.headers['X-Skill-Help-CSRF'], 'csrf-token');
  assert.equal(calls[1].options.headers['Content-Type'], 'application/json');
  assert.deepEqual(JSON.parse(calls[2].options.body), { previewToken: 'preview-1', confirmedRisk: true });
});

test('API client preserves useful server errors and rejects an execute before session setup', async () => {
  const details = { reason: 'file_too_large', guide: { commands: [] } };
  const client = createApiClient(async () => response({
    error: 'operation_busy', message: '已有操作', details,
  }, 409));
  await assert.rejects(client.execute('preview'), /会话尚未就绪/);
  await assert.rejects(
    client.discover('demo'),
    (error) => error.status === 409
      && error.code === 'operation_busy'
      && error.message === '已有操作'
      && error.details === details,
  );
});

test('API client requests update comparison only when explicitly asked', async () => {
  const urls = [];
  const client = createApiClient(async (url) => { urls.push(url); return response({ skills: [] }); });

  await client.skills(false, false);
  await client.skills(true, true);

  assert.deepEqual(urls, ['/api/skills', '/api/skills?all=1&updates=1']);
});

test('API client encodes store home, list and detail requests as same-origin URLs', async () => {
  const urls = [];
  const client = createApiClient(async (url) => { urls.push(url); return response({}); });

  await client.storeHome();
  await client.storeList({ view: 'trending', limit: 6 });
  await client.storeList({ category: 'ai-workflows', limit: 12 });
  await client.storeDetail('owner/repo/skill name');

  assert.deepEqual(urls, [
    '/api/store/home',
    '/api/store/list?view=trending&limit=6',
    '/api/store/list?category=ai-workflows&limit=12',
    '/api/store/detail?id=owner%2Frepo%2Fskill%20name',
  ]);
});

function response(payload, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    async json() { return payload; },
  };
}
