---
title: '负责人按空位发出候补邀请'
type: 'feature'
created: '2026-12-01'
status: 'done'
route: 'oneshot'
review_loop_iteration: 0
context:
  - '{project-root}/_bmad-output/planning-artifacts/PRD.md'
  - '{project-root}/_bmad-output/planning-artifacts/architecture.md'
  - '{project-root}/_bmad-output/planning-artifacts/project-context.md'
  - '{project-root}/_bmad-output/planning-artifacts/stories/2-1-issue-invitation-and-hold-seat.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

当前 Django 已有共用席位和邀请服务。负责人需要从活动入口查看可用席位与当前合格候补，确认后发出链接和六位数字确认码。

复用 `events.invitations.next_candidate`、`issue_invitation` 和 `events.seats.available_seats`。预览绑定报名 ID 与空位轮次，提交绑定请求 UUID。活动岗位在服务端验证，写前由现有服务在活动锁内重新验证候补、空位和停发时间。签发成功后显示一次私发回执，链接为 `/invitations/activities/<活动 ID>/respond/#invite=<邀请标识>`。回执避免缓存、持久化明文和泄露给其他访问者。

当两个空位可用且队列为甲、乙时，按原序发出后分别留给甲、乙，留位截止沿用现有硬截止规则。同一个 POST 重放、预览失效、签到岗发送和停发时刻发送均不得增加留位或改变队列。此轮包括负责人页面、活动入口和相应测试。共用模型、事务服务和学生接收页沿用此基线与模块边界。

</frozen-after-approval>

## Implementation Notes

计划阶段检查了 `events/views.py` 中的活动岗位授权、`events/invitations.py` 的事务和预览约束，以及现有模板和测试夹具。路径仅涉及负责人的 HTTP 接入及页面，采用 One-Shot。

实现从负责人活动列表接入候补页面。提交带报名 ID、空位轮次和请求 UUID，签发后在禁止缓存的回执展示凭证。

评审后加每页 20 席的分页和第二页表单 CSRF 测试。120 席的宿主测试从 605 次查询降到 106 次。修正新增测试中 UUID 对象和 HTML 字符串的比较后，Django 52 项通过，4 项 MySQL 行锁测试跳过，独立验证 2 项通过。

## Review Triage Log

- 低。分享路径按实验约定从站点根路径接入，子路径部署超出本次故事范围。
- 低。回执丢失时，重放不得恢复明文或多发邀请。补发已有独立故事，保留本轮行为。
- 低。预览时点可能跨边界。实际提交由共用服务持活动锁校验停发、候补和空位轮次。
- 中。每个空位分别查询，120 席共 605 次。采用 20 席分页后，相同场景为 106 次。
- 低。新增启用 CSRF 的客户端从实际表单提交的正向测试。宿主另复核不重复留位。
