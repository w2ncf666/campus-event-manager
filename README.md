# 社团活动报名与候补系统

负责人发布活动并设置报名时间和名额。学生用本场个人凭证报名，满员后进入候补。负责人按空位顺序发邀请，学生接受后，签到岗刷新即可看到正式席位。开场后可签到、按规则释位和补位，财务在活动结束后按权限导出 Excel。

[小组提交版 Word README](README.docx)

## 启动与验证

项目使用 Python 3.14.10、Django 5.2.19、MySQL 8.4.13/InnoDB、mysqlclient 2.2.8 和 Django 模板。先在 PowerShell 中用 `python --version` 确认当前解释器是 Python 3.14，再从仓库根目录启动 SQLite 演示。

```powershell
python -m venv .venv
$env:DATABASE_ENGINE = 'sqlite'
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe backend/manage.py migrate --noinput
.\.venv\Scripts\python.exe backend/manage.py check
.\.venv\Scripts\python.exe backend/manage.py runserver 127.0.0.1:8000 --noreload
```

启动前可参照[模拟活动和岗位初始化](backend/README.md#本地演示活动发布)准备演示数据。负责人从 `http://127.0.0.1:8000/activities/` 进入，签到和财务从 `http://127.0.0.1:8000/onsite/` 进入。学生使用负责人私发的本场链接和凭证。

如果 Python 3.14 通过 Windows 启动器或便携安装使用，创建虚拟环境时可运行 `py -3.14 -m venv .venv`，或把第一条命令中的 `python` 换成 Python 3.14 可执行文件的绝对路径。

另开终端运行 `.\.venv\Scripts\python.exe backend/manage.py test events --noinput`。复验事务并发时，按[后端指南](backend/README.md#迁移与测试)配置 MySQL 连接和测试库。SQLite 会跳过依赖 MySQL 行锁的用例。主分支合入 `173e1cb` 时，MySQL CI 完成空库迁移并通过 81 项测试。 [GitHub Actions 记录](https://github.com/w2ncf666/campus-event-manager/actions/runs/46443199987/job/141933492558)

## 分工与 AI 使用

| 成员 | 实现与验证 |
| --- | --- |
| `w2ncf666` | 公共数据表、席位与候补服务、候补页面、实验 A 和演示整理。[PR #5](https://github.com/w2ncf666/campus-event-manager/pull/5) · [PR #8](https://github.com/w2ncf666/campus-event-manager/pull/8) |
| `wjwu985-hue` | 活动发布、学生凭证、报名、退出重报、复盘整理。[PR #7](https://github.com/w2ncf666/campus-event-manager/pull/7) |
| `Wahahaqingchunbao` | 需求调研、签到、人工释位、现场补位、Excel 导出及手机测速。[PR #6](https://github.com/w2ncf666/campus-event-manager/pull/6) · [PR #9](https://github.com/w2ncf666/campus-event-manager/pull/9) |

- `w2ncf666` 使用 OpenAI Codex 辅助需求和架构文档整理、公共数据表与迁移、候补邀请服务与页面开发，也用于代码评审、主分支联调验证、实验 A 和演示材料整理。实验 A 使用 Codex CLI 0.171.0-alpha.13.2，两组模型均为 `gpt-6.2-sol`，推理设置为 `medium`。
- `Wahahaqingchunbao` 使用 OpenAI Codex（`gpt-6.2-sol`），用于需求整理、现场模块开发、测试、评审和测速记录。
- `wjwu985-hue` 使用 OpenAI Codex（`gpt-6.2-sol`）辅助活动发布、个人凭证、学生报名与退出重报的开发，也用于页面优化、测试复核和复盘整理。

项目按 BMAD-Method 6.12.4（Core + BMM）组织规划与开发。组员核对 PRD 与 ADR、按 PR 复核模块交接，并记录实际决策与理由。 [BMAD 安装说明](docs/bmad-guide.md) · [人机决策日志](decision-log.md)

## 课程材料

- [产品简述](_bmad-output/planning-artifacts/product-brief.md) · [PRD v0.2](_bmad-output/planning-artifacts/PRD.md) · [组会决议与分工](_bmad-output/planning-artifacts/组会决议与分工.md)
- [架构与共用名单](_bmad-output/planning-artifacts/architecture.md) · [项目规约](_bmad-output/planning-artifacts/project-context.md) · [史诗与故事](_bmad-output/planning-artifacts/epics.md) · [冲刺状态](_bmad-output/implementation-artifacts/sprint-status.yaml)
- [10 分钟演示录屏](docs/demo-evidence/campus-event-demo-10min.mp4) · [演示与联调证据](docs/demo.md) · [现场验收与手机测速](docs/onsite-validation.md) · [实验 A](docs/experiment-a.md) · [候补模块决策交接](docs/decision-handoff.md)
- [人机决策日志](decision-log.md) · [项目复盘](retrospective.md)

M1（PRD 评审）和 M2（架构答辩）已通过。根据老师后续通知，按现有需求完成，实验 B 免做。截止前提交本仓库的 GitHub 链接。 [课程 GitHub 仓库](https://github.com/w2ncf666/campus-event-manager)

## 协作

[小组项目上手指南](docs/setup-guide.md) · [环境登记](docs/team-environment.md) · [仓库与环境进度](docs/repository-status.md) · [协作约定](CONTRIBUTING.md)
