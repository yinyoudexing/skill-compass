function apiError(payload, status) {
  const error = new Error(typeof payload?.message === 'string' && payload.message ? payload.message : `请求失败（${status}）`);
  error.status = status;
  error.code = typeof payload?.error === 'string' ? payload.error : 'request_failed';
  error.details = payload?.details && typeof payload.details === 'object' && !Array.isArray(payload.details)
    ? payload.details
    : null;
  return error;
}

export function createApiClient(fetchFn = globalThis.fetch) {
  let csrfToken = '';

  async function request(path, options = {}) {
    const response = await fetchFn(path, { cache: 'no-store', ...options });
    let payload;
    try {
      payload = await response.json();
    } catch {
      payload = {};
    }
    if (!response.ok) throw apiError(payload, response.status);
    return payload;
  }

  async function mutate(path, body) {
    if (!csrfToken) throw new Error('会话尚未就绪，请刷新页面');
    return request(path, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Skill-Help-CSRF': csrfToken,
      },
      body: JSON.stringify(body),
    });
  }

  return {
    async session() {
      const payload = await request('/api/session');
      csrfToken = typeof payload?.csrfToken === 'string' ? payload.csrfToken : '';
      return payload;
    },
    skills(all = false, updates = false) {
      const params = [];
      if (all) params.push('all=1');
      if (updates) params.push('updates=1');
      return request(`/api/skills${params.length ? `?${params.join('&')}` : ''}`);
    },
    signature(all = false) { return request(`/api/signature${all ? '?all=1' : ''}`); },
    agents() { return request('/api/agents'); },
    backups() { return request('/api/backups'); },
    discover(query, limit = 12) {
      return request(`/api/discover?q=${encodeURIComponent(String(query ?? ''))}&limit=${encodeURIComponent(String(limit))}`);
    },
    storeHome() { return request('/api/store/home'); },
    storeList({ view = '', category = '', limit = 12 } = {}) {
      const params = [];
      if (view) params.push(`view=${encodeURIComponent(String(view))}`);
      if (category) params.push(`category=${encodeURIComponent(String(category))}`);
      params.push(`limit=${encodeURIComponent(String(limit))}`);
      return request(`/api/store/list?${params.join('&')}`);
    },
    storeDetail(skillId) { return request(`/api/store/detail?id=${encodeURIComponent(String(skillId ?? ''))}`); },
    preview(body) { return mutate('/api/operations/preview', body); },
    execute(previewToken, confirmedRisk = false) {
      return mutate('/api/operations/execute', { previewToken, confirmedRisk: confirmedRisk === true });
    },
    operation(operationId) { return request(`/api/operations/${encodeURIComponent(String(operationId ?? ''))}`); },
  };
}
