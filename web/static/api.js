"use strict";
// API 呼び出し。状態変更は必ず JSON で送る(CSRF 対策・SECURITY.md)。
async function api(path, { method = "GET", body } = {}) {
  const options = { method, headers: {} };
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const response = await fetch(path, options);
  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }
  if (!response.ok) {
    const error = new Error((data && data.detail) || "エラーが発生しました");
    error.status = response.status;
    throw error;
  }
  return data;
}
