export interface Quota {
  total_free: number;
  used_free: number;
  remaining: number;
}

export interface Me {
  email: string;
  masked_email: string;
  is_admin: boolean;
  quota: Quota;
  created_at: string | null;
}

export interface Subscore {
  dimension: string;
  score: number;
  max_score: number;
  comment: string;
}

export interface EssayError {
  type: string;
  original: string;
  suggestion: string;
  explanation: string;
}

export interface EvaluationResult {
  total_score: number;
  max_total_score: number;
  subscores: Subscore[];
  overall_comment: string;
  rewrite_example: string;
  errors: EssayError[];
  meta: { exam_level: string; task_title: string; model: string; scored_at: string };
}

export type TaskStatus = "queued" | "running" | "succeeded" | "failed";

export interface TaskPayload {
  id: string;
  teil: string;
  provider: string;
  status: TaskStatus;
  error: string | null;
  created_at: string;
  result: EvaluationResult | null;
}

export interface HistoryItem {
  id: string;
  task_text: string;
  teil: string;
  total_score: number | null;
  max_total_score: number | null;
  model: string | null;
  created_at: string;
}

export interface HistoryDetail {
  id: string;
  teil: string;
  provider: string;
  model: string | null;
  task_text: string;
  essay_text: string;
  result: EvaluationResult | null;
  duration_ms: number | null;
  cost_est: number | null;
  created_at: string;
}

export interface AdminStats {
  user_count: number;
  evaluation_count: number;
  avg_evaluations_per_user: number;
  quota_exhausted_users: number;
  avg_total_score: number;
  score_distribution: { range: string; count: number }[];
}

export interface AdminRow {
  id: string;
  user_email: string;
  teil: string;
  status: string;
  model: string | null;
  task_text: string;
  essay_text: string;
  total_score: number | null;
  max_total_score: number | null;
  subscores: string;
  duration_ms: number | null;
  cost_est: number | null;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  total_tokens: number | null;
  error: string | null;
  created_at: string;
}
