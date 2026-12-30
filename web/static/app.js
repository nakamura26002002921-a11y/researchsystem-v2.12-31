"use strict";
// 共通状態と画面遷移。各画面の処理は画面別JSに置く。
const state = { me: null, schema: null, projects: [], workflows: [], node: null };
const $ = (id) => document.getElementById(id);
const SUBVIEWS = ["home-view", "chat-view", "node-view", "create-view", "tasks-view", "password-view", "edit-view", "trace-view"];

function showMessage(text, isError = false) {
  const box = $("message");
  box.textContent = text;
  box.classList.toggle("error", isError);
  box.hidden = false;
}

function hideMessage() {
  $("message").hidden = true;
}

function showView(id) {
  for (const view of SUBVIEWS) $(view).hidden = view !== id;
  hideMessage();
}

function handleError(error) {
  if (error.status === 401) {
    location.reload();
    return;
  }
  showMessage(error.message || "エラーが発生しました", true);
}

async function send(path, body, method = "POST") {
  const me = await api("/api/me");
  if (!state.me || me.id !== state.me.id) {
    location.reload();
    throw new Error("セッションが切り替わりました");
  }
  return api(path, { method, body });
}

async function watchSession() {
  if (!state.me) return;
  try {
    const me = await api("/api/me");
    if (me.id !== state.me.id) location.reload();
  } catch (error) {
    if (error.status === 401) location.reload();
  }
}

function showLogin() {
  state.me = null;
  $("login-view").hidden = false;
  $("app-view").hidden = true;
  $("logout-btn").hidden = true;
  $("mock-badge").hidden = true;
  $("external-badge").hidden = true;
  $("user-label").textContent = "";
}

async function enterApp() {
  state.me = await api("/api/me");
  $("login-view").hidden = true;
  $("app-view").hidden = false;
  $("logout-btn").hidden = false;
  $("user-label").textContent = `${state.me.name} さん`;
  $("mock-badge").hidden = state.me.llm_mode !== "mock";
  $("external-badge").hidden = state.me.llm_external !== true;
  const [schema, projects, workflows] = await Promise.all([
    api("/api/schema"), api("/api/projects"), api("/api/workflows"),
  ]);
  state.schema = schema;
  state.projects = projects;
  state.workflows = workflows;
  setTypeLabels(schema.type_labels);
  fillSelects();
  renderExamples();
  initChat();
  showView("home-view");
}

function fillSelects() {
  const searchType = $("search-type");
  const createType = $("create-type");
  for (const select of [searchType, createType]) {
    while (select.options.length > (select === searchType ? 1 : 0)) select.remove(select.options.length - 1);
  }
  for (const type of state.schema.node_types) {
    for (const select of [searchType, createType]) {
      const option = el("option", `${typeLabel(type)} (${type})`);
      option.value = type;
      select.appendChild(option);
    }
  }
  for (const id of ["create-project", "task-project"]) {
    const select = $(id);
    while (select.options.length > 1) select.remove(select.options.length - 1);
    for (const project of state.projects) {
      const option = el("option", project.name);
      option.value = String(project.id);
      select.appendChild(option);
    }
  }
}

function renderExamples() {
  const list = $("example-list");
  clear(list);
  for (const workflow of state.workflows) {
    for (const question of workflow.example_questions.slice(0, 2)) {
      const button = el("button", question);
      button.type = "button";
      button.addEventListener("click", () => openChat(question, workflow.name));
      list.appendChild(button);
    }
  }
}

function wire() {
  $("login-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      await api("/api/login", {
        method: "POST",
        body: { name: $("login-name").value.trim(), password: $("login-password").value },
      });
      $("login-password").value = "";
      await enterApp();
    } catch (error) {
      showMessage(error.message || "ログインに失敗しました", true);
    }
  });
  $("logout-btn").addEventListener("click", async () => {
    try {
      await api("/api/logout", { method: "POST", body: {} });
    } finally {
      location.reload();
    }
  });
  window.addEventListener("focus", watchSession);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) watchSession();
  });
  $("search-form").addEventListener("submit", (event) => {
    event.preventDefault();
    runSearch();
  });
  $("nav-home").addEventListener("click", () => showView("home-view"));
  $("nav-chat").addEventListener("click", () => openChat());
  $("nav-create").addEventListener("click", () => showView("create-view"));
  $("nav-tasks").addEventListener("click", () => {
    showView("tasks-view");
    loadTasks();
  });
  $("nav-password").addEventListener("click", () => showView("password-view"));
  $("create-cancel").addEventListener("click", () => showView("home-view"));
  $("create-form").addEventListener("submit", submitCreate);
  $("task-form").addEventListener("submit", submitTask);
  $("tasks-state").addEventListener("change", loadTasks);
  $("password-form").addEventListener("submit", submitPassword);
  $("edit-form").addEventListener("submit", submitEdit);
  $("edit-cancel").addEventListener("click", () => openNode(state.node.id));
  $("trace-form").addEventListener("submit", (event) => {
    event.preventDefault();
    loadTrace();
  });
  $("trace-back").addEventListener("click", () => openNode(state.traceRoot));
}

wire();
api("/api/me").then(() => enterApp()).catch(() => showLogin());
