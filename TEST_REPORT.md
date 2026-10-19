# 运行与功能复现报告

验证日期：2026-10-19。

## 结果

在 Windows 上使用 Python 3.12.14、PyMySQL 1.2.3、MySQL Community Server 8.0.45 实际执行。独立数据库实例监听本机 33316 端口，未启动或修改用户原有 MYSQL80 服务及数据库。16 项集成测试全部通过。

## 原始附件问题与修改

1. 原始 SQL 为数据库指定 utf8mb4_unicode_ci，但表仅指定 utf8mb4，在本次 MySQL 环境中采用 utf8mb4_0900_ai_ci。报名触发器调用存储过程比较字段时出现错误 1267（Illegal mix of collations），导致学生报名和管理员新增报名失败。修复为全部表显式使用 utf8mb4_unicode_ci，同时统一 SET NAMES 排序规则。仓库旧版本已包含表级排序规则修正，本次保留该修正，并同步到附件对应的验证版本。
2. 历史签到样例使用“当前时间减10天”，可能不在活动的10:15至12:00内。现固定为活动当日10:30，符合签到时间约束。
3. 修正 Python 启动说明中的 SQL 文件名，移除对仓库中不存在的保留数据升级脚本的依赖说明；补充依赖清单、运行步骤和复现测试。

## 已验证范围

| 测试 | 主要检查 |
| --- | --- |
| schema_and_views | 11张表、13个触发器、4个视图可查询，样例签到时间合法 |
| login_and_permissions | 学生/管理员登录、错误密码、禁用账号、普通管理员权限 |
| registration_cancel_restore | 报名、重复拒绝、取消、恢复、新签到码 |
| blacklist_and_absence_restrictions | 黑名单和近期缺席拒绝报名、黑名单到期恢复 |
| capacity_window_and_direct_sql_guards | 满额、关闭窗口、数据库直接写入的限制 |
| checkin_and_invalid_codes | 提前签到、错误码、他人码、正常签到、重复签到、签到后取消 |
| automatic_absence_and_cancel_settlement | 活动结束自动缺席、取消活动同步参加记录 |
| queries_and_statistics | 学生/活动查询、4项统计、有效公告、查询不泄露密码列 |
| venue_and_time_guards | 场地容量、活动容量、已引用时段、报名窗口、历史时间保护 |
| password_change_and_user_management | 本人改密、重置密码、禁用/启用 |
| crud_basic_entities | 场地、时段、学生、管理员增改删 |
| crud_related_entities | 活动、公告、黑名单、场地时段、报名窗口增改删 |
| admin_registration_crud | 管理员新增报名、状态修改、同步参加记录、成对删除 |
| attendance_maintenance | 参加记录新增、取消同步、成对删除 |
| last_seat_concurrency | 两个连接争抢最后名额，仅一个成功，无超额 |
| main_student_and_admin_menus | 调用真实main入口、学生查询/公告流程、管理员进入与退出 |

交互测试用固定输入驱动实际程序函数，数据库、事务、存储过程和触发器均真实执行。测试对正常签到场景调整的是临时测试库活动时间。未做长时间压力测试，也不表示所有可能输入和多用户竞态已穷尽验证。

## 复现

按 README 配置 TEST_DB_* 后执行 `python test_system.py`，预期 16 项通过。测试库名随机生成；测试结束清理。生产/已有课程数据库升级不在本次验证范围内，新建 SQL 不应覆盖已有数据库。
