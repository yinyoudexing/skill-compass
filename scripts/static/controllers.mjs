export function createLoadCoordinator({ request, onCommit = () => {}, onInitialFailure = () => {}, onRetainedFailure = () => {}, onScopeRollback = () => {} }) {
  let latestToken = 0;
  let hasCommitted = false;
  let committedScope = null;
  return {
    async load(scope) {
      const token = ++latestToken;
      try {
        const skills = await request(scope);
        if (token !== latestToken) return false;
        hasCommitted = true;
        committedScope = scope;
        onCommit(skills, scope);
        return true;
      } catch {
        if (token === latestToken && !hasCommitted) onInitialFailure(scope);
        else if (token === latestToken && scope !== committedScope) onScopeRollback(committedScope, scope);
        else if (token === latestToken) onRetainedFailure(scope);
        return false;
      }
    },
  };
}

export function createSignatureController({ requestSignature, refresh, onCommit = () => {} }) {
  let currentSignature = '';
  return {
    setSignature(signature) { currentSignature = typeof signature === 'string' ? signature : ''; },
    signature() { return currentSignature; },
    async poll(scope) {
      try {
        const nextSignature = await requestSignature(scope);
        if (typeof nextSignature !== 'string' || nextSignature === currentSignature) return false;
        if (!await refresh(scope)) return false;
        currentSignature = nextSignature;
        onCommit(nextSignature);
        return true;
      } catch {
        return false;
      }
    },
  };
}

export function createPollingScheduler({ run, isHidden, setTimeoutFn, clearTimeoutFn, delay = 3000 }) {
  let timer = null;
  let inFlight = false;
  let active = false;
  const schedule = () => {
    if (!active || inFlight || timer !== null || isHidden()) return;
    timer = setTimeoutFn(() => {
      timer = null;
      return tick();
    }, delay);
  };
  const tick = async () => {
    if (!active || inFlight || isHidden()) return;
    inFlight = true;
    try { await run(); } finally { inFlight = false; schedule(); }
  };
  return {
    start() { active = true; schedule(); },
    stop() { active = false; if (timer !== null) clearTimeoutFn(timer); timer = null; },
    visibilityChanged() {
      if (isHidden()) {
        if (timer !== null) clearTimeoutFn(timer);
        timer = null;
        return;
      }
      schedule();
    },
    inFlight() { return inFlight; },
  };
}

export function createToastController({ show, hide, setTimeoutFn, clearTimeoutFn, delay = 2600 }) {
  let timer = null;
  return {
    show(message) {
      if (timer !== null) clearTimeoutFn(timer);
      show(message);
      timer = setTimeoutFn(() => { timer = null; hide(); }, delay);
    },
  };
}
