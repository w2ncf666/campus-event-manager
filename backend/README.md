# Django 公共数据、候补与现场服务

采用 Python 3.14.10、Django 5.2.19、MySQL 8.4.13/InnoDB 和 mysqlclient 2.2.8。

## 迁移与测试

在仓库根目录创建并启用 Python 3.14.10 的虚拟环境，再进入 `backend` 执行以下命令。

```powershell
python -m pip install -r requirements.txt
python manage.py check
python manage.py migrate --noinput
python manage.py migrate --check
python manage.py test --noinput
```

默认使用本地 SQLite，可运行迁移和顺序测试。运行 MySQL 测试时，先准备一个空的开发库，再通过环境变量配置连接。

| 变量 | 内容 |
| --- | --- |
| `DATABASE_ENGINE` | `mysql` |
| `DATABASE_NAME` | 开发库名称 |
| `DATABASE_HOST`、`DATABASE_PORT` | MySQL 地址和端口 |
| `DATABASE_USER`、`DATABASE_PASSWORD` | 本机开发库账号和密码 |

MySQL 测试账号须能创建和清理专用测试库。GitHub Actions 使用独立的 MySQL 8.4.13 服务运行空库迁移和全部测试。涉及行锁的测试在 SQLite 上跳过。

## 本地演示活动发布

在 `D:\campus-event-manager` 用 PowerShell 执行以下命令。它会在本机 SQLite 中预置两场模拟草稿，每场都有一位负责人和两条已核验的模拟学生记录。报名设为次日截止，随后一天开场。命令会打印负责人账号、密码和活动路径，每次执行会添加一组新的模拟数据。

负责人可以配置已授权的草稿。发布后页面显示活动配置和席位数。发布表单接受 1 至 10,000 个席位，每场活动只初始化一次席位。

```powershell
$env:DATABASE_ENGINE = 'sqlite'
.\.venv\Scripts\python.exe backend/manage.py migrate --noinput
$publishDemoSeed = @'
from datetime import datetime, timedelta
from secrets import token_hex, token_urlsafe

from django.contrib.auth import get_user_model
from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from events.models import Activity, ActivityStaff, Participant

registration_day = timezone.localdate() + timedelta(days=1)
event_day = registration_day + timedelta(days=1)
times = {
    'registration_closes_at': f'{registration_day}T22:00+08:00',
    'invitation_stops_at': f'{event_day}T12:00+08:00',
    'latest_confirmation_at': f'{event_day}T13:30+08:00',
    'starts_at': f'{event_day}T14:00+08:00',
    'release_starts_at': f'{event_day}T14:30+08:00',
    'absence_at': f'{event_day}T15:00+08:00',
    'ends_at': f'{event_day}T16:00+08:00',
}
schedule = {field: datetime.fromisoformat(value) for field, value in times.items()}
suffix = token_hex(4)
password = token_urlsafe(12)
with transaction.atomic():
    for prefix in ('publish-demo', 'other-demo'):
        username = f'{prefix}-{suffix}'
        user = get_user_model().objects.create_user(username, password=password)
        draft = Activity.objects.create(title=username, location='Court 2', capacity=8, **schedule)
        ActivityStaff.objects.create(activity=draft, user=user, role=ActivityStaff.Role.ORGANIZER)
        Participant.objects.bulk_create([
            Participant(activity=draft, name='Demo Student A', student_number='0001'),
            Participant(activity=draft, name='Demo Student B', student_number='0002'),
        ])
        print(username, reverse('activity_publishing', args=[draft.pk]))
print('Demo password:', password)
'@
.\.venv\Scripts\python.exe backend/manage.py shell --no-imports --command $publishDemoSeed
.\.venv\Scripts\python.exe backend/manage.py runserver 127.0.0.1:8000 --noreload
```

1. 打开 `http://127.0.0.1:8000/activities/`，用 `publish-demo-…` 登录并选择同名草稿。
2. 把容量改为 `5`。先将最晚确认改为 `14:01` 并提交，此时开场为 `14:00`，页面会提示时点顺序错误并显示待发布。也可把邀请时限填为 `0`，检查表单会拒绝提交。
3. 将最晚确认恢复为 `13:30`、邀请时限恢复为 `120`，再发布。页面显示「已发布，已创建 5 个席位」。
4. 在独立浏览器会话用 `other-demo-…` 登录，访问终端打印的 `publish-demo-…` 活动路径，应返回 HTTP 403。

### 本人凭证演示

1. 作为本场负责人，从「我负责的活动」打开「个人凭证」，给 `Demo Student A` 点击「发放」。签发页显示学生入口和凭证，负责人可以通过 QQ 私聊转发给本人。名单使用线下核验后录入的 `Participant`。
2. 用另一个浏览器会话打开学生入口，提交个人凭证。活动已发布时，可看到本场活动信息、本人的学号和报名状态。输入学号会被拒绝。
3. 回到负责人名单点击「换发」。在原学生会话刷新本人页面会收到 `403`。原凭证无法重新进入，新凭证进入相同的本人页面。

### 报名、退出和重报演示

1. 新建一组模拟草稿，在负责人页把第一场容量设为 `1` 并发布，给两位模拟学生分别签发个人凭证。
2. 两人各用独立的浏览器会话进入同一场活动。甲点击「提交报名」后成为线上正式，乙提交后显示「候补位置：第 1 位」。
3. 甲点击「退出报名」后页面显示「已退出」。报名截止前点击「重新报名」，甲进入队尾，乙刷新后仍排在第 1 位。

发布、本人身份与报名操作的自动化验收使用独立 SQLite 测试库。在仓库根目录执行：

```powershell
$env:DATABASE_ENGINE = 'sqlite'
.\.venv\Scripts\python.exe backend/manage.py test events.test_activity_publishing events.test_participant_identity events.test_participant_registration --noinput
```

## 共用名单接口

| 模块 | 接入方式 |
| --- | --- |
| 活动和身份 | `Activity` 保存容量和时点。发布时按容量建立 `Seat`，同场核验学号后复用 `Participant`。活动内工作人员岗位通过 `ActivityStaff` 授权。 |
| 报名和退出 | `events.signups.submit_registration` 接收本场已核验的参与者 ID 和本次请求 UUID。重试沿用同一 UUID，重报使用新的 UUID。`withdraw_registration` 针对本轮 `Registration` ID，旧请求重放只返回原轮次。 |
| 候补邀请 | `events.invitations` 提供预览下一位、发出、接受、拒绝、按空位跳过、重发和到期补记。发出时可带上预览的报名 ID 和空位轮次，防止名单刷新前误发给下一位。负责人从发出或重发的结果取得链接标识和六位码。 |
| 签到名单 | `events.seats.seat_assignments(activity_id)` 查询当前占用，接受邀请提交后下次读取可见。`available_seats(activity_id)` 计入有效留位，硬截止一到即可读取空位。 |
| 现场和导出 | 现场服务在 `transaction.atomic()` 内先调用 `lock_activity(activity_id)`，再读取服务端时钟、校验岗位与阶段，使用 `occupy_seat` 或 `release_seat` 操作共用席位。补位占用与 `Attendance` 同事务写入，释位和阶段缺席分别记入 `RosterEvent`。导出用参与者 ID 合并当前签到和历史。 |

上述接口由服务端调用。参与者 ID 来自已核验的本人会话，工作人员 ID 来自已登录账号。首次发出的邀请失效时点由活动配置决定，重发保留原时点和冷却状态。

### 候补页面读取本人会话

在 Django 视图中调用 `events.identity.require_participant_session(request, activity_id=activity_id)`。参数 `activity_id` 是本次访问的活动，返回值的 `activity_id` 和 `participant_id` 均来自服务端核验的会话。页面路径指定参与对象时，可同时传入 `participant_id=目标ID` 做范围校验。缺少会话、凭证已换发或范围不匹配时会抛出 `PermissionDenied`，由 Django 返回 `403`。

接受或拒绝邀请时，先校验会话，再在现有活动事务中锁定活动、重新核验会话。换发与邀请响应使用同一把活动锁。邀请标识和确认码仍从该邀请的表单取得。

```python
from django.db import transaction

from events.identity import require_participant_session
from events.invitations import respond_invitation
from events.seats import lock_activity

student = require_participant_session(request, activity_id=activity_id)
with transaction.atomic():
    lock_activity(student.activity_id)
    student = require_participant_session(request, activity_id=activity_id, reload_session=True)
    result = respond_invitation(student.activity_id, student.participant_id, invite_token, code)
```

示例是接受邀请，拒绝时向 `respond_invitation` 传 `accept=False`。入场凭证只用于在学生入口建立会话。候补表单提交本次操作所需的邀请标识和确认码，由后端从会话读取本人身份。

## 现场签到与财务入口

在 `backend` 运行 `python manage.py runserver`，打开 `http://127.0.0.1:8000/onsite/`。用 Django 账号登录后可打开被分配岗位的活动。已有活动、名单和岗位可直接复用。独立验证时在测试库使用模拟活动与人员数据，通过 `ActivityStaff` 给对应账号分配 `check_in` 或 `finance` 岗位。

- 签到岗可刷新正式名单、给已到场的正式成员签到、确认晚到留言，并在活动配置的释位时点后手动释放符合条件的席位。当前席位、现场队列和释位记录只显示掩码学号。现场登记时按完整学号和姓名核验，再按队列补位。补位与签到使用同一事务。
- 财务在活动结束后可查看出席汇总并下载 `.xlsx`。网页和文件按同一数据口径统计，每人一行，保留原报名、实际入场、释位和阶段缺席记录。
- `events.0002_record_onsite_departure` 增加现场离场事件。`events.0003_presence_request` 为到场与离场记录请求 UUID，状态修改和去重记录同一事务提交。旧请求重试沿用原 UUID，重新到场从刷新的名单提交新请求。已有活动与名单可直接执行增量迁移。

运行 `python manage.py test events.test_onsite_views --noinput` 可重放 AC-07，从 `13:29:59` 接受邀请，到 `14:00` 补位、`14:30` 人工释位，再到 `16:00` 财务导出。测试使用模拟数据及时间，包含真实 HTTP 登录、CSRF、岗位授权和 Excel 回读。真实手机与 Wi-Fi 的 NFR-02 测试需在组内部署环境记录 10 次实际计时。

2026-11-24 用 Python 3.12.2、Django 5.2.19 和 MySQL 8.4.13/InnoDB 验证空库迁移、无待迁移项及全部 38 项自动化测试通过，含两个独立连接争现场最后一席的用例。SQLite 上 34 项通过，4 项行锁用例跳过。

[AC-07、Excel 复验结果及 NFR-02 手机测速说明](../docs/onsite-validation.md)

## 联调用例

- 容量 16、15 席已确认、1 席有效留位时提交新报名，结果为候补。
- 候补待确认时退出并在报名截止前重报，参与者 ID 保持一致。旧报名和邀请可追溯，旧凭证无法确认新轮次。
- 11:50 发出的示例邀请在 13:29:59 接受后出现在共享名单。另一条未确认留位 13:30 起可从共享查询读为空位，供现场模块开场后使用。
- 用两个独立数据库连接争最后一席时，先取得序号者确认，另一人排队。另测两条邀请争同一席，以及接受与退出同时发生。
