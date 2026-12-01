# 主分支演示与验收证据

2026 年 12 月 1 日在 `a47b9f7` 的代码上，用本机 Chrome 和隔离的 Django 测试库走查完整流程。地点、人员、名额和业务时钟使用模拟数据。演示视频使用这次浏览器画面、实际下载的模拟 Excel 和中文合成旁白。

- [10 分钟演示视频](demo-evidence/campus-event-demo-10min.mp4)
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

- 浏览器走查在 `a47b9f7` 一次完成。该提交的后端代码与 `173e1cb` 相同。SQLite 主分支套件共 81 项，76 项通过，5 项 MySQL 行锁用例跳过。 [集成提交](https://github.com/w2ncf666/campus-event-manager/commit/a47b9f73e9164c0f959d7a721736585cb05055e9)
- `173e1cb` 的 GitHub Actions 使用 MySQL 8.4.13，空库迁移后 81 项全通过，含最后一席竞争用例。 [MySQL CI 日志](https://github.com/w2ncf666/campus-event-manager/actions/runs/46443199987/job/141933492558)
- 真机使用 iPhone 15、Safari 和同一个 Wi-Fi。现场记录连续 10 次从点击到签到按钮入画，范围 0.83–1.30 秒，全部在 2.0 秒内。原录屏未记录测试部署提交号，结果对应录屏中的局域网部署。 [十次原始计时](onsite-validation.md#2026-年-11-月-30-日录屏实测)
