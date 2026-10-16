import type { Me } from "./types";

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function api<T = unknown>(
  path: string,
  options: Omit<RequestInit, "body"> & { body?: unknown } = {},
): Promise<T> {
  const opts: Omit<RequestInit, "body"> & { body?: unknown } = {
    credentials: "same-origin",
    ...options,
  };
  if (opts.body !== undefined && typeof opts.body === "object") {
    opts.headers = {
      "Content-Type": "application/json",
      ...(opts.headers as Record<string, string> | undefined),
    };
    opts.body = JSON.stringify(opts.body);
  }
  const res = await fetch(path, opts as RequestInit);
  let data: unknown = {};
  try {
    data = await res.json();
  } catch {
    data = {};
  }
  if (!res.ok) {
    const record = data as { detail?: unknown; message?: string };
    const detail = record.detail;
    const message =
      typeof detail === "string"
        ? detail
        : Array.isArray(detail)
          ? detail.map((d) => (d as { msg?: string }).msg || JSON.stringify(d)).join("; ")
          : record.message || `请求失败（${res.status}）`;
    throw new ApiError(res.status, message);
  }
  return data as T;
}

export function fetchMe() {
  return api<Me>("/api/me");
}

export function logoutApi() {
  return api("/api/auth/logout", { method: "POST" });
}
