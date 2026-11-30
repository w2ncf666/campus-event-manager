---
title: '故事 1.2 活动发布'
type: 'feature'
created: '2026-11-25'
status: 'done'
route: 'oneshot'
review_loop_iteration: 0
context: ['_bmad-output/planning-artifacts/stories/1-2-activity-publishing-and-roster-identity.md', '_bmad-output/planning-artifacts/PRD.md']
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## 意图

故事 1.2 本轮交付活动发布。本场负责人登录后填写名称、地点、容量、邀请时限和活动各阶段时点，发布时一次创建全部逻辑席位。时点或邀请时限不合法、角色或活动授权不匹配时拒绝发布。用指定的 `.venv` 在 SQLite 上验证容量 5 的模拟场次和失败路径，提供本地演示步骤。个人凭证、本人会话和参与者入口属于故事后续工作。

</frozen-after-approval>

## 实现记录

- `backend/config/settings.py`、`backend/config/urls.py` 和 Django 模板接入登录和活动配置页面。
- `backend/events/forms.py` 复用 `Activity` 的模型约束。`backend/events/views.py` 使用 `ActivityStaff` 检查本场负责人，复用 `lock_activity`，在同一事务保存配置、写入 1 到容量的 `Seat`。
- 通过现有席位区分预置草稿和已发布场次。已发布页面展示配置和席位数量，重复提交返回同一结果。`backend/events/signups.py` 阻止向待发布的草稿发起新报名。
- `backend/events/test_activity_publishing.py` 覆盖容量 5、顺序和时限错误、跨场次或错岗位提交、重复提交及事务回滚。`backend/README.md` 提供预置模拟活动及岗位的命令。
- SQLite 全套 28 项，25 项通过，3 项依赖数据库行锁而跳过。用临时 SQLite 文件验证两个独立连接同时提交，共创建 1 至 5 号席位。Django 系统检查通过，模型无需新增迁移。
- 本规格覆盖故事 1.2 的发布部分。冲刺状态为 `in-progress`，用于跟踪故事的身份与会话部分。

## 复核处理记录

- 高。容量上界在 SQLite 表单中原为约 21 亿，足以让一次发布写入过多数据。发布表单容量上限调整为 10,000。
- 中。SQLite 延迟事务在并发发布时可能争用写锁。改为写事务在开始时取得写入权，两个文件库连接均返回发布结果。
- 中。旧活动的部分席位会被显示为已发布。检查席位数量与最大席号，发现不符时显示冲突并保护现有席位。
- 中。草稿可能提前收到报名。报名服务检查已存在逻辑席位，继续支持已有请求的重放。
- 中。极端时点转换为 UTC 或北京时间时可能溢出。表单先校验存储与展示范围，并对超出共用字段范围的邀请时限返回表单错误。
