import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "../api";
import type { Me } from "../types";
import { useApp } from "../App";

const schema = z.object({
  email: z.string().regex(/^[^@\s]+@[^@\s]+\.[^@\s]+$/, "请输入正确的邮箱地址"),
  password: z.string().optional(),
});

type LoginForm = z.infer<typeof schema>;

export default function LoginModal({ onClose }: { onClose: () => void }) {
  const { refreshMe, toast } = useApp();
  const queryClient = useQueryClient();
  const [needPassword, setNeedPassword] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<LoginForm>({ resolver: zodResolver(schema) });

  const mutation = useMutation({
    mutationFn: (form: LoginForm) =>
      api<Me>("/api/auth/login", {
        method: "POST",
        body: {
          email: form.email,
          password: needPassword ? form.password || "" : undefined,
        },
      }),
    onSuccess: (data) => {
      queryClient.setQueryData(["me"], data);
      refreshMe();
      toast(`欢迎，${data.masked_email}`, "ok");
      onClose();
    },
    onError: (err) => {
      const message = err instanceof Error ? err.message : "登录失败";
      if (err instanceof ApiError && err.status === 401 && message.includes("密码")) {
        setNeedPassword(true);
      }
      setError(message);
    },
  });

  const onSubmit = handleSubmit((form) => {
    setError("");
    mutation.mutate(form);
  });

  return (
    <div
      className="modal-backdrop"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="modal">
        <h2>登录</h2>
        <p className="muted">输入邮箱即可登录（管理员邮箱需输入密码）。</p>

        <label>邮箱</label>
        <input type="email" placeholder="you@example.com" autoComplete="email" {...register("email")} />
        {errors.email && <p className="status error">{errors.email.message}</p>}

        {needPassword && (
          <>
            <label>管理员密码</label>
            <div className="row tight">
              <input
                type={showPassword ? "text" : "password"}
                placeholder="输入管理员密码"
                autoComplete="current-password"
                {...register("password")}
              />
              <button
                type="button"
                className="btn small ghost"
                onClick={() => setShowPassword((v) => !v)}
              >
                {showPassword ? "隐藏" : "显示"}
              </button>
            </div>
          </>
        )}

        {error && <p className="status error">{error}</p>}

        <div className="row">
          <button className="btn primary" disabled={mutation.isPending} onClick={onSubmit}>
            登录
          </button>
          <button className="btn ghost" onClick={onClose}>
            取消
          </button>
        </div>
      </div>
    </div>
  );
}
