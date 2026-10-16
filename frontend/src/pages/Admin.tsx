import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, ApiError } from "../api";
import type { AdminRow, AdminStats } from "../types";
import { useApp } from "../App";
import DetailModal from "../components/DetailModal";

const TEIL_LABELS: Record<string, string> = { teil1: "Teil 1 论坛帖", teil2: "Teil 2 正式邮件" };
const PAGE_SIZE = 20;

interface Filters {
  email: string;
  teil: string;
  model: string;
  min_score: string;
  max_score: string;
  date_from: string;
  date_to: string;
}

const EMPTY_FILTERS: Filters = {
  email: "",
  teil: "",
  model: "",
  min_score: "",
  max_score: "",
  date_from: "",
  date_to: "",
};

function fmtDate(iso: string) {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString("zh-CN", { hour12: false });
}

function fmtDuration(ms: number | null) {
  if (ms == null) return "-";
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)}s` : `${ms}ms`;
}

export default function Admin() {
  const { me } = useApp();
  const queryClient = useQueryClient();
  const [filters, setFilters] = useState<Filters>(EMPTY_FILTERS);
  const [page, setPage] = useState(1);
  const [fbPage, setFbPage] = useState(1);
  const [detail, setDetail] = useState<AdminRow | null>(null);

  const statsQuery = useQuery({
    queryKey: ["admin-stats"],
    queryFn: () => api<AdminStats>("/api/admin/stats"),
    enabled: !!me?.is_admin,
  });

  const params = new URLSearchParams();
  Object.entries(filters).forEach(([key, value]) => {
    if (value !== "") params.set(key, value);
  });
  params.set("page", String(page));
  params.set("page_size", String(PAGE_SIZE));

  const listQuery = useQuery({
    queryKey: ["admin-list", filters, page],
    queryFn: () =>
      api<{ items: AdminRow[]; page: number; total: number }>(
        `/api/admin/evaluations?${params.toString()}`,
      ),
    enabled: !!me?.is_admin,
  });

  const feedbackQuery = useQuery({
    queryKey: ["admin-feedbacks", fbPage],
    queryFn: () =>
      api<{ items: { id: string; email: string | null; content: string; created_at: string }[]; page: number; total: number }>(
        `/api/admin/feedbacks?page=${fbPage}&page_size=${PAGE_SIZE}`,
      ),
    enabled: !!me?.is_admin,
  });

  const deleteFeedback = useMutation({
    mutationFn: (id: string) => api(`/api/admin/feedbacks/${id}`, { method: "DELETE" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["admin-feedbacks"] }),
  });

  if (!me?.is_admin) {
    return <div className="notice">无权访问后台（需要管理员账号）。</div>;
  }

  const stats = statsQuery.data;
  const data = listQuery.data;
  const pages = Math.max(1, Math.ceil((data?.total || 0) / PAGE_SIZE));

  const update = (key: keyof Filters, value: string) =>
    setFilters((prev) => ({ ...prev, [key]: value }));

  const exportCsv = () => {
    const a = document.createElement("a");
    a.href = `/api/admin/evaluations/export.csv?${params.toString()}`;
    document.body.appendChild(a);
    a.click();
    a.remove();
  };

  return (
    <>
      <div className="stats-grid">
        {[
          ["注册用户数", stats?.user_count],
          ["评估总数", stats?.evaluation_count],
          ["人均评估次数", stats?.avg_evaluations_per_user],
          ["额度耗尽用户数", stats?.quota_exhausted_users],
          ["平均总分", stats?.avg_total_score],
        ].map(([label, num]) => (
          <div className="stat-card" key={label as string}>
            <div className="num">{num ?? "-"}</div>
            <div className="label">{label}</div>
          </div>
        ))}
      </div>

      {stats && (
        <div className="panel">
          <h2>评分分布</h2>
          <div style={{ width: "100%", height: 240 }}>
            <ResponsiveContainer>
              <BarChart data={stats.score_distribution} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="range" />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="count" name="篇数" fill="#0f5c4c" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      <div className="panel">
        <div className="head-row">
          <h2>全量评估记录</h2>
          <button className="btn small" onClick={exportCsv}>
            导出 CSV
          </button>
        </div>
        <div className="filters">
          <input
            placeholder="用户邮箱（模糊）"
            value={filters.email}
            onChange={(e) => update("email", e.target.value)}
          />
          <select value={filters.teil} onChange={(e) => update("teil", e.target.value)}>
            <option value="">全部题型</option>
            <option value="teil1">Teil 1</option>
            <option value="teil2">Teil 2</option>
          </select>
          <input
            placeholder="模型"
            value={filters.model}
            onChange={(e) => update("model", e.target.value)}
          />
          <input
            type="number"
            step="0.5"
            placeholder="最低分"
            value={filters.min_score}
            onChange={(e) => update("min_score", e.target.value)}
          />
          <input
            type="number"
            step="0.5"
            placeholder="最高分"
            value={filters.max_score}
            onChange={(e) => update("max_score", e.target.value)}
          />
          <input
            type="date"
            title="开始日期"
            value={filters.date_from}
            onChange={(e) => update("date_from", e.target.value)}
          />
          <input
            type="date"
            title="结束日期"
            value={filters.date_to}
            onChange={(e) => update("date_to", e.target.value)}
          />
          <button className="btn small" onClick={() => setPage(1)}>
            查询
          </button>
          <button
            className="btn small ghost"
            onClick={() => {
              setFilters(EMPTY_FILTERS);
              setPage(1);
            }}
          >
            重置
          </button>
        </div>

        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>记录ID</th>
                <th>用户</th>
                <th>题型</th>
                <th>状态</th>
                <th>模型</th>
                <th>总分</th>
                <th>四维分项</th>
                <th>耗时</th>
                <th>Token(入/出)</th>
                <th>时间</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {listQuery.isError && (
                <tr>
                  <td colSpan={11} className="empty">
                    加载失败：
                    {listQuery.error instanceof ApiError ? listQuery.error.message : "请稍后重试"}
                  </td>
                </tr>
              )}
              {data && data.items.length === 0 && (
                <tr>
                  <td colSpan={11} className="empty">
                    无匹配记录
                  </td>
                </tr>
              )}
              {(data?.items || []).map((row) => (
                <tr key={row.id}>
                  <td title={row.id}>{row.id.slice(0, 8)}</td>
                  <td>{row.user_email}</td>
                  <td>{TEIL_LABELS[row.teil] || row.teil}</td>
                  <td>
                    <span className={`tag-status ${row.status}`}>{row.status}</span>
                  </td>
                  <td>{row.model || "-"}</td>
                  <td className="num">
                    {row.total_score ?? "-"}/{row.max_total_score ?? "-"}
                  </td>
                  <td title={row.subscores}>
                    {(row.subscores || "").slice(0, 30)}
                    {(row.subscores || "").length > 30 ? "…" : ""}
                  </td>
                  <td className="num">{fmtDuration(row.duration_ms)}</td>
                  <td className="num">
                    {row.prompt_tokens != null ? `${row.prompt_tokens}/${row.completion_tokens}` : "-"}
                  </td>
                  <td>{fmtDate(row.created_at)}</td>
                  <td>
                    <button className="btn small ghost" onClick={() => setDetail(row)}>
                      查看
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {data && data.total > 0 && (
          <div className="pager">
            <button className="btn small ghost" disabled={page <= 1} onClick={() => setPage(page - 1)}>
              上一页
            </button>
            <span className="muted">
              第 {page} / {pages} 页（共 {data.total} 条）
            </span>
            <button
              className="btn small ghost"
              disabled={page >= pages}
              onClick={() => setPage(page + 1)}
            >
              下一页
            </button>
          </div>
        )}
      </div>

      {detail && (
        <DetailModal
          title={`后台记录 ${detail.id.slice(0, 8)}`}
          subtitle={`用户：${detail.user_email} · 题型：${TEIL_LABELS[detail.teil] || detail.teil} · 模型：${detail.model || "-"} · 状态：${detail.status}`}
          taskText={detail.task_text}
          essayText={detail.essay_text}
          result={null}
          error={detail.error || "该记录无评分结果"}
          onClose={() => setDetail(null)}
        />
      )}

      <div className="panel">
        <div className="head-row">
          <h2>用户反馈</h2>
          <button className="btn small ghost" onClick={() => feedbackQuery.refetch()}>
            刷新
          </button>
        </div>
        {feedbackQuery.data?.items.length === 0 && <div className="empty">暂无反馈。</div>}
        <div className="history-list">
          {(feedbackQuery.data?.items || []).map((item) => (
            <div className="history-item" key={item.id}>
              <div className="main">
                <div className="title">{item.content}</div>
                <div className="meta">
                  {item.email || "未留邮箱"} · {fmtDate(item.created_at)}
                </div>
              </div>
              <button
                className="btn small danger"
                onClick={() => {
                  if (window.confirm("确定删除这条反馈？")) deleteFeedback.mutate(item.id);
                }}
              >
                删除
              </button>
            </div>
          ))}
        </div>
        {feedbackQuery.data && feedbackQuery.data.total > 0 && (
          <div className="pager">
            <button
              className="btn small ghost"
              disabled={fbPage <= 1}
              onClick={() => setFbPage(fbPage - 1)}
            >
              上一页
            </button>
            <span className="muted">
              第 {fbPage} / {Math.max(1, Math.ceil(feedbackQuery.data.total / PAGE_SIZE))} 页（共{" "}
              {feedbackQuery.data.total} 条）
            </span>
            <button
              className="btn small ghost"
              disabled={fbPage >= Math.max(1, Math.ceil(feedbackQuery.data.total / PAGE_SIZE))}
              onClick={() => setFbPage(fbPage + 1)}
            >
              下一页
            </button>
          </div>
        )}
      </div>
    </>
  );
}
