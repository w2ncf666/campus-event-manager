# 主分支演示与验收证据

2026-12-01 使用主分支 `ef3cb58` 在本机启动 Django，并用独立 SQLite 演示库准备四场活动。Chrome 自动操作实际页面，在活动负责人、学生、签到岗和财务的独立会话间切换。活动排程用于覆盖报名、开场、释位和结束后的阶段，业务判断使用本机当前时间。录屏时长 10:01，画面附中文字幕，视频无音轨。 [录制对应主分支提交](https://github.com/w2ncf666/campus-event-manager/commit/ef3cb580801c2c64d4c0f530b726ba9acd97d395)

- [实际操作演示录屏](demo-evidence/campus-event-demo-10min.mp4)
- [浏览器走查记录](demo-evidence/run-result.txt) · [录制时实际下载的 Excel](demo-evidence/simulation-attendance.xlsx)

## 演示顺序

| 开始时间 | 操作 | 核对结果 |
| --- | --- | --- |
| 00:00 | A 场发布两席活动，依序报名、退出、发邀请、确认并刷新签到名单 | 甲和乙先获正式席，丙在满额后排候补第 1。甲退出后负责人对 1 号席发出邀请，丙确认后沿用 1 号席。 |
| 04:57 | B 场检查邀请到期，给丁签到，再为戊登记和补位 | 过期确认被拒。戊到场后补入邀请到期释放的 2 号席，并同时签到。 |
| 06:30 | C 场登记辛到场，保留庚的晚到保护，人工释放己的席位，再补位签到 | 两席占满时辛留在现场队列。释位后辛使用 1 号席，系统保留己的释放理由和时间。 |
| 08:21 | 财务核对开放时点，查看已结束的 D 场并下载 Excel | 进行中的 C 场提示结束后开放。D 场有 4 位有效报名人员，最终出席 2 人、缺席 1 人。下载文件经回读确认每人一行，回场乙保留释位和阶段缺席。 |

## 一键复核交接

在仓库根目录配置依赖和本地数据库后，用 Django 测试重放 AC-07 的 HTTP 操作与 Excel 回读。测试具备独立的模拟人员和活动时钟。

```powershell
$env:DATABASE_ENGINE = 'sqlite'
.\.venv\Scripts\python.exe backend/manage.py test events.test_onsite_views.OnsiteViewTests.test_ac07_through_staff_views_and_released_person_export events.test_attendance_report events.test_invitation_pages --noinput
```

- 在 `addd4bc` 上重新安装依赖、执行空库迁移、检查是否还有待执行的迁移，并用 `runserver` 实际访问负责人和现场入口。SQLite 套件共 81 项，76 项通过，5 项 MySQL 行锁用例跳过。该提交的后端代码与 `173e1cb` 相同。 [该轮验证对应提交](https://github.com/w2ncf666/campus-event-manager/commit/addd4bc02fcd335de80e55b4eb0dfce99cfa7c58)
- `173e1cb` 的 GitHub Actions 使用 MySQL 8.4.13，空库迁移后 81 项全通过，含最后一席竞争用例。 [MySQL CI 日志](https://github.com/w2ncf666/campus-event-manager/actions/runs/46443199987/job/141933492558)
- 真机使用 iPhone 15、Safari 和同一个 Wi-Fi。现场记录连续 10 次从点击到签到按钮入画，范围 0.83–1.30 秒，全部在 2.0 秒内。原录屏未记录测试部署提交号，结果对应录屏中的局域网部署。 [十次原始计时](onsite-validation.md#2026-年-11-月-30-日录屏实测)

## 故事验收状态

| 故事 | 验收依据 | 当前状态 |
| --- | --- | --- |
| 1.1、2.1–2.5 公共表与候补 | MySQL 空库迁移、共享席位与报名轮次测试、候补 HTTP 测试及录像验证。另复核同一席位在正式占用后重新空出，旧轮次跳过仍可追溯，原候补可在新轮次恢复顺序。 [PR #5](https://github.com/w2ncf666/campus-event-manager/pull/5) · [PR #8](https://github.com/w2ncf666/campus-event-manager/pull/8) | `done` |
| 1.2–1.4 活动、身份和报名 | 活动发布、本人访问与换发、末席并发、容量口径和退出重报名测试。 [PR #7](https://github.com/w2ncf666/campus-event-manager/pull/7) | `done` |
| 3.2–3.4 补位、释位与导出 | 同席补位签到、到场请求重放、释位与历史、授权导出和 Excel 回读均有对应的自动化证据。 [PR #6](https://github.com/w2ncf666/campus-event-manager/pull/6) | `done` |
| 3.1 签到与晚到保护 | 名单刷新、签到幂等、岗位、晚到和掩码学号用例已通过。真机达到计时门槛，待补测速部署提交号。 [PR #9](https://github.com/w2ncf666/campus-event-manager/pull/9) | `review` |
