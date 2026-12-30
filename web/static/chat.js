"use strict";
// AI への質問画面と、AI が作った「提案」の承認画面。表示はすべてDOM要素で行う。
// 回答の引用IDは、サーバーが「今回ツールが返した記録か」だけを確認している(内容の正しさは保証しない)。

function initChat() {
  const select = $("chat-workflow");
  clear(select);
  for (const w of state.workflows) {
    const option = el("option", w.label);
    option.value = w.name;
    select.appendChild(option);
  }
  select.onchange = describeWorkflow;
  describeWorkflow();
  $("chat-form").onsubmit = (event) => {
    event.preventDefault();
    askQuestion();
  };
  clear($("chat-answer"));
  clear($("chat-tools"));
}

function describeWorkflow() {
  const w = state.workflows.find((x) => x.name === $("chat-workflow").value);
  $("chat-workflow-description").textContent = w ? w.description : "";
}

function openChat(question, workflowName) {
  if (workflowName) $("chat-workflow").value = workflowName;
  describeWorkflow();
  showView("chat-view");
  loadProposals();
  if (question) {
    $("chat-input").value = question;
    askQuestion();
  }
}

async function askQuestion() {
  const question = $("chat-input").value.trim();
  if (!question) return;
  $("chat-send").disabled = true;
  $("chat-status").hidden = false;
  clear($("chat-answer"));
  clear($("chat-tools"));
  try {
    const result = await send("/api/chat", { workflow: $("chat-workflow").value, question });
    renderAnswer(result);
    await loadProposals();
  } catch (error) {
    handleError(error);
  } finally {
    $("chat-send").disabled = false;
    $("chat-status").hidden = true;
  }
}

function renderAnswer(result) {
  const box = $("chat-answer");
  clear(box);
  box.appendChild(el("pre", result.answer, "node-body"));
  if (result.history_dropped) {
    box.appendChild(el("p", "以前の会話で使った記録が見えなくなったため、会話の履歴を破棄しました。", "chat-note"));
  }
  if (result.citations.length > 0) {
    const row = el("p", "根拠: ");
    for (const id of result.citations) {
      const button = el("button", id);
      button.type = "button";
      button.addEventListener("click", () => openNode(id));
      row.appendChild(button);
    }
    box.appendChild(row);
  }
  if (result.unverified.length > 0) {
    box.appendChild(el("p", `未確認の引用: ${result.unverified.join(", ")}(今回の検索結果に無い記録IDです。信用しないでください)`, "error"));
  }
  const tools = $("chat-tools");
  clear(tools);
  const names = result.tools.map((t) => `${t.name}${t.ok ? "" : "(失敗)"}`);
  tools.appendChild(el("p", `実行したツール: ${names.join(" → ") || "なし"}`, "chat-note"));
}

async function loadProposals() {
  try {
    const list = $("proposal-list");
    clear(list);
    const proposals = (await api("/api/proposals")).filter((p) => p.status === "pending");
    if (proposals.length === 0) {
      list.appendChild(el("p", "承認待ちの提案はありません。", "chat-note"));
      return;
    }
    for (const p of proposals) list.appendChild(renderProposal(p));
  } catch (error) {
    handleError(error);
  }
}

function renderProposal(p) {
  const card = el("div", null, "proposal");
  const node = p.payload.node;
  const perms = p.payload.permissions;
  card.appendChild(el("h4", `${node.title} [${typeLabel(node.type)}]`));
  card.appendChild(el("pre", node.body, "node-body"));
  card.appendChild(el("p", `承認すると作成される記録の公開範囲: ${VISIBILITY_LABELS[perms.visibility] || perms.visibility} / 機密度: ${perms.sensitivity}`));
  const links = p.payload.links.map((l) => (l.to_title ? `${l.type} → ${l.to_title} (${l.to})` : `${l.type} → ${l.to}`));
  card.appendChild(el("p", `つながる先: ${links.join(", ") || "なし"}`));
  for (const [label, approve] of [["承認する", true], ["却下する", false]]) {
    const button = el("button", label);
    button.type = "button";
    button.addEventListener("click", async () => {
      try {
        await send(`/api/proposals/${encodeURIComponent(p.id)}/decide`, { approve });
        showMessage(approve ? "承認して記録を作成しました。" : "却下しました。");
        await loadProposals();
      } catch (error) {
        handleError(error);
      }
    });
    card.appendChild(button);
  }
  return card;
}
