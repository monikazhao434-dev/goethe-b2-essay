import type { EvaluationResult } from "../types";

const TYPE_LABELS: Record<string, string> = {
  grammar: "语法",
  vocabulary: "词汇",
  structure: "结构/句法",
  content: "内容",
  register: "语域",
  pragmatics: "语用/自然度",
  other: "其他",
};

function fmtDate(iso?: string) {
  if (!iso) return "";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString("zh-CN", { hour12: false });
}

export default function ResultView({ result }: { result: EvaluationResult }) {
  return (
    <div>
      <div className="score-box">
        <span className="num">{result.total_score}</span>
        <span>/ {result.max_total_score}</span>
      </div>
      <p className="muted">
        模型：{result.meta?.model || ""} · 评分时间：{fmtDate(result.meta?.scored_at)}
      </p>
      <div className="subscores">
        {(result.subscores || []).map((s) => (
          <div className="subscore-item" key={s.dimension}>
            <div className="dim">
              {s.dimension}：{s.score}/{s.max_score}
            </div>
            <div className="cmt">{s.comment || ""}</div>
          </div>
        ))}
      </div>
      <div className="block">
        <h3>总评</h3>
        <p>{result.overall_comment || ""}</p>
      </div>
      <div className="block">
        <h3>改写示例（德语）</h3>
        <pre>{result.rewrite_example || ""}</pre>
      </div>
      <div className="block">
        <h3>问题与修改建议（按行文顺序）</h3>
        <ul className="errors">
          {(result.errors || []).length === 0 ? (
            <li>无明显逐条问题</li>
          ) : (
            (result.errors || []).map((e, i) => (
              <li key={i}>
                <span className="tag">{TYPE_LABELS[e.type] || e.type || "其他"}</span>
                <div>
                  <strong>原文：</strong>
                  {e.original}
                </div>
                <div>
                  <strong>建议：</strong>
                  {e.suggestion}
                </div>
                <div>
                  <strong>说明：</strong>
                  {e.explanation}
                </div>
              </li>
            ))
          )}
        </ul>
      </div>
    </div>
  );
}
