import { useMemo, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import type { Me } from "../types";
import { useApp } from "../App";

const emailSchema = z.object({
  email: z.string().regex(/^[^@\s]+@[^@\s]+\.[^@\s]+$/, "请输入正确的邮箱地址"),
  password: z.string().min(1, "请输入密码"),
  confirm: z.string().optional(),
});

const registerPasswordSchema = z
  .string()
  .min(8, "密码至少 8 位")
  .regex(/[A-Za-z]/, "密码需包含字母")
  .regex(/\d/, "密码需包含数字");

type LoginForm = z.infer<typeof emailSchema>;

export default function LoginModal({ onClose }: { onClose: () => void }) {
  const { refreshMe, toast } = useApp();
  const queryClient = useQueryClient();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [error, setError] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  const schema = useMemo(() => {
    return mode === "register"
      ? emailSchema
          .extend({ password: registerPasswordSchema })
          .superRefine((values, ctx) => {
            if (values.confirm !== values.password) {
              ctx.addIssue({ code: "custom", path: ["confirm"], message: "两次输入的密码不一致" });
            }
          })
      : emailSchema;
  }, [mode]);

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<LoginForm>({ resolver: zodResolver(schema) });

  const mutation = useMutation({
    mutationFn: (form: LoginForm) =>
      api<Me>(mode === "register" ? "/api/auth/register" : "/api/auth/login", {
        method: "POST",
        body: { email: form.email, password: form.password },
      }),
    onSuccess: (data) => {
      queryClient.setQueryData(["me"], data);
      refreshMe();
      toast(mode === "register" ? `注册成功，欢迎 ${data.masked_email}` : `欢迎回来，${data.masked_email}`, "ok");
      onClose();
    },
    onError: (err) => {
      setError(err instanceof Error ? err.message : "操作失败");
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
        <h2>{mode === "register" ? "注册账号" : "登录"}</h2>
        <p className="muted">
          {mode === "register"
            ? "注册即获得 10 次免费评估额度。"
            : "使用邮箱和密码登录，登录后即可提交评估。"}
        </p>
        <div className="row" style={{ marginTop: 0 }}>
          <button className={`btn small ${mode === "login" ? "primary" : "ghost"}`} onClick={() => { setMode("login"); setError(""); }}>
            登录
          </button>
          <button className={`btn small ${mode === "register" ? "primary" : "ghost"}`} onClick={() => { setMode("register"); setError(""); }}>
            注册
          </button>
        </div>

        <label>邮箱</label>
        <input type="email" placeholder="you@example.com" autoComplete="email" {...register("email")} />
        {errors.email && <p className="status error">{errors.email.message}</p>}

        <label>密码</label>
        <div className="row tight">
          <input
            type={showPassword ? "text" : "password"}
            placeholder={mode === "register" ? "至少 8 位，包含字母和数字，可含特殊字符" : "输入密码"}
            autoComplete={mode === "register" ? "new-password" : "current-password"}
            {...register("password")}
          />
          <button type="button" className="btn small ghost" onClick={() => setShowPassword((v) => !v)}>
            {showPassword ? "隐藏" : "显示"}
          </button>
        </div>
        {errors.password && <p className="status error">{errors.password.message}</p>}

        {mode === "register" && (
          <>
            <label>确认密码</label>
            <div className="row tight">
              <input
                type={showPassword ? "text" : "password"}
                placeholder="再次输入密码"
                autoComplete="new-password"
                {...register("confirm")}
              />
              <button type="button" className="btn small ghost" onClick={() => setShowPassword((v) => !v)}>
                {showPassword ? "隐藏" : "显示"}
              </button>
            </div>
            {errors.confirm && <p className="status error">{errors.confirm.message}</p>}
          </>
        )}

        {error && <p className="status error">{error}</p>}

        <div className="row">
          <button className="btn primary" disabled={mutation.isPending} onClick={onSubmit}>
            {mode === "register" ? "注册并登录" : "登录"}
          </button>
          <button className="btn ghost" onClick={onClose}>
            取消
          </button>
        </div>
      </div>
    </div>
  );
}
