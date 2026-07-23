export const CATEGORIES = Object.freeze([
  '开发与代码', '架构与运维', '数据与 AI', '飞书办公', '内容与设计', '工作流与系统',
]);

function record(value) {
  return value && typeof value === 'object' && !Array.isArray(value) ? value : {};
}

function validTime(value) {
  const timestamp = typeof value === 'string' ? Date.parse(value) : Number.NaN;
  return Number.isFinite(timestamp) ? timestamp : Number.NEGATIVE_INFINITY;
}

function rankByUse(left, right) {
  return validTime(right.lastUsedAt) - validTime(left.lastUsedAt)
    || Number(right.favorite) - Number(left.favorite)
    || String(left.name ?? '').localeCompare(String(right.name ?? ''), 'zh-CN');
}

export function joinUserState(skills, state) {
  const stateSkills = record(record(state).skills);
  return Array.isArray(skills) ? skills.filter((skill) => record(skill).id).map((skill) => {
    const saved = record(stateSkills[skill.id]);
    return {
      ...skill,
      useCount: Number.isSafeInteger(saved.useCount) && saved.useCount > 0 ? saved.useCount : 0,
      lastUsedAt: typeof saved.lastUsedAt === 'string' ? saved.lastUsedAt : null,
      favorite: saved.favorite === true,
      known: saved.known === true,
      note: typeof saved.note === 'string' ? saved.note : '',
    };
  }) : [];
}

export function recentSkills(skills, limit = 4) {
  return (Array.isArray(skills) ? skills : [])
    .filter((skill) => validTime(skill?.lastUsedAt) > Number.NEGATIVE_INFINITY)
    .sort(rankByUse)
    .slice(0, limit);
}

export function favoriteSkills(skills, limit = 4) {
  return (Array.isArray(skills) ? skills : [])
    .filter((skill) => skill?.favorite)
    .sort(rankByUse)
    .slice(0, limit);
}

function hash(text) {
  let value = 2166136261;
  for (const char of text) value = Math.imul(value ^ char.codePointAt(0), 16777619);
  return value >>> 0;
}

export function dailySkill(skills, day = new Date().toISOString().slice(0, 10)) {
  const all = Array.isArray(skills) ? skills.filter((skill) => skill?.id) : [];
  const candidates = all.filter((skill) => !skill.known);
  const pool = candidates.length ? candidates : all;
  return pool.length ? pool[hash(String(day)) % pool.length] : null;
}

export function categoryCounts(skills) {
  const counts = Object.fromEntries(CATEGORIES.map((category) => [category, 0]));
  for (const skill of Array.isArray(skills) ? skills : []) {
    if (Object.hasOwn(counts, skill?.category)) counts[skill.category] += 1;
  }
  return counts;
}

export function skillsForCategory(skills, category) {
  if (!CATEGORIES.includes(category)) return [];
  return (Array.isArray(skills) ? skills : [])
    .filter((skill) => skill?.category === category)
    .sort((left, right) => String(left.name ?? '').localeCompare(String(right.name ?? ''), 'zh-CN'));
}

export function relatedSkills(skill, skills, limit = 4) {
  if (!skill || !Array.isArray(skills)) return [];
  const references = new Set(Array.isArray(skill.related) ? skill.related.filter((item) => typeof item === 'string') : []);
  return skills.filter((candidate) => candidate?.id !== skill.id && (references.has(candidate.id) || references.has(candidate.name))).slice(0, limit);
}

export function homeCollections(skills, day) {
  const all = Array.isArray(skills) ? skills : [];
  const daily = dailySkill(all, day);
  return {
    recent: recentSkills(all, 4),
    favorites: favoriteSkills(all, 4),
    daily: daily ? [daily] : [],
    categories: CATEGORIES.map((category) => ({ category, skills: skillsForCategory(all, category) })),
  };
}
