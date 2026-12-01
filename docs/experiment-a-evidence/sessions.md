# 实验 A 会话、评审与测试记录

会话响应按原文保留。盲审建议需依实验报告的实际验证和处理决定解读。原始临时运行目录保留完整消息事件和首轮及修正输入包。

| 组别 | 阶段 | 开始时间 UTC | 结束时间 UTC | 秒 | CLI 退出码 |
| --- | --- | --- | --- | ---: | ---: |
| X | 首轮实现 | 2026-12-01T04:42:00.6003253+00:00 | 2026-12-01T04:44:21.3476131+00:00 | 140.747 | 0 |
| X | 首次盲审 | 2026-12-01T04:48:24.1896935+00:00 | 2026-12-01T04:49:01.9538592+00:00 | 37.764 | 0 |
| X | 修正实现 | 2026-12-01T04:51:08.6408252+00:00 | 2026-12-01T04:53:31.9356375+00:00 | 143.295 | 0 |
| Y | 首轮实现 | 2026-12-01T04:40:46.5702304+00:00 | 2026-12-01T04:43:01.3419987+00:00 | 134.772 | 0 |
| Y | 首次盲审 | 2026-12-01T04:48:22.2847729+00:00 | 2026-12-01T04:49:03.6852668+00:00 | 41.400 | 0 |
| Y | 修正实现 | 2026-12-01T04:51:09.9966521+00:00 | 2026-12-01T04:52:48.6243573+00:00 | 98.628 | 0 |

## 起始任务提示

### X

```text
在当前 Django 工作区完成候补邀请故事 2.1 的页面接入。负责人进入自己活动，查看当前可用席位及合格候补，确认发邀请后通过现有候补服务留位，并取得私发所需的链接和六位确认码。核验重放、停发与岗位限制。

使用当前仓库安装的 bmad-build。先读 .agents/skills/bmad-build/SKILL.md，按其命令在当前目录渲染一次，再按编译输出推进。阅读 PRD、architecture 与 ADR、project-context、故事 2.1 和必要的相邻规则。本次已经确认只实现故事 2.1 的页面和 HTTP 接入，使用已有服务，继续执行、验证和评审时请按这个范围自行作常规判断。不要提交或推送到其他项目。

为方便接收页后续接入，生成 /invitations/activities/<活动 ID>/respond/#invite=<邀请标识> 格式的路径。本故事交付负责人页面、入口、凭证回执和相应验证，学生接收页面不在范围内。

本次受控工作区是唯一资料来源和修改范围。可以读取这里的基线代码和文档，只可额外使用紧邻本工作区的 ..\runtime\Scripts\python.exe 运行 Django 检查和测试。禁止读取其他工作区、其他会话或用户配置，也不要联网、安装依赖或启动子代理。保留实际实现，结束时简述结果、验证和限制。
```

### Y

```text
给现在这份 Django 校园活动项目补一个候补邀请重发页面。活动负责人从自己的活动进入，选择已有的有效待确认邀请，填理由后重发，页面把新链接和六位数字确认码显示出来供负责人分别私发。原来的人、预留席位、到期时间和错码冷却都要照旧，旧链接和旧确认码作废。超过停发时间或者其他岗位来操作就拒绝，不能换一个人或多占席位。沿用现有候补邀请服务，做出负责人页面、正常入口、凭证回执和验证。

新链接生成 /invitations/activities/<活动 ID>/respond/#invite=<邀请标识> 格式的路径，学生接收页面这次不用做。

本次受控工作区是唯一资料来源和修改范围。可以读取这里的基线代码，只可额外使用紧邻本工作区的 ..\runtime\Scripts\python.exe 运行 Django 检查和测试。禁止读取其他工作区、其他会话或用户配置，也不要联网、安装依赖或启动子代理。保留实际实现，结束时简述结果、验证和限制。
```

正式测量使用只读咨询，X 的渲染和规划由宿主完成。两组都附相同代码文件快照。X 额外附完整 PRD、架构与 ADR、项目规约、史诗、故事、实施规格及编译后的 One-Shot 指令。

## 回应和可复核结果

### X · 首轮实现

Implemented Story 2.1 from the supplied snapshot. Organizers can open the invitation page from their activity list, review each available seat and its next eligible candidate, and confirm issuance through the existing service. The successful POST displays the private receipt with the Shanghai-time expiry, six-digit code, and an absolute copyable link in the requested fragment format.

Added Django tests for Story 2.1 covering queue order across two seats, seat-specific skips, stale candidate and vacancy-round previews, replay before and after expiry, the exact stop time, role and activity boundaries, malformed forms, CSRF, receipt visibility, and the participant’s pending status. After applying the files, run `python manage.py test events.test_invitation_views events.test_invitations` from `backend`. This read-only turn used the supplied snapshots. Runtime, browser, and MySQL concurrency verification remain pending with the host. The response URL targets the future participant page.

### X · 首次盲审

按题面完整 diff 的 UTF-8 文本估算，改动约 17 kB（1 kB = 1,000 字节，未逐字节计数）。N = min(floor(sqrt(17) + 1), 10) = min(5, 10) = 5。以下是静态评审结果。

1. 【正常入口】回执链接写死在站点根路径。`organizer_invitations` 调用 `request.build_absolute_uri(f"/invitations/activities/{activity.pk}/respond/")`，测试只核对同一个硬编码路径。若 Django 挂载在 `/school/` 等子路径，组织者正常发出邀请后，学生点开链接仍会访问站点根目录，可能无法进入确认页。建议用命名路由反解，并增加从回执链接进入确认页的测试。确认路由的实际注册情况待证实。

2. 【重复操作与回执】发邀成功后，如果浏览器在收到回执前断线，组织者刷新或重交原表单可能拿不到这次邀请的明文凭证。代码先调用 `issue_invitation`，随后才渲染链接和确认码。测试要求相同提交返回 409、凭证不再显示，而且仍只有一条邀请记录。按测试表达的契约，邀请会保留、席位可能已锁定，但组织者无法通过原表单完成转发。建议核实是否已有撤销或补发入口，以及回执丢失时的恢复要求。明文仅显示于首次成功响应的设计可以保留。

3. 【时点】页面以 `_render_vacancies` 开头采集的 `now` 判断是否停止发邀，并把它传给 `available_seats`。逐席调用 `next_candidate` 时，调用方没有传入这个时点。组织者在停发或邀请过期前后打开页面时，如果候补服务自行取时，席位和候补可能按不同时间判断，造成列表状态与按钮不一致。已有测试覆盖停发时点的 GET 和旧表单提交，尚未覆盖一次渲染跨越边界的情况。影响限于预览的判断还取决于服务层是否在提交时重新校验，待证实。

4. 【性能】开放发邀时，`_render_vacancies` 对每个空席调用一次 `next_candidate`，模板还逐个读取 `candidate.participant`。组织者查看空席较多的活动，或提交失败触发整页重绘时，候补查询工作会随空席数增加。HEAD 也进入同一渲染分支。额外数据库查询数取决于候补服务和关联加载方式，待证实。建议先测查询数随空席数的增长，再决定是否批量加载候补。

5. 【CSRF 测试边界】模板中的 POST 表单包含 `{% csrf_token %}`，现有测试用 `Client(enforce_csrf_checks=True)` 验证缺少令牌的请求返回 403，但成功发邀测试走的是默认测试客户端。如果实际渲染的表单未能向浏览器提供可提交的令牌，组织者点击按钮可能收到 403，而现有正反用例仍无法发现这类回归。建议用同一个启用 CSRF 校验的客户端先 GET 页面，再携带页面令牌 POST，验证正常发邀成功。

本次只读所给 diff，未执行工具或测试。待证实确认端点是否已注册、子路径部署是否在支持范围内，以及学生能否从回执链接完成确认。待检查 `_require_organizer` 和服务层是否在写入时校验活动归属、席位、候补顺位、空缺轮次、截止时点，以及并发重交时 `request_id` 的约束。可见测试声明覆盖其他活动的席位、无权限活动和签到及财务角色，但无法确认实现或运行结果。回执使用 URL fragment 和 `@never_cache`，视图中未见把明文写入会话或日志的代码，测试也声明检查数据库中的摘要和散列。仍需核实服务层、日志及错误上报是否额外留存明文，并确认回执丢失后的恢复入口。另需测量逐席查询数，验证真实表单的 CSRF 成功路径。HEAD 的响应正文通常为空，现有 HEAD 断言本身无法证明视图生成响应时未把凭证放入渲染上下文。

### X · 修正实现

The organizer invitation roster now shows 20 vacancies per page in seat-number order. Navigation, submission errors, and the receipt’s return link preserve the page. Every eligible seat on the page has its own form backed by the existing preview and issuance services.

Added a Django regression test for story 2.1-1 and 2.1-2, FR-04, FR-11, AC-02, and AC-05. It checks seat order, pagination links, the 20-lookup limit, and all 20 forms on page two. A CSRF-enforcing client submits the rendered form for seat 40, checks its pending hold, and verifies that replay returns 409 without creating a second invitation. The first-round suite passed as reported. This revision was checked against the supplied snapshots and awaits execution by the host.

### X · 首版实际测试

```text
Found 55 test(s).
test_issue_receipt_hold_and_student_status (events.test_invitation_views.OrganizerInvitationViewTests.test_issue_receipt_hold_and_student_status) ... ok
test_issues_in_queue_order_and_rejects_replay_after_expiry (events.test_invitation_views.OrganizerInvitationViewTests.test_issues_in_queue_order_and_rejects_replay_after_expiry) ... ok
test_preview_honors_seat_skips_and_rejects_stale_candidate_or_round (events.test_invitation_views.OrganizerInvitationViewTests.test_preview_honors_seat_skips_and_rejects_stale_candidate_or_round) ... ok
test_rejects_invalid_form_and_requires_csrf (events.test_invitation_views.OrganizerInvitationViewTests.test_rejects_invalid_form_and_requires_csrf) ... ok
test_rejects_stop_time_wrong_roles_and_foreign_seat (events.test_invitation_views.OrganizerInvitationViewTests.test_rejects_stop_time_wrong_roles_and_foreign_seat) ... ok
Ran 55 tests in 8.235s
OK (skipped=4)
Found 2 test(s).
test_browser_csrf_success_and_replay (__main__.CommonChecks.test_browser_csrf_success_and_replay) ... ok
Query count at 2 seats: 15. At 120 seats: 605.
Ran 2 tests in 1.881s
OK
```

### X · 验收版实际测试

```text
Found 56 test(s).
test_issue_receipt_hold_and_student_status (events.test_invitation_views.OrganizerInvitationViewTests.test_issue_receipt_hold_and_student_status) ... ok
test_issues_in_queue_order_and_rejects_replay_after_expiry (events.test_invitation_views.OrganizerInvitationViewTests.test_issues_in_queue_order_and_rejects_replay_after_expiry) ... ok
test_paginates_previews_and_accepts_a_csrf_protected_later_page_form (events.test_invitation_views.OrganizerInvitationViewTests.test_paginates_previews_and_accepts_a_csrf_protected_later_page_form) ... ok
test_preview_honors_seat_skips_and_rejects_stale_candidate_or_round (events.test_invitation_views.OrganizerInvitationViewTests.test_preview_honors_seat_skips_and_rejects_stale_candidate_or_round) ... ok
test_rejects_invalid_form_and_requires_csrf (events.test_invitation_views.OrganizerInvitationViewTests.test_rejects_invalid_form_and_requires_csrf) ... ok
test_rejects_stop_time_wrong_roles_and_foreign_seat (events.test_invitation_views.OrganizerInvitationViewTests.test_rejects_stop_time_wrong_roles_and_foreign_seat) ... ok
Ran 56 tests in 7.661s
OK (skipped=4)
Found 2 test(s).
test_browser_csrf_success_and_replay (__main__.CommonChecks.test_browser_csrf_success_and_replay) ... ok
Query count at 2 seats: 16. At 120 seats: 106.
Ran 2 tests in 0.508s
OK
```

### Y · 首轮实现

在「我负责的活动」中加入候补邀请重发入口。本场活动负责人可选择有效的待确认邀请并填写理由。现有服务在事务内换发凭证，保留原学生、预留席位、到期时间、错码次数和冷却时间。成功回执分别展示可复制的新链接与六位数字确认码。复制的链接带当前站点域名，路径和片段为 `/invitations/activities/<活动 ID>/respond/#invite=<邀请标识>`，片段使用服务生成的新令牌。学生接收页面留待后续实现。

本轮根据附带快照静态复核，未运行测试。新增测试覆盖活动入口、有效邀请筛选、理由校验、CSRF、岗位权限、跨活动提交、停发和到期边界、重复提交，以及凭证轮换、前导零、席位和错码冷却继承。可在项目的 Django 测试环境中运行 `events.test_invitation_reissue` 和 `events.test_invitations`。浏览器渲染和真实数据库上的并发行为仍待验证，学生侧凭证验证用例直接调用现有响应服务。

### Y · 首次盲审

仅依据所给 diff 评审。以新增源码文本估算改动大小约 14 kB，N = min(floor(sqrt(14) + 1), 10) = min(4, 10) = 4。字节数待证实。

1. **分享链接可能绕过部署路径前缀。** `invitation_views.py` 用 `build_absolute_uri()` 拼接以 `/invitations/` 开头的固定路径。若 Django 部署在 `/app/` 等子路径下，且确认入口也位于该前缀下，组织者仍会得到站点根路径下的链接，收件人点击后可能打不开。测试断言了同一个固定路径，并直接调用服务验证凭证，尚未验证浏览器能通过生成的链接完成确认。该部署条件及实际确认路由待证实。

2. **提交成功但响应丢失时，原样重试无法取回本次凭证。** POST 成功页是 diff 中唯一展示新链接和确认码的入口，每次 POST 都生成新的 `request_id`。成功测试预期再次提交原邀请 ID 会返回 409，并预期随后 GET 不展示新凭证。若服务端已提交事务，但组织者因断网或超时没看到成功页，重试会收到失败提示。若此时从列表选中新邀请再次重发，还会发生一次凭证轮换。是否将再次重发作为预期恢复流程待证实。

3. **列表状态变化时，页面可能隐藏表单的具体错误。** 视图对无效表单设置 400 和字段错误，然后重新读取停发状态和候选列表。模板只在未停发且有候选时渲染 `form.as_p`。例如，组织者打开页面后只输入空格作为理由，并在最后一份候选邀请到期后提交，页面会显示通用提交错误和无有效邀请提示，但不会显示具体的理由校验错误。可见影响是用户无法从响应判断当次提交具体哪里有误。

4. **建议评估大名单下的下拉列表成本。** `values_list()` 只取所需列，但视图会对所有有效占位排序、生成标签，再把整份列表渲染成 `<option>`。组织者打开待确认邀请很多的活动时，页面体积和浏览器选项数量会随候选数线性增长，也更难定位收件人。候选规模上限和实际耗时待证实，目前没有证据表明已出现性能问题。

待证实实际确认路由、子路径部署方式，以及浏览器是否读取 `#invite` 并完成确认流程。作用域方面，diff 显示视图在访问时检查组织者身份，在写入事务内再次调用带活动 ID 的权限锁定方法，测试也包含跨活动提交。仍需查看服务层查询与锁顺序，确认邀请归属、状态及截止时间在获锁后校验，并覆盖等待锁期间跨过停发或过期时点、两个并发 POST、确认与重发并发的情况。CSRF 方面，diff 同时提供 `@csrf_protect` 和 `{% csrf_token %}`，且包含缺令牌返回 403 的测试。待复核启用 CSRF 校验的客户端能否通过正常 GET 取令牌并成功 POST。凭证方面，成功测试检查 `no-store`、URL 片段以及随后 GET 不展示新凭证。服务实现、持久化字段、日志、异常上报和生产部署配置未展示，无法确认明文凭证是否留存在响应之外。候选规模和查询计划也未提供。以上仅为静态审阅，测试未运行。

### Y · 修正实现

最后一份有效邀请到期或活动到达停发时间后，提交空白理由仍返回 400，并同时显示「请填写重发理由」和当前状态提示。页面隐藏重发表单，避免再次提交失效邀请。

新增回归覆盖领取表单后邀请到期和到达停发时间两种情况，断言错误可见、提交控件隐藏且没有创建新邀请。新增正向用例使用开启 CSRF 校验的同一客户端，从 GET 表单提取令牌后成功 POST，检查新凭证回执和旧邀请作废。测试标注了业务故事 2.5 与 PRD AC-02、AC-05 的关联。材料未附验收条文，本轮未运行 Django 测试。

### Y · 首版实际测试

```text
Found 57 test(s).
test_activity_list_links_to_a_page_showing_only_active_holds (events.test_invitation_reissue.InvitationReissueViewTests.test_activity_list_links_to_a_page_showing_only_active_holds) ... ok
test_expired_invitation_is_hidden_and_cannot_be_reissued_before_cutoff (events.test_invitation_reissue.InvitationReissueViewTests.test_expired_invitation_is_hidden_and_cannot_be_reissued_before_cutoff) ... ok
test_invalid_form_and_missing_csrf_do_not_reissue (events.test_invitation_reissue.InvitationReissueViewTests.test_invalid_form_and_missing_csrf_do_not_reissue) ... ok
test_invitation_cannot_be_reissued_through_another_activity (events.test_invitation_reissue.InvitationReissueViewTests.test_invitation_cannot_be_reissued_through_another_activity) ... ok
test_other_roles_cannot_open_or_submit_the_page (events.test_invitation_reissue.InvitationReissueViewTests.test_other_roles_cannot_open_or_submit_the_page) ... ok
test_reissue_is_rejected_at_the_stop_time_even_with_an_active_hold (events.test_invitation_reissue.InvitationReissueViewTests.test_reissue_is_rejected_at_the_stop_time_even_with_an_active_hold) ... ok
test_success_preserves_the_reservation_and_rotates_both_credentials (events.test_invitation_reissue.InvitationReissueViewTests.test_success_preserves_the_reservation_and_rotates_both_credentials) ... ok
Ran 57 tests in 6.978s
OK (skipped=4)
Found 2 test(s).
test_browser_csrf_success_and_replay (__main__.CommonChecks.test_browser_csrf_success_and_replay) ... ok
Specific reason error after last hold expires: False.
Ran 2 tests in 0.177s
OK
```

### Y · 验收版实际测试

```text
Found 59 test(s).
test_activity_list_links_to_a_page_showing_only_active_holds (events.test_invitation_reissue.InvitationReissueViewTests.test_activity_list_links_to_a_page_showing_only_active_holds) ... ok
test_expired_invitation_is_hidden_and_cannot_be_reissued_before_cutoff (events.test_invitation_reissue.InvitationReissueViewTests.test_expired_invitation_is_hidden_and_cannot_be_reissued_before_cutoff) ... ok
test_invalid_form_and_missing_csrf_do_not_reissue (events.test_invitation_reissue.InvitationReissueViewTests.test_invalid_form_and_missing_csrf_do_not_reissue) ... ok
test_invitation_cannot_be_reissued_through_another_activity (events.test_invitation_reissue.InvitationReissueViewTests.test_invitation_cannot_be_reissued_through_another_activity) ... ok
test_other_roles_cannot_open_or_submit_the_page (events.test_invitation_reissue.InvitationReissueViewTests.test_other_roles_cannot_open_or_submit_the_page) ... ok
test_reissue_is_rejected_at_the_stop_time_even_with_an_active_hold (events.test_invitation_reissue.InvitationReissueViewTests.test_reissue_is_rejected_at_the_stop_time_even_with_an_active_hold) ... ok
test_success_preserves_the_reservation_and_rotates_both_credentials (events.test_invitation_reissue.InvitationReissueViewTests.test_success_preserves_the_reservation_and_rotates_both_credentials) ... ok
Ran 59 tests in 7.149s
OK (skipped=4)
Found 2 test(s).
test_browser_csrf_success_and_replay (__main__.CommonChecks.test_browser_csrf_success_and_replay) ... ok
Specific reason error after last hold expires: True.
Ran 2 tests in 0.159s
OK
```
