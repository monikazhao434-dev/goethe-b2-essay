import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, ApiError } from "../api";
import type { TaskPayload } from "../types";
import { useApp } from "../App";
import ResultView from "../components/ResultView";

const evalSchema = z.object({
  teil: z.enum(["teil1", "teil2"]),
  task_text: z.string().min(1, "请填写题目"),
  essay_text: z.string().min(1, "请填写作文"),
});

type EvalForm = z.infer<typeof evalSchema>;

export default function Eval() {
  const { me, openLogin, toast, refreshMe } = useApp();
  const [taskId, setTaskId] = useState<string | null>(null);
  const [elapsed, setElapsed] = useState(0);
  const [startedAt, setStartedAt] = useState(0);

  const {
    register,
    handleSubmit,
    watch,
    reset,
    formState: { errors },
  } = useForm<EvalForm>({
    resolver: zodResolver(evalSchema),
    defaultValues: { teil: "teil1", task_text: "", essay_text: "" },
  });

  const essayText = watch("essay_text");
  const words = essayText ? essayText.trim().split(/\s+/).filter(Boolean).length : 0;

  const createTask = useMutation({
    mutationFn: (form: EvalForm) =>
      api<{ task_id: string; status: string; existing: boolean }>("/api/evaluations", {
        method: "POST",
        body: form,
      }),
    onSuccess: (data) => {
      if (data.existing) toast("已有评估任务进行中，继续等待结果");
      setTaskId(data.task_id);
      setStartedAt(Date.now());
      setElapsed(0);
    },
    onError: (err) => {
      if (err instanceof ApiError && err.status === 401) {
        toast("请先登录后再提交评估");
        openLogin();
      } else if (err instanceof ApiError && err.status === 402) {
        toast(err.message, "error");
        refreshMe();
      } else {
        toast(err instanceof Error ? err.message : "提交失败", "error");
      }
    },
  });

  const taskQuery = useQuery({
    queryKey: ["task", taskId],
    queryFn: () => api<TaskPayload>(`/api/evaluations/${taskId}`),
    enabled: !!taskId,
    refetchInterval: (query) =>
      query.state.data?.status === "succeeded" || query.state.data?.status === "failed"
        ? false
        : 2500,
  });

  useEffect(() => {
    if (!taskId) return;
    const timer = setInterval(
      () => setElapsed(Math.round((Date.now() - startedAt) / 1000)),
      1000,
    );
    return () => clearInterval(timer);
  }, [taskId, startedAt]);

  const task = taskQuery.data;
  const pending = task?.status === "queued" || task?.status === "running";

  useEffect(() => {
    if (task?.status === "succeeded") {
      refreshMe();
      toast(`评估完成：${task.result?.total_score}/${task.result?.max_total_score}`, "ok");
    }
  }, [task?.status, task?.result, refreshMe, toast]);

  const onSubmit = handleSubmit((form) => {
    if (!me) {
      toast("请先登录后再提交评估");
      openLogin();
      return;
    }
    if (me.quota.remaining <= 0) {
      toast("免费次数已用完，付费功能即将上线", "error");
      return;
    }
    createTask.mutate(form);
  });

  const downloadExport = () => {
    if (taskId) {
      const a = document.createElement("a");
      a.href = `/api/history/${taskId}/export.txt`;
      document.body.appendChild(a);
      a.click();
      a.remove();
    }
  };

  return (
    <>
      {!me && (
        <div className="notice">
          提交评估前请先登录。
          <button className="btn small" onClick={openLogin}>
            去登录
          </button>
        </div>
      )}
      <div className="grid-2">
        <section className="panel">
          <h2>提交评估</h2>
          <label>题型</label>
          <div className="seg">
            <label className="radio">
              <input type="radio" value="teil1" {...register("teil")} /> Teil 1 论坛帖（满分60）
            </label>
            <label className="radio">
              <input type="radio" value="teil2" {...register("teil")} /> Teil 2 正式邮件（满分40）
            </label>
          </div>

          <label>写作题目</label>
          <textarea rows={6} placeholder="粘贴歌德 B2 写作题（含内容点）…" {...register("task_text")} />
          {errors.task_text && <p className="status error">{errors.task_text.message}</p>}

          <div className="field-head">
            <label>作文正文</label>
            <span className="muted">{words ? `${words} 词` : ""}</span>
          </div>
          <textarea rows={12} placeholder="粘贴德语作文…" {...register("essay_text")} />
          {errors.essay_text && <p className="status error">{errors.essay_text.message}</p>}

          <div className="row">
            <button
              className="btn primary"
              disabled={createTask.isPending || pending}
              onClick={onSubmit}
            >
              {pending ? "评估中…" : "开始评估"}
            </button>
            <button
              className="btn ghost"
              onClick={() => {
                reset({ teil: "teil1", task_text: "", essay_text: "" });
                setTaskId(null);
              }}
            >
              清空
            </button>
          </div>
          <p className="status">
            {me
              ? me.quota.remaining <= 0
                ? "免费次数已用完，付费功能即将上线。"
                : `剩余免费次数：${me.quota.remaining}（成功完成后扣除 1 次，失败不扣）。`
              : "登录后即可提交评估。"}
          </p>
          {pending && (
            <div className="progress">
              <div className="spinner" />
              <div>
                评估中，请稍候（通常 1–3 分钟）…<br />
                <span className="muted">{elapsed ? `已等待 ${elapsed} 秒` : ""}</span>
              </div>
            </div>
          )}
        </section>

        <section className="panel">
          <h2>评估结果</h2>
          {task?.status === "succeeded" && task.result ? (
            <>
              <ResultView result={task.result} />
              <div className="row">
                <button className="btn small" onClick={downloadExport}>
                  导出报告（.txt）
                </button>
              </div>
            </>
          ) : task?.status === "failed" ? (
            <p className="status error">评估失败：{task.error || "请稍后重试"}</p>
          ) : (
            <div className="empty">提交后显示总分、分项分、评语、改写与错误列表</div>
          )}
        </section>
      </div>
    </>
  );
}
