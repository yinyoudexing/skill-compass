function safeText(value) {
  return typeof value === 'string' ? value : '';
}

export function element(document, tagName, { className = '', text = '', attributes = {} } = {}) {
  const node = document.createElement(tagName);
  if (className) node.className = className;
  if (text) node.textContent = safeText(text);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, String(value));
  return node;
}

export function createButton(document, label, { className = '', type = 'button', onClick = null } = {}) {
  const button = element(document, 'button', {
    className,
    text: safeText(label),
    attributes: { type: type === 'submit' ? 'submit' : 'button' },
  });
  if (typeof onClick === 'function') button.addEventListener('click', onClick);
  return button;
}

export function renderSkillButton(document, skill = {}, onOpen = () => {}) {
  const button = element(document, 'button', { className: 'skill-button', attributes: { type: 'button', 'data-skill-id': safeText(skill.id) } });
  const title = element(document, 'strong', { text: safeText(skill.name) });
  const summary = element(document, 'span', { text: safeText(skill.summaryZh || skill.description) });
  button.append(title, summary);
  button.addEventListener('click', () => onOpen(skill));
  return button;
}

export function nextSearchIndex(currentIndex, length, key) {
  if (!Number.isInteger(length) || length < 1) return -1;
  if (currentIndex < 0) return key === 'ArrowUp' ? length - 1 : 0;
  return (currentIndex + (key === 'ArrowUp' ? length - 1 : 1)) % length;
}

export function createDetailFocusState({ resolveTarget = () => null, fallbackTarget = null } = {}) {
  let restoreSkillId = null;
  let restoreTarget = fallbackTarget;
  return {
    open(trigger, { preserveRestoreTarget = false } = {}) {
      if (preserveRestoreTarget) return;
      restoreSkillId = typeof trigger?.skillId === 'string' ? trigger.skillId : null;
      restoreTarget = trigger?.fallback ?? (trigger && typeof trigger.focus === 'function' ? trigger : fallbackTarget);
    },
    close() {
      const fallback = typeof fallbackTarget === 'function' ? fallbackTarget() : fallbackTarget;
      const resolved = restoreSkillId ? resolveTarget(restoreSkillId) : null;
      const original = restoreTarget?.isConnected === false ? null : restoreTarget;
      const target = resolved ?? original ?? fallback;
      restoreSkillId = null;
      restoreTarget = null;
      if (target && typeof target.focus === 'function') target.focus();
    },
  };
}

export function renderSearchResults(document, container, results, onOpen = () => {}) {
  if (typeof container.replaceChildren === 'function') {
    container.replaceChildren();
  } else if (Array.isArray(container.children)) {
    container.children.length = 0;
  }
  if (!Array.isArray(results) || results.length === 0) {
    container.append(element(document, 'p', { className: 'empty', text: '没有找到匹配的 Skill，换个词试试。' }));
    return;
  }
  for (const result of results) {
    const item = element(document, 'div', { className: 'search-result' });
    const button = renderSkillButton(document, result?.skill, onOpen);
    const reasons = Array.isArray(result?.matchReasons) ? result.matchReasons : [];
    const reason = element(document, 'p', { className: 'match-reasons', text: reasons.join(' · ') });
    item.append(button, reason);
    container.append(item);
  }
}

export function renderStoreSearchLoading(document, {
  title = '正在联网搜索',
  copy = '正在查询公共 Skill 目录…',
  rows = 5,
} = {}) {
  const root = element(document, 'section', {
    className: 'store-search-loading',
    attributes: { role: 'status', 'aria-live': 'polite', 'aria-busy': 'true' },
  });
  const heading = element(document, 'div', { className: 'store-search-loading-copy' });
  const loadingText = element(document, 'span', { className: 'store-search-loading-text' });
  heading.append(
    element(document, 'span', { className: 'inline-loader', attributes: { 'aria-hidden': 'true' } }),
    loadingText,
  );
  loadingText.append(
    element(document, 'strong', { text: title }),
    element(document, 'small', { text: copy }),
  );

  const skeleton = element(document, 'div', { className: 'store-search-skeleton', attributes: { 'aria-hidden': 'true' } });
  const count = Number.isInteger(rows) ? Math.max(1, Math.min(rows, 8)) : 5;
  for (let index = 0; index < count; index += 1) {
    const row = element(document, 'div', { className: 'search-skeleton-row' });
    row.append(
      element(document, 'span', { className: 'skeleton-icon' }),
      element(document, 'span', { className: 'skeleton-copy' }),
      element(document, 'span', { className: 'skeleton-meta' }),
    );
    skeleton.append(row);
  }
  root.append(heading, skeleton);
  return root;
}
