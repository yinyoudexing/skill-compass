export const STORAGE_KEY = 'skill-compass:user-state:v1';
export const LEGACY_STORAGE_KEY = 'skill-help:user-state:v1';
export const MAX_SKILLS = 300;
export const MAX_ID_LENGTH = 256;
export const MAX_NOTE_LENGTH = 2000;
export const MAX_STATE_BYTES = 750000;

const EMPTY_STATE = Object.freeze({ version: 1, skills: Object.freeze({}) });
const UTC_ISO_PATTERN = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{3})?Z$/;

function emptySkillState() {
  return { useCount: 0, lastUsedAt: null, favorite: false, known: false, note: '' };
}

function normalizedDate(value) {
  if (typeof value !== 'string' || !UTC_ISO_PATTERN.test(value)) return null;
  const timestamp = Date.parse(value);
  if (!Number.isFinite(timestamp)) return null;
  const canonical = new Date(timestamp).toISOString();
  return value === canonical || value === canonical.replace('.000Z', 'Z') ? value : null;
}

function normalizedUseCount(value) {
  if (typeof value !== 'number' || !Number.isFinite(value) || value < 0 || !Number.isInteger(value)) {
    return 0;
  }
  return Math.min(value, Number.MAX_SAFE_INTEGER);
}

function normalizeSkill(value) {
  const source = value && typeof value === 'object' && !Array.isArray(value) ? value : {};
  return {
    useCount: normalizedUseCount(source.useCount),
    lastUsedAt: normalizedDate(source.lastUsedAt),
    favorite: source.favorite === true,
    known: source.known === true,
    note: typeof source.note === 'string' ? source.note.slice(0, MAX_NOTE_LENGTH) : '',
  };
}

function isValidSkillId(id) {
  return typeof id === 'string' && id.length > 0 && id.length <= MAX_ID_LENGTH;
}

function priorityOrder(left, right) {
  const leftParsedTime = Date.parse(left.skill.lastUsedAt);
  const rightParsedTime = Date.parse(right.skill.lastUsedAt);
  const leftTime = Number.isFinite(leftParsedTime) ? leftParsedTime : Number.NEGATIVE_INFINITY;
  const rightTime = Number.isFinite(rightParsedTime) ? rightParsedTime : Number.NEGATIVE_INFINITY;
  return rightTime - leftTime
    || Number(right.skill.favorite) - Number(left.skill.favorite)
    || left.id.localeCompare(right.id, 'zh-CN');
}

function stateFromEntries(entries) {
  const skills = {};
  for (const { id, skill } of entries) {
    Object.defineProperty(skills, id, {
      value: skill,
      enumerable: true,
      writable: true,
      configurable: true,
    });
  }
  return { version: 1, skills };
}

function serializedSize(state) {
  return new TextEncoder().encode(JSON.stringify(state)).length;
}

function normalizeState(value) {
  const source = value && typeof value === 'object' && !Array.isArray(value) ? value : {};
  const rawSkills = source.skills && typeof source.skills === 'object' && !Array.isArray(source.skills)
    ? source.skills
    : {};
  const entries = Object.entries(rawSkills)
    .filter(([id]) => isValidSkillId(id))
    .map(([id, skill]) => ({ id, skill: normalizeSkill(skill) }))
    .sort(priorityOrder)
    .slice(0, MAX_SKILLS);

  while (entries.length > 0 && serializedSize(stateFromEntries(entries)) > MAX_STATE_BYTES) {
    entries.pop();
  }
  return stateFromEntries(entries);
}

function updateSkill(state, id, transform) {
  const normalized = normalizeState(state);
  const validId = isValidSkillId(id) ? id : null;
  if (!validId) return normalized;
  const previous = Object.hasOwn(normalized.skills, validId)
    ? normalized.skills[validId]
    : emptySkillState();
  return normalizeState({
    version: 1,
    skills: {
      ...normalized.skills,
      [validId]: transform(previous),
    },
  });
}

export function createMemoryStorage() {
  const values = new Map();
  return {
    getItem(key) { return values.has(key) ? values.get(key) : null; },
    setItem(key, value) { values.set(key, String(value)); },
    removeItem(key) { values.delete(key); },
  };
}

export function loadUserState(storage) {
  try {
    const saved = storage?.getItem?.(STORAGE_KEY);
    if (saved !== null && saved !== undefined) return normalizeState(JSON.parse(saved));
    const legacy = storage?.getItem?.(LEGACY_STORAGE_KEY);
    if (legacy === null || legacy === undefined) return normalizeState(EMPTY_STATE);
    const migrated = normalizeState(JSON.parse(legacy));
    try {
      storage?.setItem?.(STORAGE_KEY, JSON.stringify(migrated));
    } catch {
      // Migration is best-effort; the in-memory state remains usable.
    }
    return migrated;
  } catch {
    return normalizeState(EMPTY_STATE);
  }
}

export function saveUserState(storage, state) {
  const normalized = normalizeState(state);
  try {
    storage?.setItem?.(STORAGE_KEY, JSON.stringify(normalized));
  } catch {
    // Persistent storage is optional; an unavailable browser storage must not break the page.
  }
  return normalized;
}

export function markUsed(state, id, usedAt = new Date().toISOString()) {
  return updateSkill(state, id, (skill) => ({
    ...skill,
    useCount: Math.min(skill.useCount + 1, Number.MAX_SAFE_INTEGER),
    lastUsedAt: normalizedDate(usedAt),
  }));
}

export function toggleFavorite(state, id) {
  return updateSkill(state, id, (skill) => ({ ...skill, favorite: !skill.favorite }));
}

export function toggleKnown(state, id) {
  return updateSkill(state, id, (skill) => ({ ...skill, known: !skill.known }));
}

export function updateNote(state, id, note) {
  return updateSkill(state, id, (skill) => ({ ...skill, note: typeof note === 'string' ? note : '' }));
}
