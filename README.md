# MiniCPM-V × Agent 协同工作流（原消息绑定 + 独立验收闭环）

![minicpm-mira-agent-workflow cover](assets/cover.png)


> 作者：汤彪龙（tom） · 个人开发者 · 联系邮箱：`6691770@qq.com`
>
> 面向 OpenBMB 火种计划（Agent 赛段）的工程实践仓库：展示如何以 `MiniCPM-V-4.7-35B-A3B` 作为轻量视觉质检节点，结合任务账本（Task Ledger）、无障碍树（AX）与后台 CDP 浏览器协议，构建可审计、零串聊、禁止自审的桌面 Agent 协同架构。

## 解决的核心工程问题
1. **桌面转发桥容易串聊**：传统做法回推给「最近活跃会话」，多任务交错会串线。本方案强制将任务 `id` 与**原会话 + 原消息 ID** 绑定，并通过幂等键去重。
2. **禁止自查自签**：执行器（Worker）提交产物 SHA-256 与检查项后仅进入 `Verifying`，必须由独立验收者（Verifier）核实通过后才能置为 `Done`（同 ID 自审直接 `403` 拒绝）。
3. **低 Token 消耗控机**：90% 操作走 AX 无障碍树与 CDP 纯文本协议；仅在视觉验收与无标签画面时按需调用 `MiniCPM-V-4.7-35B-A3B`。

## 架构流程
```text
IM 入口 (/task)
   │  Idempotency-Key + origin(chat_id, message_id)
   ▼
Task Ledger (SQLite WAL, 单执行者租约互斥)
   │  Queued → Dispatched → Running → Verifying
   ▼
Worker 执行 (AX / CDP / Shell) + 产物 SHA-256 落盘
   │
   ▼
独立 Verifier 校验（拒绝 worker_id == verifier_id）
   │
   ▼
原地 PATCH 更新原消息卡片（群聊自动脱敏）
```

## 核心设计指标（零依赖单元测试验证）
- 交错双单回执绑定：零串聊（`chat_id` + `message_id` 强绑定）
- 重复事件投递：幂等命中同单（`deduplicated=True`）
- 同执行者自审：`403 independent_verifier_required`
- 群聊脱敏：自动屏蔽邮箱、密钥、本地绝对路径

## 快速验证
```bash
python3 -m unittest discover -s tests -v
```

## 目录结构
- `src/ledger.py`：零依赖 SQLite WAL `Task Ledger` 核心状态机与群聊脱敏
- `tests/test_ledger.py`：四大工程红线完整单元测试

## 致谢
感谢 OpenBMB 与面壁智能开源 MiniCPM 系列模型，以及相关开源社区工具。

---

> **还没有 Mira？** 查看 [3 分钟上手 & 拿满 $15 新人礼指南](https://tomyiyi.github.io/mira-guide.html)（没邀请码只能领 $5，填 `3DBEVRV5` 多拿 $10，注册 7 天内可补填）。
