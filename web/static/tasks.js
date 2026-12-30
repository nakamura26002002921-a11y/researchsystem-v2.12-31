"use strict";

function taskStateLabel(value) {
  return { todo: "未着手", doing: "進行中", done: "完了" }[value] || value;
}

function renderTasks(tasks) {
  const list = $("tasks-list");
  clear(list);
  if (tasks.length === 0) {
    list.appendChild(el("p", "該当するタスクはありません。"));
    return;
  }
  for (const task of tasks) {
    const item = el("div", null, "task-item");
    item.appendChild(el("h3", task.title));
    item.appendChild(el("p", task.body));
    item.appendChild(el("p", `担当: ${task.attrs.assignee} / 期限: ${task.attrs.due || "なし"}`));
    const stateSelect = document.createElement("select");
    for (const value of ["todo", "doing", "done"]) {
      const option = el("option", taskStateLabel(value));
      option.value = value;
      option.selected = value === task.attrs.state;
      stateSelect.appendChild(option);
    }
    const update = el("button", "状態を保存");
    update.type = "button";
    update.addEventListener("click", async () => {
      try {
        await send(`/api/tasks/${encodeURIComponent(task.id)}/state`, {
          version: task.version, state: stateSelect.value,
        }, "PATCH");
        await loadTasks();
        showMessage("タスクの状態を更新しました。");
      } catch (error) {
        handleError(error);
      }
    });
    item.appendChild(stateSelect);
    item.appendChild(update);
    list.appendChild(item);
  }
}

async function loadTasks() {
  try {
    const params = new URLSearchParams();
    if ($("tasks-state").value) params.set("state", $("tasks-state").value);
    const tasks = await api(`/api/tasks?${params}`);
    renderTasks(tasks);
    hideMessage();
  } catch (error) {
    handleError(error);
  }
}

async function submitTask(event) {
  event.preventDefault();
  try {
    const projectValue = $("task-project").value;
    await send("/api/tasks", {
      title: $("task-title").value,
      body: $("task-body").value,
      assignee: $("task-assignee").value.trim(),
      due: $("task-due").value || null,
      state: $("task-state").value,
      project_id: projectValue ? Number(projectValue) : null,
      visibility: $("task-visibility").value,
      sensitivity: $("task-sensitivity").value,
    });
    $("task-form").reset();
    await loadTasks();
    showMessage("タスクを作成しました。");
  } catch (error) {
    handleError(error);
  }
}
