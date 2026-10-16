import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import type { Me } from "../types";
import { useApp } from "../App";

const emailSchema = z.object({
  email: z.string().regex(/^[^@\s]+@[^@\s]+\.[^@\s]+$/, "请输入正确的邮箱地址"),
});
const loginSchema = emailSchema.extend({
  code: z.string().regex(/^\d{6}$/, "请输入 6 位数字验证码"),
});

type LoginForm = z.infer<typeof loginSchema>;

export default function LoginModal({ onClose }: { onClose: () => void }) {
  const { refreshMe, toast } = useApp();
  const queryClient = useQueryClient();
  const [step, setStep] = useState<1 | 2>(1);
  const [msg, setMsg] = useState("");
  const [msgType, setMsgType] = useState<"ok" | "error">("ok");
  const [countdown, setCountdown] = useState(0);

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<LoginForm>({ resolver: zodResolver(loginSchema) });

  useEffect(() => {
    if (countdown <= 0) return;
    const timer = setTimeout(() => setCountdown((c) => c - 1), 1000);
    return () => clearTimeout(timer);
  }, [countdown]);

  const sendCode = useMutation({
    mutationFn: (email: string) =>
      api<{ ok: boolean; message: string }>("/api/auth/send-code", {
        method: "POST",
        body: { email },
      }),
    onSuccess: (data) => {
      setMsg(data.message || "验证码已发送");
      setMsgType("ok");
      setStep(2);
      setCountdown(60);
    },
    onError: (err) => {
      setMsg(err instanceof Error ? err.message : "发送失败");
      setMsgType("error");
    },
  });

  const login = useMutation({
    mutationFn: (form: LoginForm) =>
      api<Me>("/api/auth/login", { method: "POST", body: form }),
    onSuccess: (data) => {
      queryClient.setQueryData(["me"], data);
      refreshMe();
      toast(`欢迎，${data.masked_email}`, "ok");
      onClose();
    },
    onError: (err) => {
      setMsg(err instanceof Error ? err.message : "登录失败");
      setMsgType("error");
    },
  });

  const onSendCode = handleSubmit((form) => sendCode.mutate(form.email));
  const onLogin = handleSubmit((form) => login.mutate(form));

  return (
    <div
      className="modal-backdrop"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="modal">
        <h2>邮箱登录 / 注册</h2>
        <p className="muted">未注册邮箱将自动创建账号（登录即注册），每个账号 2 次免费评估。</p>
        <label>邮箱</label>
        <div className="row tight">
          <input
            type="email"
            placeholder="you@example.com"
            autoComplete="email"
            {...register("email")}
          />
          <button className="btn" disabled={sendCode.isPending || countdown > 0} onClick={onSendCode}>
            {countdown > 0 ? `${countdown}s 后重发` : "发送验证码"}
          </button>
        </div>
        {errors.email && <p className="status error">{errors.email.message}</p>}
        {step === 2 && (
          <>
            <label>验证码（6 位）</label>
            <input
              inputMode="numeric"
              maxLength={6}
              placeholder="输入 6 位数字验证码"
              autoComplete="one-time-code"
              {...register("code")}
            />
            {errors.code && <p className="status error">{errors.code.message}</p>}
          </>
        )}
        {msg && <p className={`status ${msgType}`}>{msg}</p>}
        <div className="row">
          {step === 2 && (
            <button className="btn primary" disabled={login.isPending} onClick={onLogin}>
              登录
            </button>
          )}
          <button className="btn ghost" onClick={onClose}>
            取消
          </button>
        </div>
      </div>
    </div>
  );
}
