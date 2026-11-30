---
title: '故事 1.2 个人凭证与本人页面'
type: 'feature'
created: '2026-11-25'
status: 'done'
route: 'oneshot'
review_loop_iteration: 0
context: ['_bmad-output/planning-artifacts/stories/1-2-activity-publishing-and-roster-identity.md', '_bmad-output/planning-artifacts/PRD.md']
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

接续 `315fa0f5a45dc8f01268da010d5836ffc509dc14` 完成故事 1.2 的个人身份部分。本场获授权负责人可对已经线下核验并录入的参与者发放和换发个人凭证。学生通过本场凭证建立会话，查看本场活动配置与本人的报名状态。用学号、另一参与者的 ID 或另一活动的 ID 均无法获得对应记录。换发后，旧凭证和它建立的所有本人会话失效，新凭证对应同一个参与者 ID。候补模块通过共用后端会话读接口获取已核验的活动 ID 和参与者 ID。使用现有 `.venv` 和 SQLite 验证身份、换发与容量 5 的发布回归，交付本地结果与接入说明。

</frozen-after-approval>

## Implementation Notes

- 复用 `Participant`、`ActivityStaff`、活动事务和 Django 数据库会话。用一张新增表记录每次凭证签发的摘要、操作者和时间，最新签发记录作为会话有效性依据。迁移为加表，在隔离的本地测试库验证。
- 负责人名单提供签发入口。明文凭证只通过签发响应返回，学生入口通过 POST 接收。共用读取函数从服务端会话和数据库取得身份。
- 本人页复用已发布活动的配置展示、当前报名和候补查询。自动化测试覆盖发布、角色与对象范围、凭证换发和跨会话失效。
- SQLite 全套 39 项，36 项通过、3 项依赖行锁而跳过。新建测试库和从 `0001` 升级都可应用 `0002_personal_credential`，升级保留已有活动、席位和参与者 ID。另用文件型 SQLite 的两个独立连接同时换发，只有一次成功，另一次返回 409。

## Review Triage Log

- 中。部分席位曾被视为发布完成。学生入口和负责人发布页现在共用容量和最大席号校验，席位不完整时拒绝入场。
- 中。并发确认可能让拆开的状态查询返回错误结论。当前报名、有效留位、队列资格和排名由同一查询计算。
- 中。停发后在线排名可能误导学生。保留待确认的有效邀请状态，停止展示在线候补位置。
- 中。回执渲染失败曾提前废掉原凭证。把回执渲染纳入签发事务，模拟渲染失败时旧凭证和会话保持有效。
- 中。签发明文可能出现在下游模板的异常报告。回执对象的调试表示隐藏凭证，模拟渲染异常的 HTML 报告已验证排除原值。
- 低。相对路径无法直接转发给学生。签发页从 Django 校验的站点地址生成完整入口链接。
