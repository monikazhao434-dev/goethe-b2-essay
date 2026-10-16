"use strict";

const $ = (id) => document.getElementById(id);

const state = {
  me: null,
  view: "home",
  evalTaskId: null,
  evalTimer: null,
  evalStartedAt: 0,
  lastResultId: null,
  historyPage: 1,
  historyPageSize: 20,
  adminPage: 1,
  adminPageSize: 20,
  adminItems: [],
  authMode: "login",
};

const TYPE_LABELS = {
  grammar: "语法",
  vocabulary: "词汇",
  structure: "结构/句法",
  content: "内容",
  register: "语域",
  pragmatics: "语用/自然度",
  other: "其他",
};

const TEIL_LABELS = { teil1: "Teil 1 论坛帖", teil2: "Teil 2 正式邮件" };

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function toast(message, type = "info") {
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = message;
  $("toast-root").appendChild(el);
  setTimeout(() => el.remove(), 3800);
}

async function api(path, options = {}) {
  const opts = { credentials: "same-origin", headers: {}, ...options };
  if (opts.body && typeof opts.body === "object") {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(opts.body);
  }
  const res = await fetch(path, opts);
  let data = {};
  try {
    data = await res.json();
  } catch {
    data = {};
  }
  if (!res.ok) {
    const detail = data.detail;
    const message =
      typeof detail === "string"
        ? detail
        : Array.isArray(detail)
          ? detail.map((d) => d.msg || JSON.stringify(d)).join("; ")
          : data.message || `请求失败（${res.status}）`;
    const err = new Error(message);
    err.status = res.status;
    throw err;
  }
  return data;
}

function fmtDate(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString("zh-CN", { hour12: false });
}

function fmtDuration(ms) {
  if (ms == null) return "-";
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)}s` : `${ms}ms`;
}

/* ---------------- 账号状态 ---------------- */

async function loadMe() {
  try {
    state.me = await api("/api/me");
  } catch {
    state.me = null;
  }
  renderAccount();
}

function renderAccount() {
  const loggedIn = !!state.me;
  $("login-btn").hidden = loggedIn;
  $("logout-btn").hidden = !loggedIn;
  $("user-chip").textContent = loggedIn ? state.me.masked_email : "";
  $("user-chip").hidden = !loggedIn;
  $("nav-admin").hidden = !(loggedIn && state.me.is_admin);

  const badge = $("quota-badge");
  if (loggedIn) {
    const remaining = state.me.quota.remaining;
    badge.hidden = false;
    badge.textContent = `剩余免费次数：${remaining}`;
    badge.classList.toggle("empty", remaining <= 0);
  } else {
    badge.hidden = true;
  }
  updateQuotaHint();
}

/* ---------------- 视图切换 ---------------- */

const VIEW_INIT = {
  home: () => {},
  eval: () => {},
  history: () => loadHistory(),
  admin: () => {
    const admin = state.me && state.me.is_admin;
    $("admin-denied").hidden = admin;
    $("admin-body").hidden = !admin;
    if (admin) {
      loadAdminStats();
      loadAdminTable();
    }
  },
};

function showView(name) {
  state.view = name;
  document.querySelectorAll(".view").forEach((el) => {
    el.hidden = el.id !== `view-${name}`;
  });
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.nav === name);
  });
  const init = VIEW_INIT[name];
  if (init) init();
}

/* ---------------- 登录弹窗 ---------------- */

function openLogin(email = "") {
  $("login-email").value = email;
  $("login-password").value = "";
  $("login-confirm").value = "";
  $("login-msg").textContent = "";
  setAuthMode("login");
  $("login-modal").hidden = false;
  $("login-email").focus();
}

function closeLogin() {
  $("login-modal").hidden = true;
}

function setAuthMode(mode) {
  state.authMode = mode;
  $("login-title").textContent = mode === "register" ? "注册账号" : "登录";
  $("login-subtitle").textContent =
    mode === "register" ? "注册即获得 10 次免费评估额度。" : "使用邮箱和密码登录。";
  $("confirm-wrap").hidden = mode !== "register";
  $("login-password").placeholder = mode === "register" ? "至少 8 位，包含字母和数字，可含特殊字符" : "输入密码";
  $("login-password").autocomplete = mode === "register" ? "new-password" : "current-password";
  $("login-submit").textContent = mode === "register" ? "注册并登录" : "登录";
  $("tab-login").classList.toggle("primary", mode === "login");
  $("tab-login").classList.toggle("ghost", mode !== "login");
  $("tab-register").classList.toggle("primary", mode === "register");
  $("tab-register").classList.toggle("ghost", mode !== "register");
}

async function submitLogin() {
  const email = $("login-email").value.trim();
  const password = $("login-password").value;
  const confirm = $("login-confirm").value;
  const msgEl = $("login-msg");
  msgEl.classList.remove("error", "ok");
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) {
    msgEl.textContent = "请输入正确的邮箱地址";
    msgEl.classList.add("error");
    return;
  }
  if (state.authMode === "register") {
    if (password.length < 8) {
      msgEl.textContent = "密码至少 8 位";
      msgEl.classList.add("error");
      return;
    }
    if (!/[A-Za-z]/.test(password)) {
      msgEl.textContent = "密码需包含字母";
      msgEl.classList.add("error");
      return;
    }
    if (!/\d/.test(password)) {
      msgEl.textContent = "密码需包含数字";
      msgEl.classList.add("error");
      return;
    }
    if (password !== confirm) {
      msgEl.textContent = "两次输入的密码不一致";
      msgEl.classList.add("error");
      return;
    }
  }
  const path = state.authMode === "register" ? "/api/auth/register" : "/api/auth/login";
  try {
    state.me = await api(path, { method: "POST", body: { email, password } });
    closeLogin();
    renderAccount();
    toast(
      state.authMode === "register"
        ? `注册成功，欢迎 ${state.me.masked_email}`
        : `欢迎回来，${state.me.masked_email}`,
      "ok",
    );
    showView(state.view);
  } catch (err) {
    msgEl.textContent = err.message;
    msgEl.classList.add("error");
  }
}

async function logout() {
  try {
    await api("/api/auth/logout", { method: "POST" });
  } catch {
    /* 忽略：本地会话照常清除 */
  }
  state.me = null;
  renderAccount();
  showView("home");
  toast("已退出登录");
}

/* ---------------- 评估 ---------------- */

function updateQuotaHint() {
  const el = $("quota-hint");
  const loggedIn = !!state.me;
  $("eval-login-hint").hidden = loggedIn;
  if (!loggedIn) {
    el.textContent = "登录后即可提交评估。";
    return;
  }
  const remaining = state.me.quota.remaining;
  if (remaining <= 0) {
    el.textContent = "免费次数已用完，付费功能即将上线。";
    el.classList.add("error");
  } else {
    el.textContent = `剩余免费次数：${remaining}（成功完成评估后扣除 1 次，失败不扣）。`;
    el.classList.remove("error");
  }
}

function updateEssayWords() {
  const text = $("essay").value.trim();
  const words = text ? text.split(/\s+/).filter(Boolean).length : 0;
  $("essay-words").textContent = words ? `${words} 词` : "";
}

async function submitEvaluation() {
  if (!state.me) {
    toast("请先登录后再提交评估");
    openLogin();
    return;
  }
  if (state.me.quota.remaining <= 0) {
    toast("免费次数已用完，付费功能即将上线", "error");
    return;
  }
  const taskText = $("task").value.trim();
  const essayText = $("essay").value.trim();
  const teil = document.querySelector('input[name="teil"]:checked')?.value || "teil1";
  if (!taskText || !essayText) {
    toast("请填写题目和作文", "error");
    return;
  }

  $("btn-evaluate").disabled = true;
  $("result").hidden = true;
  $("result-actions").hidden = true;
  $("result-empty").hidden = false;
  try {
    const data = await api("/api/evaluations", {
      method: "POST",
      body: { task_text: taskText, essay_text: essayText, teil },
    });
    if (data.existing) {
      toast("已有评估任务进行中，继续等待结果");
    }
    startPolling(data.task_id);
  } catch (err) {
    $("btn-evaluate").disabled = false;
    if (err.status === 401) {
      openLogin();
    } else if (err.status === 402) {
      toast(err.message, "error");
      state.me.quota.remaining = 0;
      renderAccount();
    } else {
      toast(err.message, "error");
    }
  }
}

function startPolling(taskId) {
  state.evalTaskId = taskId;
  state.evalStartedAt = Date.now();
  $("eval-progress").hidden = false;
  $("elapsed").textContent = "";
  pollTask();
}

async function pollTask() {
  const taskId = state.evalTaskId;
  if (!taskId) return;
  const elapsed = Math.round((Date.now() - state.evalStartedAt) / 1000);
  $("elapsed").textContent = elapsed ? `已等待 ${elapsed} 秒` : "";
  try {
    const data = await api(`/api/evaluations/${taskId}`);
    if (data.status === "succeeded") {
      stopPolling();
      $("eval-progress").hidden = true;
      state.lastResultId = taskId;
      renderResult(data.result, $("result"));
      $("result-empty").hidden = true;
      $("result").hidden = false;
      $("result-actions").hidden = false;
      await loadMe();
      toast(`评估完成：${data.result.total_score}/${data.result.max_total_score}`, "ok");
      return;
    }
    if (data.status === "failed") {
      stopPolling();
      $("eval-progress").hidden = true;
      $("result-actions").hidden = true;
      $("result-empty").textContent = `评估失败：${data.error || "请稍后重试"}`;
      $("result-empty").hidden = false;
      toast(data.error || "评估失败，请稍后重试", "error");
      return;
    }
    state.evalTimer = setTimeout(pollTask, 2500);
  } catch (err) {
    if (err.status === 401) {
      stopPolling();
      openLogin();
    } else {
      state.evalTimer = setTimeout(pollTask, 3000);
    }
  }
}

function stopPolling() {
  if (state.evalTimer) {
    clearTimeout(state.evalTimer);
    state.evalTimer = null;
  }
  state.evalTaskId = null;
  $("btn-evaluate").disabled = false;
}

function renderResult(result, container) {
  const subs = (result.subscores || [])
    .map(
      (s) => `<div class="subscore-item">
        <div class="dim">${escapeHtml(s.dimension)}：${s.score}/${s.max_score}</div>
        <div class="cmt">${escapeHtml(s.comment || "")}</div>
      </div>`
    )
    .join("");

  const errors = (result.errors || [])
    .map((e) => {
      const label = TYPE_LABELS[e.type] || e.type || "其他";
      return `<li>
        <span class="tag">${escapeHtml(label)}</span>
        <div><strong>原文：</strong>${escapeHtml(e.original)}</div>
        <div><strong>建议：</strong>${escapeHtml(e.suggestion)}</div>
        <div><strong>说明：</strong>${escapeHtml(e.explanation)}</div>
      </li>`;
    })
    .join("");

  const meta = result.meta || {};
  container.innerHTML = `
    <div class="score-box">
      <span class="num">${escapeHtml(result.total_score)}</span>
      <span>/ ${escapeHtml(result.max_total_score)}</span>
    </div>
    <p class="muted">模型：${escapeHtml(meta.model || "")} · 评分时间：${escapeHtml(fmtDate(meta.scored_at))}</p>
    <div class="subscores">${subs}</div>
    <div class="block">
      <h3>总评</h3>
      <p>${escapeHtml(result.overall_comment || "")}</p>
    </div>
    <div class="block">
      <h3>改写示例（德语）</h3>
      <pre>${escapeHtml(result.rewrite_example || "")}</pre>
    </div>
    <div class="block">
      <h3>问题与修改建议（按行文顺序）</h3>
      <ul class="errors">${errors || "<li>无明显逐条问题</li>"}</ul>
    </div>
  `;
  container.hidden = false;
}

/* ---------------- 我的历史 ---------------- */

async function loadHistory() {
  if (!state.me) {
    $("history-list").innerHTML = '<div class="empty">请先登录后查看历史记录。</div>';
    return;
  }
  try {
    const data = await api(
      `/api/history?page=${state.historyPage}&page_size=${state.historyPageSize}`
    );
    const list = $("history-list");
    if (!data.items.length) {
      list.innerHTML = '<div class="empty">暂无历史记录，去「开始评估」写一篇吧。</div>';
    } else {
      list.innerHTML = data.items
        .map(
          (item) => `<div class="history-item">
            <div class="main" data-id="${item.id}">
              <div class="title">${escapeHtml(item.task_text || "（无题目）")}</div>
              <div class="meta">${escapeHtml(TEIL_LABELS[item.teil] || item.teil)} · ${escapeHtml(fmtDate(item.created_at))}${item.model ? " · " + escapeHtml(item.model) : ""}</div>
            </div>
            <span class="score">${item.total_score}/${item.max_total_score}</span>
            <button class="btn small ghost act-detail" data-id="${item.id}">查看</button>
            <button class="btn small ghost act-export" data-id="${item.id}">导出</button>
            <button class="btn small danger act-delete" data-id="${item.id}">删除</button>
          </div>`
        )
        .join("");
      list.querySelectorAll(".main").forEach((el) => {
        el.addEventListener("click", () => openHistoryDetail(el.dataset.id));
      });
      list.querySelectorAll(".act-detail").forEach((el) => {
        el.addEventListener("click", () => openHistoryDetail(el.dataset.id));
      });
      list.querySelectorAll(".act-export").forEach((el) => {
        el.addEventListener("click", () => download(`/api/history/${el.dataset.id}/export.txt`));
      });
      list.querySelectorAll(".act-delete").forEach((el) => {
        el.addEventListener("click", () => deleteHistory(el.dataset.id));
      });
    }
    const pages = Math.max(1, Math.ceil(data.total / state.historyPageSize));
    $("history-page").textContent = `第 ${data.page} / ${pages} 页（共 ${data.total} 条）`;
    $("history-prev").disabled = data.page <= 1;
    $("history-next").disabled = data.page >= pages;
  } catch (err) {
    if (err.status === 401) {
      $("history-list").innerHTML = '<div class="empty">请先登录后查看历史记录。</div>';
      openLogin();
    } else {
      $("history-list").innerHTML = `<div class="empty">历史加载失败：${escapeHtml(err.message)}</div>`;
    }
  }
}

async function openHistoryDetail(id) {
  try {
    const item = await api(`/api/history/${id}`);
    $("detail-title").textContent = "历史记录详情";
    const body = $("detail-body");
    body.innerHTML = `
      <div class="block essay"><h3>题目</h3><pre>${escapeHtml(item.task_text)}</pre></div>
      <div class="block essay"><h3>作文</h3><pre>${escapeHtml(item.essay_text)}</pre></div>
      <div id="detail-result" class="block"></div>
    `;
    renderResult(item.result, $("detail-result"));
    $("detail-modal").hidden = false;
  } catch (err) {
    if (err.status === 401) openLogin();
    else toast(err.message, "error");
  }
}

async function deleteHistory(id) {
  if (!window.confirm("确定删除这条历史记录？（后台数据仍会保留）")) return;
  try {
    await api(`/api/history/${id}`, { method: "DELETE" });
    toast("已删除记录", "ok");
    loadHistory();
  } catch (err) {
    toast(err.message, "error");
  }
}

function download(url) {
  const a = document.createElement("a");
  a.href = url;
  document.body.appendChild(a);
  a.click();
  a.remove();
}

/* ---------------- 后台 ---------------- */

async function loadAdminStats() {
  try {
    const stats = await api("/api/admin/stats");
    $("admin-stats").innerHTML = [
      ["注册用户数", stats.user_count],
      ["评估总数", stats.evaluation_count],
      ["人均评估次数", stats.avg_evaluations_per_user],
      ["额度耗尽用户数", stats.quota_exhausted_users],
      ["平均总分", stats.avg_total_score],
    ]
      .map(
        ([label, num]) =>
          `<div class="stat-card"><div class="num">${escapeHtml(num)}</div><div class="label">${label}</div></div>`
      )
      .join("");
  } catch (err) {
    if (err.status === 401) openLogin();
    else toast(err.message, "error");
  }
}

function adminFilters() {
  const params = new URLSearchParams();
  const fields = {
    email: $("f-email").value.trim(),
    teil: $("f-teil").value,
    model: $("f-model").value.trim(),
    min_score: $("f-min").value,
    max_score: $("f-max").value,
    date_from: $("f-from").value,
    date_to: $("f-to").value,
  };
  Object.entries(fields).forEach(([key, value]) => {
    if (value !== "") params.set(key, value);
  });
  return params;
}

async function loadAdminTable() {
  try {
    const params = adminFilters();
    params.set("page", state.adminPage);
    params.set("page_size", state.adminPageSize);
    const data = await api(`/api/admin/evaluations?${params.toString()}`);
    state.adminItems = data.items || [];
    const tbody = $("admin-tbody");
    if (!data.items.length) {
      tbody.innerHTML = '<tr><td colspan="10" class="empty">无匹配记录</td></tr>';
    } else {
      tbody.innerHTML = data.items
        .map(
          (row) => `<tr>
            <td title="${escapeHtml(row.id)}">${escapeHtml(row.id.slice(0, 8))}</td>
            <td>${escapeHtml(row.user_email)}</td>
            <td>${escapeHtml(TEIL_LABELS[row.teil] || row.teil)}</td>
            <td><span class="tag-status ${row.status}">${escapeHtml(row.status)}</span></td>
            <td>${escapeHtml(row.model || "-")}</td>
            <td class="num">${row.total_score ?? "-"}/${row.max_total_score ?? "-"}</td>
            <td title="${escapeHtml(row.subscores)}">${escapeHtml((row.subscores || "").slice(0, 30))}${(row.subscores || "").length > 30 ? "…" : ""}</td>
            <td class="num">${fmtDuration(row.duration_ms)}</td>
            <td>${escapeHtml(fmtDate(row.created_at))}</td>
            <td><button class="btn small ghost admin-detail" data-id="${row.id}">查看</button></td>
          </tr>`
        )
        .join("");
      tbody.querySelectorAll(".admin-detail").forEach((el) => {
        el.addEventListener("click", () => openAdminDetail(el.dataset.id));
      });
    }
    const pages = Math.max(1, Math.ceil(data.total / state.adminPageSize));
    $("admin-page").textContent = `第 ${data.page} / ${pages} 页（共 ${data.total} 条）`;
    $("admin-prev").disabled = data.page <= 1;
    $("admin-next").disabled = data.page >= pages;
  } catch (err) {
    if (err.status === 401) openLogin();
    else toast(err.message, "error");
  }
}

function openAdminDetail(id) {
  const row = state.adminItems.find((r) => r.id === id);
  if (!row) {
    toast("记录不存在或已不在当前筛选结果中", "error");
    return;
  }
  $("detail-title").textContent = `后台记录 ${row.id.slice(0, 8)}`;
  $("detail-body").innerHTML = `
    <p class="muted">用户：${escapeHtml(row.user_email)} · 题型：${escapeHtml(TEIL_LABELS[row.teil] || row.teil)} · 模型：${escapeHtml(row.model || "-")} · 状态：${escapeHtml(row.status)} · ${escapeHtml(fmtDate(row.created_at))}</p>
    <div class="block essay"><h3>题目</h3><pre>${escapeHtml(row.task_text)}</pre></div>
    <div class="block essay"><h3>作文</h3><pre>${escapeHtml(row.essay_text)}</pre></div>
    <div id="admin-detail-result" class="block"></div>
  `;
  const box = $("admin-detail-result");
  if (row.total_score != null) {
    box.innerHTML = `<div class="score-box"><span class="num">${escapeHtml(row.total_score)}</span><span>/ ${escapeHtml(row.max_total_score)}</span></div>
      <p>四维分项：${escapeHtml(row.subscores)}</p>
      <p class="muted">耗时 ${fmtDuration(row.duration_ms)}${row.cost_est != null ? ` · 成本估算 ¥${row.cost_est}` : ""}</p>`;
  } else if (row.status === "failed") {
    box.innerHTML = `<p class="status error">评估失败：${escapeHtml(row.error || "-")}</p>`;
  }
  $("detail-modal").hidden = false;
}

function exportCsv() {
  const params = adminFilters();
  download(`/api/admin/evaluations/export.csv?${params.toString()}`);
}

/* ---------------- 事件绑定与初始化 ---------------- */

function bindEvents() {
  document.querySelectorAll("[data-nav]").forEach((el) => {
    el.addEventListener("click", () => {
      const name = el.dataset.nav;
      if (name === "eval" && !state.me) {
        showView("eval");
        return;
      }
      showView(name);
    });
  });

  $("login-btn").addEventListener("click", () => openLogin());
  $("eval-login-btn").addEventListener("click", () => openLogin());
  $("logout-btn").addEventListener("click", logout);
  $("login-close").addEventListener("click", closeLogin);
  $("login-modal").addEventListener("click", (e) => {
    if (e.target === $("login-modal")) closeLogin();
  });
  $("detail-modal").addEventListener("click", (e) => {
    if (e.target === $("detail-modal")) $("detail-modal").hidden = true;
  });
  $("detail-close").addEventListener("click", () => {
    $("detail-modal").hidden = true;
  });
  $("tab-login").addEventListener("click", () => setAuthMode("login"));
  $("tab-register").addEventListener("click", () => setAuthMode("register"));
  $("login-toggle").addEventListener("click", () => {
    const show = $("login-password").type === "password";
    $("login-password").type = show ? "text" : "password";
    $("login-confirm").type = show ? "text" : "password";
    $("login-toggle").textContent = show ? "隐藏" : "显示";
  });
  $("login-submit").addEventListener("click", submitLogin);
  $("login-password").addEventListener("keydown", (e) => {
    if (e.key === "Enter") submitLogin();
  });

  $("btn-evaluate").addEventListener("click", submitEvaluation);
  $("btn-clear").addEventListener("click", () => {
    $("task").value = "";
    $("essay").value = "";
    $("file").value = "";
    updateEssayWords();
    $("result").hidden = true;
    $("result-actions").hidden = true;
    $("result-empty").hidden = false;
  });
  $("btn-export-eval").addEventListener("click", () => {
    if (state.lastResultId) download(`/api/history/${state.lastResultId}/export.txt`);
  });
  $("essay").addEventListener("input", updateEssayWords);
  $("file").addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    $("essay").value = await file.text();
    updateEssayWords();
    toast("已载入文件内容");
  });

  $("history-refresh").addEventListener("click", () => loadHistory());
  $("history-prev").addEventListener("click", () => {
    state.historyPage = Math.max(1, state.historyPage - 1);
    loadHistory();
  });
  $("history-next").addEventListener("click", () => {
    state.historyPage += 1;
    loadHistory();
  });

  $("admin-query").addEventListener("click", () => {
    state.adminPage = 1;
    loadAdminTable();
  });
  $("admin-reset").addEventListener("click", () => {
    ["f-email", "f-model", "f-min", "f-max", "f-from", "f-to"].forEach((id) => {
      $(id).value = "";
    });
    $("f-teil").value = "";
    state.adminPage = 1;
    loadAdminTable();
  });
  $("admin-export").addEventListener("click", exportCsv);
  $("admin-prev").addEventListener("click", () => {
    state.adminPage = Math.max(1, state.adminPage - 1);
    loadAdminTable();
  });
  $("admin-next").addEventListener("click", () => {
    state.adminPage += 1;
    loadAdminTable();
  });
}

async function init() {
  bindEvents();
  updateEssayWords();
  await loadMe();
  showView("home");
}

document.addEventListener("DOMContentLoaded", init);
