const REASONS = new Set([
  'file_too_large',
  'total_too_large',
  'archive_too_large',
  'custom_setup_required',
  'manual_install_required',
]);
const RISKS = new Set(['low', 'medium', 'high']);
const STATUSES = new Set(['upstream_unverified', 'unavailable']);

function object(value) {
  return value && typeof value === 'object' && !Array.isArray(value) ? value : {};
}

function text(value, limit = 500) {
  return typeof value === 'string' ? value.trim().slice(0, limit) : '';
}

function integer(value) {
  return Number.isSafeInteger(value) && value >= 0 ? value : null;
}

function githubUrl(value) {
  const raw = text(value, 1_500);
  if (!raw) return '';
  try {
    const url = new URL(raw);
    return url.protocol === 'https:' && url.hostname === 'github.com' && !url.username && !url.password
      ? url.href
      : '';
  } catch {
    return '';
  }
}

function normalizeFindings(value) {
  if (!Array.isArray(value)) return [];
  return value.slice(0, 10).flatMap((entry) => {
    const finding = object(entry);
    const severity = RISKS.has(finding.severity) ? finding.severity : 'high';
    const rule = text(finding.rule, 80);
    const message = text(finding.message, 300);
    return rule || message ? [{ severity, rule, message }] : [];
  });
}

function normalizeCommands(value) {
  if (!Array.isArray(value)) return [];
  return value.slice(0, 12).flatMap((entry) => {
    const command = object(entry);
    const source = text(command.command, 1_000);
    if (!source) return [];
    const risk = RISKS.has(command.risk) ? command.risk : 'high';
    return [{
      command: source,
      risk,
      findings: normalizeFindings(command.findings),
      copyAllowed: risk !== 'high' && command.copyAllowed === true,
    }];
  });
}

function normalizeNumbers(value, keys) {
  const source = object(value);
  const normalized = {};
  for (const key of keys) {
    const number = integer(source[key]);
    if (number !== null) normalized[key] = number;
  }
  return normalized;
}

export function normalizeManualInstallDetails(value) {
  const source = object(value);
  const observed = normalizeNumbers(source.observed, ['bytes', 'fileCount', 'setupCommandCount']);
  const observedFile = text(object(source.observed).file, 500);
  if (observedFile) observed.file = observedFile;
  const limits = normalizeNumbers(source.limits, ['archiveBytes', 'fileBytes', 'totalBytes']);
  const guide = object(source.guide);
  const requirements = Array.isArray(guide.requirements)
    ? guide.requirements.slice(0, 8).flatMap((item) => {
      const normalized = text(item, 240);
      return normalized ? [normalized] : [];
    })
    : [];
  const commit = text(source.commit, 64);
  return {
    reason: REASONS.has(source.reason) ? source.reason : 'manual_install_required',
    source: text(source.source, 300),
    skill: text(source.skill, 100),
    commit: /^[0-9a-f]{40}$/i.test(commit) ? commit.toLowerCase() : '',
    observed,
    limits,
    guide: {
      sourceUrl: githubUrl(guide.sourceUrl),
      readmeUrl: githubUrl(guide.readmeUrl),
      status: STATUSES.has(guide.status) ? guide.status : 'unavailable',
      requirements,
      commands: normalizeCommands(guide.commands),
      truncated: guide.truncated === true,
    },
  };
}

export function manualReasonPresentation(value) {
  const reason = REASONS.has(value) ? value : 'manual_install_required';
  const states = {
    file_too_large: {
      titleKey: 'manual.reason.file.title',
      copyKey: 'manual.reason.file.copy',
      tone: 'warning',
    },
    total_too_large: {
      titleKey: 'manual.reason.total.title',
      copyKey: 'manual.reason.total.copy',
      tone: 'warning',
    },
    archive_too_large: {
      titleKey: 'manual.reason.archive.title',
      copyKey: 'manual.reason.archive.copy',
      tone: 'warning',
    },
    custom_setup_required: {
      titleKey: 'manual.reason.setup.title',
      copyKey: 'manual.reason.setup.copy',
      tone: 'info',
    },
    manual_install_required: {
      titleKey: 'manual.reason.generic.title',
      copyKey: 'manual.reason.generic.copy',
      tone: 'warning',
    },
  };
  return { reason, ...states[reason] };
}
