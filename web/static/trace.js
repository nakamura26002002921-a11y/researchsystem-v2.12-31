"use strict";

function openTrace(id) {
  state.traceRoot = id;
  showView("trace-view");
  loadTrace();
}

async function loadTrace() {
  try {
    const params = new URLSearchParams({
      direction: $("trace-direction").value,
      depth: $("trace-depth").value || "4",
    });
    const data = await api(`/api/nodes/${encodeURIComponent(state.traceRoot)}/trace?${params}`);
    renderTraceTree($("trace-tree"), data.nodes, openNode);
  } catch (error) {
    handleError(error);
  }
}
