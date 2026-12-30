"use strict";

async function submitPassword(event) {
  event.preventDefault();
  const next = $("password-new").value;
  if (next !== $("password-confirm").value) {
    showMessage("新しいパスワードが一致しません。", true);
    return;
  }
  try {
    await send("/api/password", {
      current_password: $("password-current").value,
      new_password: next,
    });
    $("password-form").reset();
    showMessage("パスワードを変更しました。");
  } catch (error) {
    handleError(error);
  }
}
