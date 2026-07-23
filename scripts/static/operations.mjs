import { normalizeStoreSkill } from './store.mjs';

const AGENT_IDS = new Set(['codex', 'claude-code', 'cursor']);
const ACTION_FIELDS = Object.freeze({
  install: ['source', 'skill', 'agents'],
  update: ['skillId', 'agents'],
  updateAll: [],
  uninstall: ['skillId', 'agents'],
  restore: ['backupId'],
});
const BACKUP_ID = /^\d{8}-\d{6}-[a-f0-9]{8}$/;
export const SKILL_NAME_PATTERN = '[A-Za-z0-9][A-Za-z0-9_.\\-]{0,99}';

function object(value) {
  return value && typeof value === 'object' && !Array.isArray(value) ? value : {};
}

function text(value, limit = 500) {
  return typeof value === 'string' ? value.trim().slice(0, limit) : '';
}

function boolean(value) {
  return value === true;
}

export function displayPath(value) {
  return text(value, 1200).replace(/^\/(?:Users|home)\/[^/]+(?=\/)/, '~');
}

export function normalizeSession(payload) {
  const source = object(payload);
  const capabilities = object(source.capabilities);
  return {
    csrfToken: text(source.csrfToken, 512),
    capabilities: {
      cliVersion: text(capabilities.cliVersion, 40),
      install: boolean(capabilities.install),
      publicSourcesOnly: boolean(capabilities.publicSourcesOnly),
    },
  };
}

export function normalizeAgents(payload) {
  const agents = Array.isArray(object(payload).agents) ? payload.agents : [];
  return agents.flatMap((value) => {
    const agent = object(value);
    const id = text(agent.id, 40);
    if (!AGENT_IDS.has(id)) return [];
    return [{
      id,
      name: text(agent.name, 80) || id,
      detected: boolean(agent.detected),
      available: boolean(agent.available),
      default: boolean(agent.default),
    }];
  });
}

export function normalizeRemoteResults(payload) {
  const skills = Array.isArray(object(payload).skills) ? payload.skills : [];
  return skills.flatMap((value) => {
    const normalized = normalizeStoreSkill(value);
    return normalized ? [normalized] : [];
  });
}

export function normalizeBackups(payload) {
  const backups = Array.isArray(object(payload).backups) ? payload.backups : [];
  return backups.flatMap((value) => {
    const backup = object(value);
    const id = text(backup.id, 120);
    if (!BACKUP_ID.test(id)) return [];
    return [{
      id,
      action: text(backup.action, 40),
      createdAt: text(backup.createdAt, 80),
      sizeBytes: Number.isSafeInteger(backup.sizeBytes) && backup.sizeBytes >= 0 ? backup.sizeBytes : 0,
      entryCount: Number.isSafeInteger(backup.entryCount) && backup.entryCount >= 0
        ? backup.entryCount
        : Array.isArray(backup.entries) ? backup.entries.length : 0,
    }];
  });
}

export function buildPreviewBody(action, input = {}) {
  if (!Object.hasOwn(ACTION_FIELDS, action)) throw new Error('不支持的操作');
  const source = object(input);
  const body = { action };
  for (const field of ACTION_FIELDS[action]) {
    if (field === 'agents') {
      body.agents = Array.isArray(source.agents)
        ? source.agents.filter((agent) => AGENT_IDS.has(agent))
        : [];
    } else {
      body[field] = text(source[field], field === 'source' ? 800 : 300);
    }
  }
  return body;
}

export function riskPresentation(audit = {}) {
  const source = object(audit);
  const level = ['low', 'medium', 'high'].includes(source.level) ? source.level : 'low';
  const findings = Array.isArray(source.findings) ? source.findings : [];
  const values = {
    low: { label: '低风险', labelKey: 'risk.low', tone: 'success', blocked: false, requiresConfirmation: false },
    medium: { label: '需要确认', labelKey: 'risk.medium', tone: 'warning', blocked: false, requiresConfirmation: true },
    high: { label: '已阻止', labelKey: 'risk.high', tone: 'danger', blocked: true, requiresConfirmation: false },
  };
  const presentation = { level, ...values[level], findingCount: findings.length };
  if (level !== 'high' && source.requiresConfirmation === true) {
    presentation.label = '需要确认';
    presentation.labelKey = 'risk.medium';
    presentation.tone = 'warning';
    presentation.requiresConfirmation = true;
  }
  return presentation;
}

export function operationPresentation(operation = {}) {
  const source = object(operation);
  const status = ['queued', 'running', 'completed', 'failed'].includes(source.status) ? source.status : 'queued';
  const labels = { queued: '等待执行', running: '正在执行', completed: '已完成', failed: '执行失败' };
  const progress = Number.isFinite(source.progress) ? Math.max(0, Math.min(100, Math.round(source.progress))) : 0;
  return {
    status,
    label: labels[status],
    labelKey: `operation.${status}`,
    progress,
    message: text(source.message || source.error, 1000),
    terminal: status === 'completed' || status === 'failed',
    success: status === 'completed',
  };
}

export function updateStatusPresentation(value) {
  const states = {
    available: { label: '有更新', labelKey: 'update.available', tone: 'warning' },
    current: { label: '已是最新', labelKey: 'update.current', tone: 'success' },
    missing: { label: '上游已移除', labelKey: 'update.missing', tone: 'danger' },
    unmanaged: { label: '手动管理', labelKey: 'update.unmanaged', tone: 'neutral' },
    unknown: { label: '未检查', labelKey: 'update.unknown', tone: 'neutral' },
  };
  const status = Object.hasOwn(states, value) ? value : 'unknown';
  return { status, ...states[status] };
}
