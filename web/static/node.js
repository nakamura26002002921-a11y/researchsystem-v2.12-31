"use strict";

async function openNode(id) {
  try {
    const [node, discussions] = await Promise.all([
      api(`/api/nodes/${encodeURIComponent(id)}`),
      api(`/api/nodes/${encodeURIComponent(id)}/discussions`),
    ]);
    state.node = node;
    renderNodeDetail($("node-view"), node, state.me, {
      projectName: (pid) => {
        const project = state.projects.find((p) => p.id === pid);
        return project ? project.name : `#${pid}`;
      },
      edgeTypes: state.schema.edge_types,
      onEdit: openEdit,
      onTrace: openTrace,
      onBack: () => showView("home-view"),
      onAddEdge: addEdge,
      discussions,
      onDiscuss: addDiscussion,
    });
    showView("node-view");
  } catch (error) {
    handleError(error);
  }
}

async function addDiscussion(targetId, title, body) {
  try {
    await send(`/api/nodes/${encodeURIComponent(targetId)}/discussions`, { title, body });
    await openNode(targetId);
    showMessage("議論を追加しました。");
  } catch (error) {
    handleError(error);
  }
}

async function addEdge(srcId, edgeType, dstId) {
  try {
    await send("/api/edges", { src_id: srcId, type: edgeType, dst_id: dstId });
    await openNode(srcId);
    showMessage("エッジを追加しました。");
  } catch (error) {
    handleError(error);
  }
}

function openEdit(node) {
  $("edit-title").value = node.title;
  $("edit-body").value = node.body;
  $("edit-visibility").value = node.visibility;
  $("edit-sensitivity").value = node.sensitivity;
  $("edit-reason").value = "";
  showView("edit-view");
}

async function submitEdit(event) {
  event.preventDefault();
  try {
    const node = await send(`/api/nodes/${encodeURIComponent(state.node.id)}`, {
      version: state.node.version,
      title: $("edit-title").value,
      body: $("edit-body").value,
      visibility: $("edit-visibility").value,
      sensitivity: $("edit-sensitivity").value,
      reason: $("edit-reason").value,
    }, "PATCH");
    await openNode(node.id);
    showMessage("保存しました。");
  } catch (error) {
    handleError(error);
  }
}

async function submitCreate(event) {
  event.preventDefault();
  try {
    const projectValue = $("create-project").value;
    const node = await send("/api/nodes", {
      type: $("create-type").value,
      title: $("create-title").value,
      body: $("create-body").value,
      project_id: projectValue ? Number(projectValue) : null,
      visibility: $("create-visibility").value,
      sensitivity: $("create-sensitivity").value,
    });
    $("create-form").reset();
    await openNode(node.id);
    showMessage("作成しました。");
  } catch (error) {
    handleError(error);
  }
}
