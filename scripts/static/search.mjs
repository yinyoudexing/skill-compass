function normalize(value) {
  return typeof value === 'string'
    ? value.normalize('NFKC').trim().toLocaleLowerCase('zh-CN')
    : '';
}

function termsFor(query) {
  const seen = new Set();
  const add = (terms, term, item = term) => {
    if (term && !seen.has(term)) {
      seen.add(term);
      terms.push(item);
    }
  };
  const normalized = normalize(query);
  const words = [];
  const bigrams = [];
  for (const word of normalized.split(/\s+/)) {
    if (word && !seen.has(word)) {
      seen.add(word);
      words.push(word);
    }
  }
  for (const sequence of normalized.match(/[\u3400-\u9fff\uf900-\ufaff]{2,}/gu) ?? []) {
    for (let index = 0; index < sequence.length - 1; index += 1) {
      add(bigrams, sequence.slice(index, index + 2), { source: sequence, term: sequence.slice(index, index + 2) });
    }
  }
  return { bigrams, words };
}

function strings(value) {
  return Array.isArray(value) ? value.filter((item) => typeof item === 'string') : [];
}

function contains(values, term) {
  return values.some((value) => normalize(value).includes(term));
}

function exact(values, query) {
  return values.some((value) => normalize(value) === query);
}

export function scoreSkill(skill, query) {
  const normalizedQuery = normalize(query);
  if (!normalizedQuery || !skill || typeof skill !== 'object') {
    return { score: 0, matchReasons: [], matchReasonCodes: [] };
  }

  const aliases = strings(skill.aliases);
  const useCases = strings(skill.useCases);
  const examples = strings(skill.examples);

  if (normalize(skill.name) === normalizedQuery) {
    return { score: 100, matchReasons: ['精确匹配名称'], matchReasonCodes: [{ key: 'search.reason.exactName', values: {} }] };
  }
  if (exact(aliases, normalizedQuery)) {
    return { score: 100, matchReasons: ['精确匹配别名'], matchReasonCodes: [{ key: 'search.reason.exactAlias', values: {} }] };
  }
  if (exact(useCases, normalizedQuery)) {
    return { score: 60, matchReasons: ['完整匹配使用场景'], matchReasonCodes: [{ key: 'search.reason.exactUseCase', values: {} }] };
  }
  if (exact(examples, normalizedQuery)) {
    return { score: 60, matchReasons: ['完整匹配示例'], matchReasonCodes: [{ key: 'search.reason.exactExample', values: {} }] };
  }

  const { bigrams, words } = termsFor(query);
  const mediumFields = [...aliases, ...useCases, ...examples];
  const lightFields = [skill.summaryZh, skill.category, ...strings(skill.tags)];
  const lowFields = [skill.description, skill.path];
  let score = 0;
  const matchReasons = [];
  const matchReasonCodes = [];
  const matchedTerms = new Set();

  const matchTerm = (term) => {
    if (contains(mediumFields, term)) {
      return { score: 20, reason: `关键词“${term}”匹配别名、场景或示例`, reasonCode: { key: 'search.reason.mediumKeyword', values: { term } } };
    } else if (contains(lightFields, term)) {
      return { score: 10, reason: `关键词“${term}”匹配摘要、标签或分类`, reasonCode: { key: 'search.reason.lightKeyword', values: { term } } };
    } else if (contains(lowFields, term)) {
      return { score: 2, reason: `关键词“${term}”匹配描述或路径`, reasonCode: { key: 'search.reason.lowKeyword', values: { term } } };
    }
    return { score: 0, reason: '', reasonCode: null };
  };

  const applyMatch = (term, match) => {
    if (!match.score) return;
    score += match.score;
    matchedTerms.add(term);
    matchReasons.push(match.reason);
    matchReasonCodes.push(match.reasonCode);
  };

  const bigramsBySource = new Map();
  for (const bigram of bigrams) {
    const group = bigramsBySource.get(bigram.source) ?? [];
    group.push(bigram);
    bigramsBySource.set(bigram.source, group);
  }

  for (const term of words) {
    const fullMatch = matchTerm(term);
    const relatedBigrams = bigramsBySource.get(term);
    if (!relatedBigrams) {
      applyMatch(term, fullMatch);
      continue;
    }

    const bigramMatches = relatedBigrams.map(({ term: bigram }) => ({ term: bigram, match: matchTerm(bigram) }));
    const bigramScore = bigramMatches.reduce((total, { match }) => total + match.score, 0);
    if (fullMatch.score >= 20 || fullMatch.score >= bigramScore) {
      applyMatch(term, fullMatch);
    } else {
      for (const { term: bigram, match } of bigramMatches) applyMatch(bigram, match);
    }
    bigramsBySource.delete(term);
  }
  for (const remainingBigrams of bigramsBySource.values()) {
    for (const { term } of remainingBigrams) applyMatch(term, matchTerm(term));
  }

  if (words.length >= 2 && words.every((word) => matchedTerms.has(word))) {
    score += 20;
    matchReasons.push('全部关键词均匹配');
    matchReasonCodes.push({ key: 'search.reason.allKeywords', values: {} });
  }

  return { score, matchReasons, matchReasonCodes };
}

function lastUsedTime(skill) {
  const value = skill?.lastUsedAt;
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{3})?Z$/.test(value)) {
    return Number.NEGATIVE_INFINITY;
  }
  const timestamp = Date.parse(value);
  const canonical = Number.isFinite(timestamp) ? new Date(timestamp).toISOString() : '';
  return value === canonical || value === canonical.replace('.000Z', 'Z')
    ? timestamp
    : Number.NEGATIVE_INFINITY;
}

export function searchSkills(skills, query) {
  if (!normalize(query) || !Array.isArray(skills)) return [];

  return skills
    .map((skill) => ({ skill, ...scoreSkill(skill, query) }))
    .filter((result) => result.score > 0)
    .sort((left, right) => (
      right.score - left.score
      || lastUsedTime(right.skill) - lastUsedTime(left.skill)
      || String(left.skill?.name ?? '').localeCompare(String(right.skill?.name ?? ''), 'zh-CN')
      || String(left.skill?.id ?? '').localeCompare(String(right.skill?.id ?? ''), 'zh-CN')
      || String(left.skill?.path ?? '').localeCompare(String(right.skill?.path ?? ''), 'zh-CN')
    ))
    .slice(0, 5);
}
