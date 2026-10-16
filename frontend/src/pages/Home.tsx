import { useState } from "react";
import { Link } from "react-router-dom";
import { useApp } from "../App";
import { api } from "../api";

function FeedbackSection() {
  const { toast } = useApp();
  const [email, setEmail] = useState("");
  const [content, setContent] = useState("");
  const [sending, setSending] = useState(false);

  const submit = async () => {
    if (!content.trim()) {
      toast("请先填写反馈内容", "error");
      return;
    }
    setSending(true);
    try {
      await api("/api/feedback", {
        method: "POST",
        body: { email: email.trim() || undefined, content: content.trim() },
      });
      toast("感谢反馈，已收到！", "ok");
      setContent("");
      setEmail("");
    } catch (err) {
      toast(err instanceof Error ? err.message : "提交失败，请稍后重试", "error");
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="panel">
      <h2>意见反馈</h2>
      <p className="muted">欢迎留下评论和建议，帮助我把这个工具做得更好。</p>
      <label>反馈内容（必填）</label>
      <textarea
        rows={4}
        placeholder="写下你的评论、建议或遇到的问题…"
        value={content}
        onChange={(e) => setContent(e.target.value)}
      />
      <label>邮箱（选填，方便我回复你）</label>
      <input
        type="email"
        placeholder="you@example.com"
        value={email}
        onChange={(e) => setEmail(e.target.value)}
      />
      <div className="row">
        <button className="btn primary" disabled={sending} onClick={submit}>
          {sending ? "提交中…" : "提交反馈"}
        </button>
      </div>
    </div>
  );
}

export default function Home() {
  const { me, openLogin } = useApp();
  return (
    <>
      <div className="hero">
        <h1>按官方标准，给歌德 B2 作文打分</h1>
        <p className="lead">
          粘贴题目与作文，AI 按官方四维评分标准给出总分、分项得分、评语、德语改写示例与逐条纠错。
        </p>
        <div className="hero-actions">
          <Link className="btn big" to="/eval">
            开始评估
          </Link>
          <Link className="btn big ghost" to="/history">
            我的历史
          </Link>
        </div>
        <p className="disclaimer">
          ⚠️ 本平台结果仅为练习参考，<strong>非官方成绩</strong>。
        </p>
      </div>

      <div className="cards">
        <div className="card">
          <h3>1. 邮箱登录</h3>
          <p>邮箱 + 密码登录，首次注册即获得 10 次免费评估额度。</p>
        </div>
        <div className="card">
          <h3>2. 提交作文</h3>
          <p>选择 Teil 1 论坛帖或 Teil 2 正式邮件，粘贴题目与作文。</p>
        </div>
        <div className="card">
          <h3>3. 查看结果</h3>
          <p>四维分项分、总评、德语改写示例与按行文顺序的错误列表。</p>
        </div>
        <div className="card">
          <h3>4. 回看历史</h3>
          <p>每用户 10 次免费评估；历史记录可回看、删除与导出报告。</p>
        </div>
      </div>

      <div className="panel">
        <h2>使用说明</h2>
        <ul className="notes">
          <li>评分维度：Aufgaben-erfüllung、Kohärenz、Wortschatz、Strukturen。</li>
          <li>Teil 1 满分 60（约 150 词），Teil 2 满分 40（约 100 词）。</li>
          <li>评分严格、语气克制，不虚高分数；评语中文，改写示例德语。</li>
          <li>每个账号 10 次免费评估；失败、超时不扣次数。</li>
          <li>本平台不提供官方成绩证明，结果仅作练习参考。</li>
        </ul>
        {!me && (
          <div className="row">
            <button className="btn primary" onClick={openLogin}>
              登录 / 注册
            </button>
          </div>
        )}
      </div>
      <FeedbackSection />
    </>
  );
}
