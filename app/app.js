"use strict";

const state = {
  catalog: null,
  activeTopicId: null,
  activeTopicName: "",
  search: "",
  questionElements: [],
};

const dom = {
  topicTree: document.querySelector("#topicTree"),
  clearTopic: document.querySelector("#clearTopic"),
  searchInput: document.querySelector("#searchInput"),
  difficultyToggle: document.querySelector("#difficultyToggle"),
  scoreToggle: document.querySelector("#scoreToggle"),
  wall: document.querySelector("#questionWall"),
  filterLabel: document.querySelector("#filterLabel"),
  questionCount: document.querySelector("#questionCount"),
  yearCount: document.querySelector("#yearCount"),
  topicCount: document.querySelector("#topicCount"),
  sourceLink: document.querySelector("#sourceLink"),
  dialog: document.querySelector("#questionDialog"),
  closeDialog: document.querySelector("#closeDialog"),
  dialogYear: document.querySelector("#dialogYear"),
  dialogIndex: document.querySelector("#dialogIndex"),
  dialogScore: document.querySelector("#dialogScore"),
  dialogTopic: document.querySelector("#dialogTopic"),
  dialogPreview: document.querySelector("#dialogPreview"),
  errorState: document.querySelector("#errorState"),
};

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function difficultyStars(value) {
  const count = Math.max(0, Math.min(Number(value) || 0, 5));
  return "★".repeat(count);
}

function leafTopicName(question) {
  const path = question.topic_path || [];
  return path.length ? path[path.length - 1].name : "未分类";
}

function topicBreadcrumb(question) {
  const names = (question.topic_path || []).map((item) => item.name);
  return names.length ? names.join(" / ") : "未分类考点";
}

function createTopicNode(topic) {
  const group = element("div", `topic-group topic-level-${topic.level}`);
  group.dataset.topicId = topic.id;

  const button = element("button", "topic-button");
  button.type = "button";
  button.dataset.topicId = topic.id;
  button.setAttribute("aria-pressed", "false");

  const hasChildren = Array.isArray(topic.children) && topic.children.length > 0;
  button.append(
    element("span", "chevron", hasChildren ? "▾" : "·"),
    element("span", "topic-name", topic.name),
    element("span", "topic-count", String(topic.question_count || 0)),
  );

  button.addEventListener("click", (event) => {
    if (event.detail === 2 && hasChildren) {
      group.classList.toggle("collapsed");
      return;
    }
    selectTopic(topic.id, topic.name);
  });
  group.append(button);

  if (hasChildren) {
    const children = element("div", "topic-children");
    for (const child of topic.children) children.append(createTopicNode(child));
    group.append(children);
  }
  return group;
}

function renderTopics() {
  dom.topicTree.replaceChildren();
  for (const topic of state.catalog.topics || []) {
    dom.topicTree.append(createTopicNode(topic));
  }
}

function createQuestionCell(question) {
  const button = element("button", `question-cell diff-${question.difficulty || 0}`);
  button.type = "button";
  button.dataset.questionId = question.id;
  button.title = question.preview || `${question.year} 年第 ${question.index} 题`;
  button.setAttribute("aria-label", `${question.year} 年第 ${question.index} 题，${leafTopicName(question)}`);

  button.append(
    element("span", "q-number", `第 ${String(question.index).padStart(2, "0")} 题`),
    element("span", "q-difficulty", difficultyStars(question.difficulty)),
    element("span", "q-topic", leafTopicName(question)),
    element("span", "q-score", question.score ? `${question.score} 分` : ""),
  );
  button.addEventListener("click", () => openQuestion(question));
  state.questionElements.push({ button, question });
  return button;
}

function renderWall() {
  state.questionElements = [];
  dom.wall.replaceChildren();
  const byYear = new Map();
  for (const question of state.catalog.questions || []) {
    if (!byYear.has(question.year)) byYear.set(question.year, []);
    byYear.get(question.year).push(question);
  }

  const years = state.catalog.stats?.years || [...byYear.keys()].sort((a, b) => b - a);
  for (const year of years) {
    const column = element("section", "year-column");
    const questions = (byYear.get(year) || []).sort((a, b) => a.index - b.index);
    const heading = element("div", "year-head");
    const headingInner = element("div", "", String(year));
    headingInner.append(element("small", "", `${questions.length} 题`));
    heading.append(headingInner);
    column.append(heading);
    for (const question of questions) column.append(createQuestionCell(question));
    dom.wall.append(column);
  }
}

function selectTopic(id, name) {
  if (state.activeTopicId === id) {
    state.activeTopicId = null;
    state.activeTopicName = "";
  } else {
    state.activeTopicId = id;
    state.activeTopicName = name;
  }
  dom.clearTopic.hidden = !state.activeTopicId;
  for (const button of document.querySelectorAll(".topic-button")) {
    const active = button.dataset.topicId === state.activeTopicId;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", String(active));
  }
  applyFilters();
}

function normalizeSearch(value) {
  return value.trim().toLocaleLowerCase("zh-CN");
}

function applyFilters() {
  let visible = 0;
  let topicMatches = 0;

  for (const { button, question } of state.questionElements) {
    const topicMatch = !state.activeTopicId || (question.topic_ids || []).includes(state.activeTopicId);
    const haystack = `${question.preview || ""} ${topicBreadcrumb(question)}`.toLocaleLowerCase("zh-CN");
    const searchMatch = !state.search || haystack.includes(state.search);

    button.classList.toggle("is-muted", Boolean(state.activeTopicId) && !topicMatch);
    button.classList.toggle("is-match", Boolean(state.activeTopicId) && topicMatch);
    button.classList.toggle("is-hidden", !searchMatch);
    if (searchMatch) visible += 1;
    if (searchMatch && topicMatch) topicMatches += 1;
  }

  const parts = [];
  if (state.activeTopicId) parts.push(`考点「${state.activeTopicName}」命中 ${topicMatches} 题`);
  if (state.search) parts.push(`搜索结果 ${visible} 题`);
  dom.filterLabel.textContent = parts.length
    ? parts.join(" · ")
    : `共 ${state.catalog.stats.question_count} 条匿名可见的题目预览`;
}

function openQuestion(question) {
  dom.dialogYear.textContent = `${question.year} 年`;
  dom.dialogIndex.textContent = `第 ${question.index} 题`;
  dom.dialogScore.textContent = `${difficultyStars(question.difficulty)} ${question.score || 0} 分`;
  dom.dialogTopic.textContent = topicBreadcrumb(question);
  dom.dialogPreview.textContent = question.preview || "该条目暂无公开题干预览。";
  if (typeof dom.dialog.showModal === "function") dom.dialog.showModal();
}

function bindControls() {
  dom.clearTopic.addEventListener("click", () => selectTopic(state.activeTopicId, ""));
  dom.searchInput.addEventListener("input", (event) => {
    state.search = normalizeSearch(event.target.value);
    applyFilters();
  });
  dom.difficultyToggle.addEventListener("change", (event) => {
    document.body.classList.toggle("hide-difficulty", !event.target.checked);
  });
  dom.scoreToggle.addEventListener("change", (event) => {
    document.body.classList.toggle("hide-score", !event.target.checked);
  });
  dom.closeDialog.addEventListener("click", () => dom.dialog.close());
  dom.dialog.addEventListener("click", (event) => {
    if (event.target === dom.dialog) dom.dialog.close();
  });
}

function renderStats() {
  const stats = state.catalog.stats;
  dom.questionCount.textContent = stats.question_count.toLocaleString("zh-CN");
  dom.yearCount.textContent = stats.year_count.toLocaleString("zh-CN");
  dom.topicCount.textContent = stats.topic_leaf_count.toLocaleString("zh-CN");
  if (state.catalog.source?.url) dom.sourceLink.href = state.catalog.source.url;
}

async function boot() {
  bindControls();
  try {
    const response = await fetch("data/catalog.json", { cache: "no-store" });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    state.catalog = await response.json();
    if (!Array.isArray(state.catalog.questions) || !Array.isArray(state.catalog.topics)) {
      throw new Error("catalog schema mismatch");
    }
    renderStats();
    renderTopics();
    renderWall();
    applyFilters();
  } catch (error) {
    console.error("无法载入真题目录", error);
    dom.errorState.hidden = false;
    dom.filterLabel.textContent = "目录载入失败";
  }
}

boot();

