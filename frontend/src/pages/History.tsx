import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "../api";
import type { HistoryDetail, HistoryItem } from "../types";
import { useApp } from "../App";
import DetailModal from "../components/DetailModal";

const TEIL_LABELS: Record<string, string> = { teil1: "Teil 1 论坛帖", teil2: "Teil 2 正式邮件" };
const PAGE_SIZE = 20;

function fmtDate(iso: string) {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString("zh-CN", { hour12: false });
}

export default function History() {
  const { me, openLogin, toast } = useApp();
  const queryClient = useQueryClient();
  const [page, setPage] = useState(1);
  const [detailId, setDetailId] = useState<string | null>(null);

  const listQuery = useQuery({
    queryKey: ["history", page],
    queryFn: () =>
      api<{ items: HistoryItem[]; page: number; total: number }>(
        `/api/history?page=${page}&page_size=${PAGE_SIZE}`,
      ),
    enabled: !!me,
  });

  const detailQuery = useQuery({
    queryKey: ["history-detail", detailId],
    queryFn: () => api<HistoryDetail>(`/api/history/${detailId}`),
    enabled: !!detailId,
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => api(`/api/history/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      toast("已删除记录", "ok");
      queryClient.invalidateQueries({ queryKey: ["history"] });
    },
    onError: (err) => toast(err instanceof Error ? err.message : "删除失败", "error"),
  });

  if (!me) {
    return (
      <div className="panel">
        <div className="empty">请先登录后查看历史记录。</div>
        <div className="row">
          <button className="btn primary" onClick={openLogin}>
            去登录
          </button>
        </div>
      </div>
    );
  }

  const data = listQuery.data;
  const pages = Math.max(1, Math.ceil((data?.total || 0) / PAGE_SIZE));

  return (
    <div className="panel">
      <div className="head-row">
        <h2>我的历史</h2>
        <button className="btn small ghost" onClick={() => listQuery.refetch()}>
          刷新
        </button>
      </div>
      {listQuery.isLoading && <div className="empty">加载中…</div>}
      {listQuery.isError && (
        <div className="empty">
          历史加载失败：
          {listQuery.error instanceof ApiError ? listQuery.error.message : "请稍后重试"}
        </div>
      )}
      {data && data.items.length === 0 && (
        <div className="empty">暂无历史记录，去「开始评估」写一篇吧。</div>
      )}
      <div className="history-list">
        {(data?.items || []).map((item) => (
          <div className="history-item" key={item.id}>
            <div className="main" onClick={() => setDetailId(item.id)}>
              <div className="title">{item.task_text || "（无题目）"}</div>
              <div className="meta">
                {TEIL_LABELS[item.teil] || item.teil} · {fmtDate(item.created_at)}
                {item.model ? ` · ${item.model}` : ""}
              </div>
            </div>
            <span className="score">
              {item.total_score}/{item.max_total_score}
            </span>
            <button className="btn small ghost" onClick={() => setDetailId(item.id)}>
              查看
            </button>
            <button
              className="btn small ghost"
              onClick={() => {
                const a = document.createElement("a");
                a.href = `/api/history/${item.id}/export.txt`;
                document.body.appendChild(a);
                a.click();
                a.remove();
              }}
            >
              导出
            </button>
            <button
              className="btn small danger"
              onClick={() => {
                if (window.confirm("确定删除这条历史记录？（后台数据仍会保留）")) {
                  deleteMutation.mutate(item.id);
                }
              }}
            >
              删除
            </button>
          </div>
        ))}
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

      {detailQuery.data && (
        <DetailModal
          title="历史记录详情"
          taskText={detailQuery.data.task_text}
          essayText={detailQuery.data.essay_text}
          result={detailQuery.data.result}
          onClose={() => setDetailId(null)}
        />
      )}
    </div>
  );
}
