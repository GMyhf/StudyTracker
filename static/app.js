const $ = (selector) => document.querySelector(selector);
let selectedFile = null;
let previewUrl = null;
let toastTimer;

async function api(path, options = {}) {
  const response = await fetch(path, options);
  const data = await response.json();
  if (response.status === 401) showAuth("登录状态已失效，请重新登录。");
  if (!response.ok) throw new Error(data.error || "操作失败");
  return data;
}

function jsonOptions(method, data) {
  return {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  };
}

function showAuth(message = "不同账号的错题、课表和每周任务分别保存。") {
  $("#app-shell").hidden = true;
  $("#auth-screen").hidden = false;
  $("#current-user").textContent = "";
  $("#auth-status").textContent = message;
}

function selectAuthForm(mode) {
  const login = mode === "login";
  $("#login-form").hidden = !login;
  $("#register-form").hidden = login;
  $("#show-login").classList.toggle("active", login);
  $("#show-register").classList.toggle("active", !login);
  $("#show-login").setAttribute("aria-selected", String(login));
  $("#show-register").setAttribute("aria-selected", String(!login));
  $("#auth-status").textContent = login
    ? "不同账号的错题、课表和每周任务分别保存。"
    : "第一个注册账号将继承本机现有数据，后续账号从空数据开始。";
}

async function initializeApp() {
  try {
    const data = await api("/api/auth/status");
    if (!data.user) {
      showAuth();
      return;
    }
    $("#current-user").textContent = `当前账号：${data.user.username}`;
    $("#auth-screen").hidden = true;
    $("#app-shell").hidden = false;
    await Promise.all([
      loadLibrary(),
      refreshSubjects().catch((error) => showToast(error.message)),
    ]);
  } catch (error) {
    showAuth("无法读取登录状态，请确认本地程序已经启动。");
  }
}

function showToast(message) {
  const toast = $("#toast");
  toast.textContent = message;
  toast.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toast.hidden = true; }, 3500);
}

function makeElement(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function emptyState(text) {
  return makeElement("div", "empty", text);
}

function mistakeEditField(labelText, value) {
  const wrapper = makeElement("div");
  const input = makeElement("input");
  input.type = "text";
  input.value = value;
  input.setAttribute("aria-label", labelText);
  wrapper.append(makeElement("label", "", labelText), input);
  return { wrapper, input };
}

function mistakeEditor(item) {
  const form = makeElement("form", "mistake-editor");
  form.hidden = true;
  const course = mistakeEditField("课程", item.course);
  course.input.setAttribute("list", "subject-options");
  const knowledge = mistakeEditField("知识点", item.knowledge_point);
  const reason = mistakeEditField("错误原因", item.error_reason);
  const fields = makeElement("div", "field-row");
  fields.append(course.wrapper, knowledge.wrapper);
  form.append(fields, reason.wrapper);

  const tags = typeof currentSubjectTags === "undefined" ? [] : currentSubjectTags;
  if (tags.length) {
    form.append(makeElement("p", "form-note", "点击课程标签，将其设为本题课程。"));
    const tagList = makeElement("div", "tag-list mistake-edit-tags");
    tags.forEach((subject) => {
      const button = makeElement("button", "course-tag", subject);
      button.type = "button";
      button.classList.toggle("active", item.course === subject);
      button.addEventListener("click", () => {
        course.input.value = subject;
        tagList.querySelectorAll(".course-tag").forEach((tag) => {
          tag.classList.toggle("active", tag.textContent === subject);
        });
      });
      tagList.append(button);
    });
    form.append(tagList);
  }

  const actions = makeElement("div", "card-actions");
  const save = makeElement("button", "button primary", "保存信息");
  save.type = "submit";
  const cancel = makeElement("button", "button secondary", "取消");
  cancel.type = "button";
  cancel.addEventListener("click", () => { form.hidden = true; });
  actions.append(save, cancel);
  form.append(actions);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    save.disabled = true;
    try {
      await api(`/api/mistakes/${item.id}`, jsonOptions("PUT", {
        course: course.input.value,
        knowledge_point: knowledge.input.value,
        error_reason: reason.input.value,
      }));
      showToast("错题信息已更新");
      await loadLibrary();
      refreshSubjects().catch((error) => showToast(error.message));
    } catch (error) {
      showToast(error.message);
      save.disabled = false;
    }
  });
  return form;
}

function mistakeCard(item) {
  const card = makeElement("article", "card");
  const top = makeElement("div", "card-top");
  const heading = makeElement("div");
  heading.append(
    makeElement("h3", "", item.course || "未分类课程"),
    makeElement("p", "meta", `知识点：${item.knowledge_point || "未填写"}`),
  );
  top.append(heading, makeElement("span", "meta", `录入日期：${item.created_date}`));
  card.append(top, makeElement("p", "problem", item.problem));
  if (item.error_reason) card.append(makeElement("p", "meta", `错误原因：${item.error_reason}`));
  const missing = [];
  if (!item.course) missing.push("课程标签");
  if (!item.knowledge_point) missing.push("知识点");
  if (!item.error_reason) missing.push("错误原因");
  if (missing.length) card.append(makeElement("p", "missing-meta", `待补充：${missing.join("、")}`));

  const editor = mistakeEditor(item);
  const actions = makeElement("div", "card-actions");
  const edit = makeElement("button", "button secondary", "编辑信息");
  edit.addEventListener("click", () => {
    editor.hidden = !editor.hidden;
    if (!editor.hidden) editor.querySelector("input").focus();
  });
  const remove = makeElement("button", "button danger", "删除");
  remove.addEventListener("click", () => deleteMistake(item.id, remove));
  actions.append(edit, remove, makeElement("span", "meta", `历史复习 ${item.reviews.length} 次`));
  card.append(actions, editor);
  return card;
}

async function loadLibrary(query = $("#search-input").value.trim()) {
  const list = $("#library-list");
  list.replaceChildren(makeElement("p", "meta", "正在读取…"));
  try {
    const data = await api(`/api/mistakes?query=${encodeURIComponent(query)}`);
    list.replaceChildren();
    $("#summary").textContent = `共 ${data.stats.total} 道错题 · 历史复习 ${data.stats.reviews} 次`;
    const subject = $("#library-subject").value;
    const items = subject ? data.items.filter((item) => item.course === subject) : data.items;
    if (!items.length) {
      list.append(emptyState(query || subject ? "没有找到匹配的错题。" : "错题库还是空的，先录入一道错题吧。"));
      return;
    }
    items.forEach((item) => list.append(mistakeCard(item)));
  } catch (error) {
    list.replaceChildren(emptyState(error.message));
  }
}

async function deleteMistake(id, button) {
  if (!window.confirm("确定删除这道错题及其复习记录吗？")) return;
  button.disabled = true;
  try {
    await api(`/api/mistakes/${id}`, { method: "DELETE" });
    showToast("错题已删除");
    await loadLibrary();
  } catch (error) {
    showToast(error.message);
    button.disabled = false;
  }
}

function switchView(view) {
  document.querySelectorAll(".view").forEach((section) => {
    section.hidden = section.id !== `view-${view}`;
  });
  document.querySelectorAll(".tab").forEach((tab) => {
    const active = tab.dataset.view === view;
    tab.classList.toggle("active", active);
    tab.setAttribute("aria-selected", active);
  });
  if (view === "library") loadLibrary();
  if (view === "planner") loadPlanner();
}

function updateSelectedCount() {
  const count = document.querySelectorAll(".question-checkbox:checked").length;
  $("#selected-count").textContent = `已选 ${count} 段`;
}

function renumberQuestions() {
  document.querySelectorAll(".question-card").forEach((card, index) => {
    card.querySelector(".question-number").textContent = `题目 ${index + 1}`;
  });
  updateSelectedCount();
}

function appendQuestionCard(text = "") {
  const card = makeElement("section", "question-card");
  const header = makeElement("div", "question-card-header");
  const label = makeElement("label", "question-select");
  const checkbox = makeElement("input", "question-checkbox");
  checkbox.type = "checkbox";
  checkbox.checked = true;
  checkbox.setAttribute("aria-label", "选择这段题目");
  checkbox.addEventListener("change", updateSelectedCount);
  label.append(checkbox, makeElement("span", "question-number"));
  const remove = makeElement("button", "button danger", "移除");
  remove.type = "button";
  remove.addEventListener("click", () => {
    card.remove();
    renumberQuestions();
  });
  header.append(label, remove);
  const textarea = makeElement("textarea", "question-text");
  textarea.rows = 5;
  textarea.value = text;
  textarea.setAttribute("aria-label", "题目内容");
  card.append(header, textarea);
  $("#question-list").append(card);
  renumberQuestions();
}

function clearRecognition() {
  $("#batch-form").hidden = true;
  $("#add-form").hidden = false;
  $("#question-list").replaceChildren();
  $("#recognition-warnings").hidden = true;
  updateSelectedCount();
}

function clearFile() {
  selectedFile = null;
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  previewUrl = null;
  $("#file-input").value = "";
  $("#file-label").textContent = "选择题目图片或 PDF";
  $("#image-preview").hidden = true;
  $("#image-preview").removeAttribute("src");
  $("#ocr-button").disabled = true;
  $("#ocr-status").textContent = "支持一页多题和多页 PDF；PDF 最多处理前 20 页。";
  clearRecognition();
}

function fileToDataUrl(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(new Error("无法读取文件"));
    reader.readAsDataURL(file);
  });
}

$("#file-input").addEventListener("change", (event) => {
  const file = event.target.files[0];
  if (!file) return;
  const allowedTypes = ["image/png", "image/jpeg", "image/webp", "application/pdf"];
  if (!allowedTypes.includes(file.type)) {
    showToast("仅支持 PNG、JPEG、WebP 图片和 PDF 文件");
    clearFile();
    return;
  }
  if (file.size > 20 * 1024 * 1024) {
    showToast("文件不能超过 20 MB");
    clearFile();
    return;
  }
  clearRecognition();
  selectedFile = file;
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  previewUrl = null;
  $("#file-label").textContent = file.name;
  if (file.type.startsWith("image/")) {
    previewUrl = URL.createObjectURL(file);
    $("#image-preview").src = previewUrl;
    $("#image-preview").hidden = false;
  } else {
    $("#image-preview").hidden = true;
    $("#image-preview").removeAttribute("src");
  }
  $("#ocr-button").disabled = false;
  $("#ocr-status").textContent = "文件已就绪，识别后请逐段核对并勾选错题。";
});

$("#ocr-button").addEventListener("click", async () => {
  if (!selectedFile) return;
  const button = $("#ocr-button");
  button.disabled = true;
  clearRecognition();
  $("#ocr-status").textContent = "正在本地识别和分题，多页 PDF 可能需要较长时间…";
  try {
    const file = await fileToDataUrl(selectedFile);
    const data = await api("/api/ocr", jsonOptions("POST", { file }));
    $("#question-list").replaceChildren();
    data.questions.forEach((question) => appendQuestionCard(question));
    if (data.warnings.length) {
      $("#recognition-warnings").textContent = data.warnings.join(" ");
      $("#recognition-warnings").hidden = false;
    }
    $("#add-form").hidden = true;
    $("#batch-form").hidden = false;
    $("#ocr-status").textContent = `识别完成，共得到 ${data.questions.length} 段，请校对并选择错题。`;
  } catch (error) {
    $("#ocr-status").textContent = error.message;
  } finally {
    button.disabled = false;
  }
});

$("#select-all").addEventListener("click", () => {
  document.querySelectorAll(".question-checkbox").forEach((checkbox) => { checkbox.checked = true; });
  updateSelectedCount();
});

$("#select-none").addEventListener("click", () => {
  document.querySelectorAll(".question-checkbox").forEach((checkbox) => { checkbox.checked = false; });
  updateSelectedCount();
});

$("#add-question-card").addEventListener("click", () => {
  appendQuestionCard();
  const cards = document.querySelectorAll(".question-text");
  cards[cards.length - 1].focus();
});

$("#back-single").addEventListener("click", clearRecognition);

$("#add-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = event.target.querySelector("button[type=submit]");
  button.disabled = true;
  try {
    await api("/api/mistakes", jsonOptions("POST", {
      problem: $("#problem").value,
      course: $("#course").value,
      knowledge_point: $("#knowledge-point").value,
      error_reason: $("#error-reason").value,
    }));
    event.target.reset();
    clearFile();
    refreshSubjects().catch((error) => showToast(error.message));
    showToast("错题已保存，可在每周时间表中安排任务");
    switchView("library");
  } catch (error) {
    showToast(error.message);
  } finally {
    button.disabled = false;
  }
});

$("#batch-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const items = [];
  for (const card of document.querySelectorAll(".question-card")) {
    if (!card.querySelector(".question-checkbox").checked) continue;
    const problem = card.querySelector(".question-text").value.trim();
    if (!problem) {
      showToast("选中的题目中有空白内容，请填写或取消选择");
      return;
    }
    items.push({
      problem,
      course: $("#batch-course").value,
      knowledge_point: $("#batch-knowledge-point").value,
      error_reason: $("#batch-error-reason").value,
    });
  }
  if (!items.length) {
    showToast("请至少选择一道需要添加的错题");
    return;
  }
  const button = event.target.querySelector("button[type=submit]");
  button.disabled = true;
  try {
    const data = await api("/api/mistakes/batch", jsonOptions("POST", { items }));
    event.target.reset();
    clearFile();
    refreshSubjects().catch((error) => showToast(error.message));
    showToast(`已添加 ${data.count} 道错题，可在每周时间表中安排任务`);
    switchView("library");
  } catch (error) {
    showToast(error.message);
  } finally {
    button.disabled = false;
  }
});

$("#show-login").addEventListener("click", () => selectAuthForm("login"));
$("#show-register").addEventListener("click", () => selectAuthForm("register"));

async function submitAuthForm(form, path, record) {
  const button = form.querySelector("button[type=submit]");
  button.disabled = true;
  try {
    await api(path, jsonOptions("POST", record));
    window.location.reload();
  } catch (error) {
    $("#auth-status").textContent = error.message;
    button.disabled = false;
  }
}

$("#login-form").addEventListener("submit", (event) => {
  event.preventDefault();
  submitAuthForm(event.target, "/api/auth/login", {
    username: $("#login-username").value,
    password: $("#login-password").value,
  });
});

$("#register-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const password = $("#register-password").value;
  if (password !== $("#register-confirm").value) {
    $("#auth-status").textContent = "两次输入的密码不一致";
    return;
  }
  submitAuthForm(event.target, "/api/auth/register", {
    username: $("#register-username").value,
    password,
  });
});

$("#logout-button").addEventListener("click", async () => {
  const button = $("#logout-button");
  button.disabled = true;
  try {
    await api("/api/auth/logout", { method: "POST" });
    window.location.reload();
  } catch (error) {
    showToast(error.message);
    button.disabled = false;
  }
});

$("#search-form").addEventListener("submit", (event) => {
  event.preventDefault();
  loadLibrary();
});

$("#library-subject").addEventListener("change", () => loadLibrary());

document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => switchView(tab.dataset.view));
});

let lastTimeWheelAt = 0;
document.addEventListener("wheel", (event) => {
  const input = event.target instanceof Element ? event.target.closest('input[type="time"]') : null;
  if (!input || input.disabled || document.activeElement !== input || event.deltaY === 0) return;
  event.preventDefault();
  const now = Date.now();
  if (now - lastTimeWheelAt < 80) return;
  lastTimeWheelAt = now;
  input.step = 60;
  if (input.value) {
    const [hour, minute] = input.value.split(":").map(Number);
    const direction = event.deltaY > 0 ? 1 : -1;
    const total = (hour * 60 + minute + direction + 1440) % 1440;
    input.value = `${String(Math.floor(total / 60)).padStart(2, "0")}:${String(total % 60).padStart(2, "0")}`;
  } else {
    input.value = "08:00";
  }
  input.dispatchEvent(new Event("input", { bubbles: true }));
  input.dispatchEvent(new Event("change", { bubbles: true }));
}, { passive: false });

window.addEventListener("DOMContentLoaded", () => {
  initializeApp().catch((error) => showToast(error.message));
});
