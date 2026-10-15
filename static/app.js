let currentResult = null;
let currentTask = "";
let currentEssay = "";

const TYPE_LABELS = {
  grammar: "语法",
  vocabulary: "词汇",
  structure: "结构/句法",
  content: "内容",
  register: "语域",
  pragmatics: "语用/自然度",
  other: "其他",
};

const $ = (id) => document.getElementById(id);

$("file").addEventListener("change", async (e) => {
  const file = e.target.files?.[0];
  if (!file) return;
  const text = await file.text();
  $("essay").value = text;
});

$("clear-task").addEventListener("click", () => {
  $("task").value = "";
  $("task").focus();
});

$("clear-essay").addEventListener("click", () => {
  $("essay").value = "";
  $("essay").focus();
});

$("btn-clear-all").addEventListener("click", () => {
  $("task").value = "";
  $("essay").value = "";
  $("file").value = "";
  setStatus("已清空输入");
});

$("btn-evaluate").addEventListener("click", async () => {
  const task_text = $("task").value.trim();
  const essay_text = $("essay").value.trim();
  const teil =
    document.querySelector('input[name="teil"]:checked')?.value || "teil1";
  const provider =
    document.querySelector('input[name="provider"]:checked')?.value || "deepseek";
  if (!task_text || !essay_text) {
    setStatus("请填写题目和作文", true);
    return;
  }

  const modelName = provider === "gpt" ? "GPT-5.6 Sol" : "DeepSeek";
  setStatus(`正在调用 ${modelName} 评估…`);
  $("btn-evaluate").disabled = true;
  try {
    const res = await fetch("/api/evaluate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ task_text, essay_text, teil, provider }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const detail = data.detail;
      const msg =
        typeof detail === "string"
          ? detail
          : Array.isArray(detail)
            ? detail.map((d) => d.msg || JSON.stringify(d)).join("; ")
            : data.message || `请求失败 ${res.status}`;
      throw new Error(msg);
    }
    currentResult = data.result;
    currentTask = task_text;
    currentEssay = essay_text;
    renderResult(currentResult);
    $("btn-export").disabled = false;
    setStatus(`完成：${currentResult.total_score}/${currentResult.max_total_score}`);
    loadHistory();
  } catch (err) {
    setStatus(err.message || String(err), true);
  } finally {
    $("btn-evaluate").disabled = false;
  }
});

$("btn-export").addEventListener("click", () => {
  if (!currentResult) return;
  const text = formatReadableReport(currentResult, currentTask, currentEssay);
  const blob = new Blob([text], { type: "text/plain;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `歌德B2评估报告-${Date.now()}.txt`;
  a.click();
  URL.revokeObjectURL(a.href);
});

function setStatus(msg, isError = false) {
  const el = $("status");
  el.textContent = msg;
  el.classList.toggle("error", isError);
}

function formatReadableReport(r, taskText = "", essayText = "") {
  const meta = r.meta || {};
  const lines = [];
  lines.push("歌德 B2 作文评估报告");
  lines.push("========================================");
  lines.push(`考试级别：${meta.exam_level || "Goethe B2"}`);
  lines.push(`模型：${meta.model || ""}`);
  lines.push(`评分时间：${meta.scored_at || ""}`);
  if (meta.task_title) lines.push(`题目标题：${meta.task_title}`);
  lines.push("");
  lines.push(`总分：${r.total_score} / ${r.max_total_score}`);
  lines.push("");
  lines.push("【分项得分】");
  for (const s of r.subscores || []) {
    lines.push(`- ${s.dimension}：${s.score}/${s.max_score}`);
    if (s.comment) lines.push(`  说明：${s.comment}`);
  }
  lines.push("");
  lines.push("【总评】");
  lines.push(r.overall_comment || "（无）");
  lines.push("");
  lines.push("【改写示例（德语）】");
  lines.push(r.rewrite_example || "（无）");
  lines.push("");
  lines.push("【问题与修改建议】（按行文顺序）");
  const errors = r.errors || [];
  if (!errors.length) {
    lines.push("（无明显逐条问题）");
  } else {
    errors.forEach((e, i) => {
      const label = TYPE_LABELS[e.type] || e.type || "其他";
      lines.push(`${i + 1}. [${label}]`);
      lines.push(`   原文：${e.original || ""}`);
      lines.push(`   建议：${e.suggestion || ""}`);
      lines.push(`   说明：${e.explanation || ""}`);
    });
  }
  if (taskText.trim()) {
    lines.push("");
    lines.push("【写作题目】");
    lines.push(taskText.trim());
  }
  if (essayText.trim()) {
    lines.push("");
    lines.push("【原文作文】");
    lines.push(essayText.trim());
  }
  lines.push("");
  lines.push("（本报告为练习参考，非官方成绩。）");
  return lines.join("\n");
}

function renderResult(r) {
  $("result-empty").classList.add("hidden");
  const box = $("result");
  box.classList.remove("hidden");

  const subs = (r.subscores || [])
    .map(
      (s) => `<div class="subscore-item">
        <div class="dim">${escapeHtml(s.dimension)}：${s.score}/${s.max_score}</div>
        <div class="cmt">${escapeHtml(s.comment || "")}</div>
      </div>`
    )
    .join("");

  const errors = (r.errors || [])
    .map((e) => {
      const label = TYPE_LABELS[e.type] || e.type;
      return `<li>
        <span class="tag">${escapeHtml(label)}</span>
        <div><strong>原文：</strong>${escapeHtml(e.original)}</div>
        <div><strong>建议：</strong>${escapeHtml(e.suggestion)}</div>
        <div><strong>说明：</strong>${escapeHtml(e.explanation)}</div>
      </li>`;
    })
    .join("");

  const meta = r.meta || {};
  box.innerHTML = `
    <div class="score-box">
      <span class="num">${r.total_score}</span>
      <span>/ ${r.max_total_score}</span>
    </div>
    <p class="empty" style="padding-top:0">模型：${escapeHtml(meta.model || "")}</p>
    <div class="subscores">${subs}</div>
    <div class="block">
      <h3>总评</h3>
      <p>${escapeHtml(r.overall_comment || "")}</p>
    </div>
    <div class="block">
      <h3>改写示例（德语）</h3>
      <pre>${escapeHtml(r.rewrite_example || "")}</pre>
    </div>
    <div class="block">
      <h3>问题与修改建议（按行文顺序）</h3>
      <ul class="errors">${errors || "<li>无明显逐条问题</li>"}</ul>
    </div>
  `;
}

async function loadHistory() {
  const ul = $("history");
  try {
    const res = await fetch("/api/history");
    const items = await res.json();
    if (!items.length) {
      ul.innerHTML = "<li class='empty'>暂无记录</li>";
      return;
    }
    ul.innerHTML = items
      .map(
        (i) => `<li class="history-item">
          <button type="button" class="load-btn" data-id="${i.id}">
            <div>${escapeHtml(i.task_text || "(无题目)")}</div>
            <div class="meta">${escapeHtml(i.created_at)} · ${i.total_score}/${i.max_total_score}${i.model ? " · " + escapeHtml(i.model) : ""}</div>
          </button>
          <button type="button" class="del-btn" data-del="${i.id}" title="删除" aria-label="删除记录">×</button>
        </li>`
      )
      .join("");

    ul.querySelectorAll("button.load-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const res = await fetch(`/api/history/${btn.dataset.id}`);
        if (!res.ok) return;
        const item = await res.json();
        $("task").value = item.task_text;
        $("essay").value = item.essay_text;
        currentResult = item.result_json;
        currentTask = item.task_text;
        currentEssay = item.essay_text;
        renderResult(currentResult);
        $("btn-export").disabled = false;
        setStatus("已载入历史记录");
      });
    });

    ul.querySelectorAll("button.del-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        if (!confirm("确定删除这条历史记录？")) return;
        const res = await fetch(`/api/history/${btn.dataset.del}`, { method: "DELETE" });
        if (!res.ok) {
          setStatus("删除失败", true);
          return;
        }
        setStatus("已删除历史记录");
        loadHistory();
      });
    });
  } catch {
    ul.innerHTML = "<li class='empty'>历史加载失败</li>";
  }
}

function escapeHtml(s) {
  return String(s)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

loadHistory();
