function emptyState(status = 'idle', query = '') {
  return { status, query, results: [], error: null };
}

function queryKey(value) {
  return String(value ?? '').trim().toLocaleLowerCase();
}

export function isDuplicatePendingSearch(status, activeQuery, candidateQuery) {
  return status === 'loading'
    && queryKey(activeQuery) === queryKey(candidateQuery);
}

export function createStoreSearchController({ search, normalize, onState }) {
  let sequence = 0;
  let active = null;

  function emit(state) {
    onState({
      status: state.status,
      query: state.query,
      results: Array.isArray(state.results) ? state.results : [],
      error: state.error instanceof Error ? state.error : null,
    });
  }

  function clear() {
    sequence += 1;
    active = null;
    emit(emptyState());
  }

  function run(value) {
    const query = String(value ?? '').trim();
    const key = queryKey(query);
    if (active?.key === key) return active.promise;

    const requestId = sequence + 1;
    sequence = requestId;
    emit(emptyState('loading', query));

    const promise = (async () => {
      try {
        const payload = await search(query);
        if (requestId !== sequence) return;
        const results = normalize(payload);
        active = null;
        emit({
          status: results.length ? 'success' : 'empty',
          query,
          results,
          error: null,
        });
      } catch (error) {
        if (requestId !== sequence) return;
        active = null;
        emit({
          status: 'error',
          query,
          results: [],
          error: error instanceof Error ? error : new Error(String(error)),
        });
      }
    })();

    active = { query, key, promise };
    return promise;
  }

  return { clear, run };
}
