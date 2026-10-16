import type { EvaluationResult } from "../types";
import ResultView from "./ResultView";

interface DetailModalProps {
  title: string;
  subtitle?: string;
  taskText: string;
  essayText: string;
  result?: EvaluationResult | null;
  error?: string | null;
  onClose: () => void;
}

export default function DetailModal({
  title,
  subtitle,
  taskText,
  essayText,
  result,
  error,
  onClose,
}: DetailModalProps) {
  return (
    <div
      className="modal-backdrop"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="modal wide">
        <div className="head-row">
          <h2>{title}</h2>
          <button className="btn small ghost" onClick={onClose}>
            关闭
          </button>
        </div>
        {subtitle && <p className="muted">{subtitle}</p>}
        <div className="block essay">
          <h3>题目</h3>
          <pre>{taskText}</pre>
        </div>
        <div className="block essay">
          <h3>作文</h3>
          <pre>{essayText}</pre>
        </div>
        <div className="block">
          {result ? <ResultView result={result} /> : <p className="status error">{error || "无结果"}</p>}
        </div>
      </div>
    </div>
  );
}
