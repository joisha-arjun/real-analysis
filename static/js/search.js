(() => {
  'use strict';

  const form = document.querySelector('.search-form');
  const input = document.querySelector('#search-input');
  const results = document.querySelector('#search-results');
  const status = document.querySelector('#search-status');

  if (!form || !input || !results || !status) return;

  const params = new URLSearchParams(window.location.search);
  const initialQuery = params.get('q') || '';
  input.value = initialQuery;

  function render(query) {
    results.replaceChildren();
    if (!query.trim()) {
      status.textContent = 'Enter a word or phrase to search.';
      return;
    }
    if (!window.elasticlunr || !window.searchIndex) {
      status.textContent = 'The search index could not be loaded.';
      return;
    }

    const index = elasticlunr.Index.load(window.searchIndex);
    const matches = index.search(query, {
      fields: {title: {boost: 3}, body: {boost: 1}},
      expand: true,
      bool: 'OR'
    }).slice(0, 40);

    status.textContent = `${matches.length} result${matches.length === 1 ? '' : 's'} for “${query}”.`;
    for (const match of matches) {
      const indexedDocument = window.searchIndex.documentStore.docs[match.ref];
      const item = document.createElement('li');
      const link = document.createElement('a');
      link.href = match.ref;
      link.textContent = indexedDocument?.title || match.ref;
      item.append(link);
      results.append(item);
    }
  }

  form.addEventListener('submit', (event) => {
    event.preventDefault();
    const query = input.value.trim();
    const url = new URL(window.location.href);
    if (query) url.searchParams.set('q', query);
    else url.searchParams.delete('q');
    window.history.replaceState({}, '', url);
    render(query);
  });

  render(initialQuery);
})();
