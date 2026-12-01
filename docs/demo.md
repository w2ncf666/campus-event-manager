# 主分支演示与验收证据

2026 年 12 月 1 日在合入 #10 的主分支 `addd4bc` 上，用本机 Chrome 和隔离的 Django 测试库录下实际操作。视频包含 12 个浏览器录制章节、模拟 Excel 回读和中文合成旁白。地点、人员、名额和业务时钟均使用模拟数据，个人凭证和邀请确认码在画面中已遮挡。

- [10 分钟实际操作演示录屏](demo-evidence/campus-event-demo-10min.mp4)
- [浏览器走查记录](demo-evidence/run-result.txt) · [模拟 Excel 文件](demo-evidence/simulation-attendance.xlsx)

## 演示顺序

| 视频时点 | 操作 | 核对结果 |
| --- | --- | --- |
| 00:00–01:15 | 介绍角色与共用名单，回顾 #5 → #7 → #6 → #8 的接入顺序 | 报名、邀请、签到和导出通过活动内的参与者 ID 与同一套席位接起来。 |
| 01:15–03:20 | 发布三席模拟活动，分发个人凭证，依次报名 | 丙、丁、戊获正式席。甲、乙依报名顺序候补。 |
| 03:20–04:45 | 丁和戊退出，负责人依序发两份邀请 | 甲与乙各占一席有效留位，均须最晚 13:30 确认。专属链接与六位码由负责人分别私发。 |
| 04:45–06:40 | 13:29:59 甲接受，签到岗刷新。13:30 乙的邀请到期 | 甲在正式名单沿用 2 号席。3 号留位释放，场内空余一席。 |
| 06:40–07:55 | 14:00 开场后签入甲、登记乙到场并补位 | 乙沿用原参与者 ID，以 3 号席现场补位并同时签到。 |
| 07:55–08:35 | 14:29:59 检查没有释位入口。14:30 手工释放符合条件的丙的席位，丙在阶段缺席后临时补位 | 丙的原报名、释位理由和阶段缺席仍可追溯。 |
| 08:35–09:20 | 16:00 使用财务账号打开统计并导出 Excel | 文件内 5 位模拟人员各一行，最终出席 3 人。丙的释位和阶段缺席留在本人行。 |
| 09:20–10:00 | 展示主分支 CI、浏览器验证和真机测速证据 | 自动化并发、浏览器流程与真机用时各有对应记录。 |

## 一键复核交接

在仓库根目录配置依赖和本地数据库后，用 Django 测试重放 AC-07 的 HTTP 操作与 Excel 回读。测试具备独立的模拟人员和活动时钟。

```powershell
$env:DATABASE_ENGINE = 'sqlite'
.\.venv\Scripts\python.exe backend/manage.py test events.test_onsite_views.OnsiteViewTests.test_ac07_through_staff_views_and_released_person_export events.test_attendance_report events.test_invitation_pages --noinput
```

- 在 `addd4bc` 上重新安装依赖、执行空库迁移、检查是否还有待执行的迁移，并用 `runserver` 实际访问负责人和现场入口。SQLite 套件共 81 项，76 项通过，5 项 MySQL 行锁用例跳过。该提交的后端代码与 `173e1cb` 相同。 [录屏对应主分支提交](https://github.com/w2ncf666/campus-event-manager/commit/addd4bc02fcd335de80e55b4eb0dfce99cfa7c58)
- `173e1cb` 的 GitHub Actions 使用 MySQL 8.4.13，空库迁移后 81 项全通过，含最后一席竞争用例。 [MySQL CI 日志](https://github.com/w2ncf666/campus-event-manager/actions/runs/46443199987/job/141933492558)
- 真机使用 iPhone 15、Safari 和同一个 Wi-Fi。现场记录连续 10 次从点击到签到按钮入画，范围 0.83–1.30 秒，全部在 2.0 秒内。原录屏未记录测试部署提交号，结果对应录屏中的局域网部署。 [十次原始计时](onsite-validation.md#2026-年-11-月-30-日录屏实测)

## 故事验收状态

| 故事 | 验收依据 | 当前状态 |
| --- | --- | --- |
| 1.1、2.1–2.5 公共表与候补 | MySQL 空库迁移、共享席位与报名轮次测试、候补 HTTP 测试及录像验证。另复核同一席位在正式占用后重新空出，旧轮次跳过仍可追溯，原候补可在新轮次恢复顺序。 [PR #5](https://github.com/w2ncf666/campus-event-manager/pull/5) · [PR #8](https://github.com/w2ncf666/campus-event-manager/pull/8) | `done` |
| 1.2–1.4 活动、身份和报名 | 活动发布、本人访问与换发、末席并发、容量口径和退出重报名测试。 [PR #7](https://github.com/w2ncf666/campus-event-manager/pull/7) | `done` |
| 3.2–3.4 补位、释位与导出 | 同席补位签到、到场请求重放、释位与历史、授权导出和 Excel 回读均有对应的自动化证据。 [PR #6](https://github.com/w2ncf666/campus-event-manager/pull/6) | `done` |
| 3.1 签到与晚到保护 | 名单刷新、签到幂等、岗位、晚到和掩码学号用例已通过。真机达到计时门槛，待补测速部署提交号。 [PR #9](https://github.com/w2ncf666/campus-event-manager/pull/9) | `review` |
