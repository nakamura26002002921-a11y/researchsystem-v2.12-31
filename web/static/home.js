"use strict";

async function runSearch() {
  try {
    const params = new URLSearchParams({ q: $("search-input").value });
    if ($("search-type").value) params.set("type", $("search-type").value);
    const nodes = await api(`/api/search?${params}`);
    renderResults($("results"), nodes, openNode);
    hideMessage();
  } catch (error) {
    handleError(error);
  }
}
