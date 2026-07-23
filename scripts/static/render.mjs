function appendText(document, parent, tagName, value) {
  const element = document.createElement(tagName);
  element.textContent = typeof value === 'string' ? value : '';
  parent.append(element);
  return element;
}

export function renderSkillCard(document, skill = {}) {
  const safeSkill = skill && typeof skill === 'object' && !Array.isArray(skill) ? skill : {};
  const card = document.createElement('article');
  appendText(document, card, 'h2', safeSkill.name);
  appendText(document, card, 'p', safeSkill.summaryZh);
  appendText(document, card, 'p', safeSkill.description);
  appendText(document, card, 'p', safeSkill.root);

  if (Array.isArray(safeSkill.tags)) {
    const tags = document.createElement('ul');
    for (const tag of safeSkill.tags) appendText(document, tags, 'li', tag);
    card.append(tags);
  }

  return card;
}
