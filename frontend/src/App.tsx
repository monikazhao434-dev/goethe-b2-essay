import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useRef,
  useState,
} from "react";
import { useQuery } from "@tanstack/react-query";
import { NavLink, Route, Routes, useNavigate } from "react-router-dom";
import { fetchMe, logoutApi } from "./api";
import type { Me } from "./types";
import Home from "./pages/Home";
import Eval from "./pages/Eval";
import History from "./pages/History";
import Admin from "./pages/Admin";
import LoginModal from "./components/LoginModal";

export interface ToastItem {
  id: number;
  text: string;
  type: "info" | "ok" | "error";
}

interface AppContextValue {
  me: Me | null;
  meLoading: boolean;
  refreshMe: () => void;
  openLogin: () => void;
  toast: (text: string, type?: ToastItem["type"]) => void;
}

const AppContext = createContext<AppContextValue | null>(null);

export function useApp(): AppContextValue {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp 必须在 App 内使用");
  return ctx;
}

function navClass({ isActive }: { isActive: boolean }) {
  return `nav-btn${isActive ? " active" : ""}`;
}

export default function App() {
  const { data: me, isLoading: meLoading, refetch: refreshMe } = useQuery({
    queryKey: ["me"],
    queryFn: fetchMe,
    retry: false,
  });
  const [loginOpen, setLoginOpen] = useState(false);
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const idRef = useRef(0);
  const navigate = useNavigate();

  const toast = useCallback((text: string, type: ToastItem["type"] = "info") => {
    const id = ++idRef.current;
    setToasts((prev) => [...prev, { id, text, type }]);
    setTimeout(() => setToasts((prev) => prev.filter((t) => t.id !== id)), 3800);
  }, []);

  const openLogin = useCallback(() => setLoginOpen(true), []);

  const logout = async () => {
    try {
      await logoutApi();
    } catch {
      /* 忽略：本地会话照常清除 */
    }
    refreshMe();
    navigate("/");
    toast("已退出登录");
  };

  const value = useMemo(
    () => ({ me: me ?? null, meLoading, refreshMe, openLogin, toast }),
    [me, meLoading, refreshMe, openLogin, toast],
  );

  return (
    <AppContext.Provider value={value}>
      <header className="topbar">
        <div className="brand">
          <NavLink to="/" style={{ color: "inherit", textDecoration: "none" }}>
            ✍️ 歌德 B2 作文智能评估
          </NavLink>
        </div>
        <nav className="nav">
          <NavLink to="/" className={navClass}>首页</NavLink>
          <NavLink to="/eval" className={navClass}>开始评估</NavLink>
          <NavLink to="/history" className={navClass}>我的历史</NavLink>
          {me?.is_admin && <NavLink to="/admin" className={navClass}>后台</NavLink>}
        </nav>
        <div className="account">
          {me && (
            <span className={`quota-badge${me.quota.remaining <= 0 ? " empty" : ""}`}>
              剩余免费次数：{me.quota.remaining}
            </span>
          )}
          {me && <span className="user-chip">{me.masked_email}</span>}
          {!me && (
            <button className="btn small" onClick={openLogin}>
              登录 / 注册
            </button>
          )}
          {me && (
            <button className="btn small ghost" onClick={logout}>
              退出
            </button>
          )}
        </div>
      </header>

      <main className="container">
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/eval" element={<Eval />} />
          <Route path="/history" element={<History />} />
          <Route path="/admin" element={<Admin />} />
        </Routes>
      </main>

      <footer className="footer">
        歌德 B2 作文智能评估 · 评估结果仅作练习参考，非官方成绩 · 作文内容仅用于产品评估与内部分析
      </footer>

      {loginOpen && <LoginModal onClose={() => setLoginOpen(false)} />}

      <div className="toast-root">
        {toasts.map((t) => (
          <div key={t.id} className={`toast ${t.type}`}>
            {t.text}
          </div>
        ))}
      </div>
    </AppContext.Provider>
  );
}
