"use strict";
// 描画ヘルパー。ユーザー・LLM 由来の文字列は必ず textContent で表示し、
// HTML文字列を組み立てず、DOM要素とtextContentだけで表示する。
function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = String(text);
  if (className) node.className = className;
  return node;
}

function clear(node) {
  while (node.firstChild) node.removeChild(node.firstChild);
}

let typeLabels = {};
const VISIBILITY_LABELS = {
  private: "自分のみ",
  project: "プロジェクトのメンバー",
  lab: "ログイン済みの全員",
};

function typeLabel(type) {
  return typeLabels[type] || type;
}

function setTypeLabels(labels) {
  typeLabels = labels && typeof labels === "object" ? labels : {};
}

function nodeButton(node, onOpen) {
  const origin = node.origin === "ai" ? "AI提案" : "人作成";
  const button = el("button", `${node.title} [${typeLabel(node.type)}] ${origin} ${node.id}`);
  button.type = "button";
  button.addEventListener("click", () => onOpen(node.id));
  return button;
}

function renderResults(list, nodes, onOpen) {
  clear(list);
  if (nodes.length === 0) {
    list.appendChild(el("li", "一致する記録はありませんでした。キーワードを短くして試してください。"));
    return;
  }
  for (const node of nodes) {
    const item = el("li");
    item.appendChild(nodeButton(node, onOpen));
    list.appendChild(item);
  }
}

function renderNodeDetail(container, node, me, callbacks) {
  clear(container);
  container.appendChild(el("h2", node.title));
  const meta = el("dl", null, "node-meta");
  const projectName = node.project_id === null ? "なし" : callbacks.projectName(node.project_id);
  const rows = [
    ["ID", node.id],
    ["種類", typeLabel(node.type)],
    ["公開範囲", VISIBILITY_LABELS[node.visibility] || node.visibility],
    ["機密度", node.sensitivity],
    ["由来", node.origin === "ai" ? "AIの提案から作成" : "人が作成"],
    ["プロジェクト", projectName],
    ["バージョン", node.version],
    ["更新日時", node.updated_at],
  ];
  for (const [key, value] of rows) {
    meta.appendChild(el("dt", key));
    meta.appendChild(el("dd", value));
  }
  container.appendChild(meta);
  container.appendChild(el("pre", node.body, "node-body"));
  const attrKeys = Object.keys(node.attrs || {});
  if (attrKeys.length > 0) {
    const attrs = el("dl", null, "node-meta");
    for (const key of attrKeys) {
      attrs.appendChild(el("dt", key));
      attrs.appendChild(el("dd", JSON.stringify(node.attrs[key])));
    }
    container.appendChild(attrs);
  }
  const actions = el("div", null, "node-actions");
  if (node.owner_id === me.id) {
    const edit = el("button", "編集");
    edit.type = "button";
    edit.addEventListener("click", () => callbacks.onEdit(node));
    actions.appendChild(edit);
  }
  const trace = el("button", "来歴を見る");
  trace.type = "button";
  trace.addEventListener("click", () => callbacks.onTrace(node.id));
  actions.appendChild(trace);
  const back = el("button", "検索に戻る");
  back.type = "button";
  back.addEventListener("click", callbacks.onBack);
  actions.appendChild(back);
  container.appendChild(actions);
  container.appendChild(buildEdgeForm(node, callbacks));
  container.appendChild(buildDiscussionBox(node, callbacks));
}

function buildDiscussionBox(node, callbacks) {
  const section = el("section", null, "discussion-box");
  section.appendChild(el("h3", "議論"));
  const list = el("div");
  const discussions = callbacks.discussions || [];
  if (discussions.length === 0) list.appendChild(el("p", "まだ議論はありません。"));
  for (const discussion of discussions) {
    const item = el("article", null, "discussion-item");
    item.appendChild(el("h4", discussion.title));
    item.appendChild(el("pre", discussion.body));
    item.appendChild(el("small", discussion.updated_at));
    list.appendChild(item);
  }
  section.appendChild(list);
  const form = el("form");
  const title = document.createElement("input");
  title.required = true;
  const titleLabel = el("label", "タイトル");
  titleLabel.appendChild(title);
  const body = document.createElement("textarea");
  body.rows = 4;
  const bodyLabel = el("label", "本文");
  bodyLabel.appendChild(body);
  const submit = el("button", "議論を追加");
  submit.type = "submit";
  form.append(titleLabel, bodyLabel, submit);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    callbacks.onDiscuss(node.id, title.value, body.value);
  });
  section.appendChild(form);
  return section;
}

function buildEdgeForm(node, callbacks) {
  const form = el("form", null, "edge-form");
  form.appendChild(el("h3", "この記録からエッジ(関連)を追加"));
  const typeSelect = el("select");
  for (const edgeType of Object.keys(callbacks.edgeTypes)) {
    const option = el("option", edgeType);
    option.value = edgeType;
    typeSelect.appendChild(option);
  }
  const typeLabelEl = el("label", "エッジの種類");
  typeLabelEl.appendChild(typeSelect);
  const dstInput = el("input");
  dstInput.placeholder = "相手の記録ID(例: N-3F9A2C)";
  dstInput.required = true;
  const dstLabel = el("label", "相手の記録ID");
  dstLabel.appendChild(dstInput);
  const submit = el("button", "追加");
  submit.type = "submit";
  form.appendChild(typeLabelEl);
  form.appendChild(dstLabel);
  form.appendChild(submit);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    callbacks.onAddEdge(node.id, typeSelect.value, dstInput.value.trim());
  });
  return form;
}

function renderTraceTree(container, entries, onOpen) {
  clear(container);
  if (entries.length <= 1) {
    container.appendChild(el("p", "たどれる関連記録はありません(または権限の範囲で見える記録がありません)。"));
  }
  for (const entry of entries) {
    const row = el("div", null, "trace-entry");
    row.style.paddingLeft = `${entry.depth * 1.5}em`;
    if (entry.via) {
      const arrow = entry.direction === "in" ? "←" : "→";
      row.appendChild(el("span", `${entry.via} ${arrow}`, "edge-name"));
    } else {
      row.appendChild(el("span", "起点", "edge-name"));
    }
    const link = el("button", `${entry.title} [${typeLabel(entry.type)}]`);
    link.type = "button";
    link.addEventListener("click", () => onOpen(entry.id));
    row.appendChild(link);
    row.appendChild(el("span", entry.origin === "ai" ? " AI提案" : " 人作成"));
    row.appendChild(el("span", entry.id, "node-id"));
    container.appendChild(row);
  }
}
