"""
校园活动报名与签到系统（完整版）

运行前准备：
1. 新建演示：执行“校园活动系统_新建演示数据库_注释版.sql”。
   保留原数据：备份后执行“校园活动系统_保留数据升级.sql”，设置 DB_NAME=campus_activity_db。
2. 安装依赖：python -m pip install pymysql cryptography
3. 默认数据库连接：root / 123456 / 127.0.0.1:3306 / campus_activity_db_v2
   也可通过环境变量 DB_HOST、DB_PORT、DB_USER、DB_PASSWORD、DB_NAME 修改。

说明：
- 本程序为课程大作业命令行版本，重点覆盖需求表中的信息维护、报名、签到、
  黑名单、统计、登录认证、密码与账号状态管理等功能。
- 密码按课程演示需求直接存储。真实生产系统应使用安全哈希算法存储密码。
"""

from __future__ import annotations

import os
import secrets
import string
from datetime import date, datetime, time
from getpass import getpass
from typing import Any

import pymysql
from pymysql.cursors import DictCursor


# 【配置讲解】连接配置：优先读取DB_*环境变量，否则采用演示默认值；autocommit=False表示显式提交事务。
DB_CONFIG = {
    "host": os.getenv("DB_HOST", "127.0.0.1"),
    "port": int(os.getenv("DB_PORT", "3306")),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", "123456"),
    "database": os.getenv("DB_NAME", "campus_activity_db_v2"),
    "charset": "utf8mb4",
    "cursorclass": DictCursor,
    "autocommit": False,
}


# ========================= 基础工具 =========================

# ==================== 功能讲解：连接MySQL ====================
# 对应函数：get_connection
# 实现步骤：读取连接配置，使用字典游标与手动事务，设置READ COMMITTED隔离级别。
# 讲解要点：事务内读取已提交的最新数据，报名函数另外使用活动行锁。
def get_connection():
    conn = pymysql.connect(**DB_CONFIG)
    with conn.cursor() as cur:
        cur.execute("SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED")
    return conn


# ==================== 功能讲解：生成业务主键 ====================
# 对应函数：make_id
# 实现步骤：将表前缀与随机十六进制字符串拼接，总长度不超过20。
# 讲解要点：随机生成降低碰撞概率，最终唯一性仍由主键约束保证。
def make_id(prefix: str) -> str:
    """随机业务编号，总长不超过20。"""
    return prefix + secrets.token_hex((20-len(prefix))//2)


# ==================== 功能讲解：生成随机签到码 ====================
# 对应函数：make_checkin_code
# 实现步骤：使用secrets从大写字母和数字中选取字符，默认生成8位字符串。
# 讲解要点：签到码与参加记录关联，数据库唯一约束防止重复。
def make_checkin_code(length: int = 8) -> str:
    alphabet = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


# ==================== 功能讲解：通用结果表格输出 ====================
# 对应函数：print_rows
# 实现步骤：根据列名和字段长度计算列宽，逐行打印字典查询结果。
# 讲解要点：列宽最多40个字符；长字段可能被截短，公告全文由专用函数显示。
def print_rows(rows):
    if not rows:
        print("暂无数据。")
        return
    headers = list(rows[0].keys())
    widths = {
        h: min(40, max(len(str(h)), *(len(str(row.get(h, ""))) for row in rows)))
        for h in headers
    }
    print(" | ".join(str(h).ljust(widths[h]) for h in headers))
    print("-+-".join("-" * widths[h] for h in headers))
    for row in rows:
        print(
            " | ".join(
                str(row.get(h, "") if row.get(h, "") is not None else "NULL")[: widths[h]].ljust(widths[h])
                for h in headers
            )
        )


# ==================== 功能讲解：非空文本输入 ====================
# 对应函数：prompt_nonempty
# 实现步骤：读取用户输入，处理默认值、空值和格式错误；不合法时提示重新输入。
# 讲解要点：在输入阶段约束状态，减少误操作；写入数据库时仍由业务规则和数据库约束检查。
def prompt_nonempty(label: str, default: str | None = None) -> str:
    while True:
        suffix = f"[{default}]" if default is not None else ""
        value = input(f"{label}{suffix}：").strip()
        if value:
            return value
        if default is not None:
            return default
        print("该项不能为空，请重新输入。")


# ==================== 功能讲解：整数输入 ====================
# 对应函数：prompt_int
# 实现步骤：读取用户输入，处理默认值、空值和格式错误；不合法时提示重新输入。
# 讲解要点：在输入阶段约束状态，减少误操作；写入数据库时仍由业务规则和数据库约束检查。
def prompt_int(label: str, default: int | None = None, min_value: int | None = None) -> int:
    while True:
        suffix = f"[{default}]" if default is not None else ""
        raw = input(f"{label}{suffix}：").strip()
        if not raw and default is not None:
            return default
        try:
            value = int(raw)
            if min_value is not None and value < min_value:
                print(f"请输入不小于 {min_value} 的整数。")
                continue
            return value
        except ValueError:
            print("请输入正确的整数。")


# ==================== 功能讲解：限定选项输入 ====================
# 对应函数：prompt_choice
# 实现步骤：读取用户输入，处理默认值、空值和格式错误；不合法时提示重新输入。
# 讲解要点：在输入阶段约束状态，减少误操作；写入数据库时仍由业务规则和数据库约束检查。
def prompt_choice(label: str, choices: list[str], default: str | None = None) -> str:
    choice_text = "/".join(choices)
    while True:
        suffix = f"[{default}]" if default is not None else ""
        value = input(f"{label}({choice_text}){suffix}：").strip()
        if not value and default is not None:
            value = default
        if value in choices:
            return value
        print(f"请输入：{choice_text}")


# ==================== 功能讲解：是/否输入 ====================
# 对应函数：prompt_bool
# 实现步骤：读取用户输入，处理默认值、空值和格式错误；不合法时提示重新输入。
# 讲解要点：在输入阶段约束状态，减少误操作；写入数据库时仍由业务规则和数据库约束检查。
def prompt_bool(label: str, default: bool = True) -> bool:
    d = "Y" if default else "N"
    while True:
        raw = input(f"{label}(Y/N)[{d}]：").strip().lower()
        if not raw:
            return default
        if raw in ("y", "yes", "1", "是"):
            return True
        if raw in ("n", "no", "0", "否"):
            return False
        print("请输入 Y 或 N。")


# ==================== 功能讲解：操作二次确认 ====================
# 对应函数：confirm
# 实现步骤：读取用户输入，处理默认值、空值和格式错误；不合法时提示重新输入。
# 讲解要点：在输入阶段约束状态，减少误操作；写入数据库时仍由业务规则和数据库约束检查。
def confirm(label: str) -> bool:
    return prompt_bool(label, False)


# ==================== 功能讲解：日期/时间规范化 ====================
# 对应函数：parse_date_value
# 实现步骤：解析输入并统一输出为YYYY-MM-DD格式，非法日期抛出ValueError。
# 讲解要点：日期必须真实存在；统一补齐月份、日期和时间格式，方便后续比较和SQL写入。
def parse_date_value(raw: str) -> str:
    return datetime.strptime(raw, "%Y-%m-%d").strftime("%Y-%m-%d")


# ==================== 功能讲解：日期/时间规范化 ====================
# 对应函数：parse_datetime_value
# 实现步骤：解析输入并统一输出为YYYY-MM-DD HH:MM:SS格式，非法日期抛出ValueError。
# 讲解要点：日期必须真实存在；统一补齐月份、日期和时间格式，方便后续比较和SQL写入。
def parse_datetime_value(raw: str) -> str:
    return datetime.strptime(raw, "%Y-%m-%d %H:%M:%S").strftime("%Y-%m-%d %H:%M:%S")


# ==================== 功能讲解：日期/时间规范化 ====================
# 对应函数：parse_time_value
# 实现步骤：解析输入并统一输出为HH:MM:SS格式，非法日期抛出ValueError。
# 讲解要点：日期必须真实存在；统一补齐月份、日期和时间格式，方便后续比较和SQL写入。
def parse_time_value(raw: str) -> str:
    return datetime.strptime(raw, "%H:%M:%S").strftime("%H:%M:%S")


# ==================== 功能讲解：日期输入 ====================
# 对应函数：prompt_date
# 实现步骤：读取用户输入，处理默认值、空值和格式错误；不合法时提示重新输入。
# 讲解要点：在输入阶段约束状态，减少误操作；写入数据库时仍由业务规则和数据库约束检查。
def prompt_date(label: str, allow_empty: bool = False, default: str | None = None) -> str:
    while True:
        suffix = f"[{default}]" if default else ""
        raw = input(f"{label} YYYY-MM-DD{suffix}：").strip()
        if not raw:
            if default is not None:
                return default
            if allow_empty:
                return ""
        try:
            return parse_date_value(raw)
        except ValueError:
            print("日期格式错误，例如：2026-09-03")


# ==================== 功能讲解：日期时间输入 ====================
# 对应函数：prompt_datetime
# 实现步骤：读取用户输入，处理默认值、空值和格式错误；不合法时提示重新输入。
# 讲解要点：在输入阶段约束状态，减少误操作；写入数据库时仍由业务规则和数据库约束检查。
def prompt_datetime(label: str, allow_empty: bool = False, default: str | None = None) -> str | None:
    while True:
        suffix = f"[{default}]" if default else ""
        raw = input(f"{label} YYYY-MM-DD HH:MM:SS{suffix}：").strip()
        if not raw:
            if default is not None:
                return default
            if allow_empty:
                return None
        try:
            return parse_datetime_value(raw)
        except ValueError:
            print("时间格式错误，例如：2026-09-03 14:00:00")


# ==================== 功能讲解：时刻输入 ====================
# 对应函数：prompt_time
# 实现步骤：读取用户输入，处理默认值、空值和格式错误；不合法时提示重新输入。
# 讲解要点：在输入阶段约束状态，减少误操作；写入数据库时仍由业务规则和数据库约束检查。
def prompt_time(label: str, default: str | None = None) -> str:
    while True:
        suffix = f"[{default}]" if default else ""
        raw = input(f"{label} HH:MM:SS{suffix}：").strip()
        if not raw and default is not None:
            return default
        try:
            return parse_time_value(raw)
        except ValueError:
            print("时间格式错误，例如：14:00:00")


# ==================== 功能讲解：统一异常捕获与回滚 ====================
# 对应函数：safe_action
# 实现步骤：先回滚遗留事务并结算状态，调用目标函数；捕获输入错误、完整性错误、数据库错误和用户中断。
# 讲解要点：业务函数提交成功后才算完成；异常时回滚未提交操作，避免一次错误退出整个菜单。
def safe_action(conn, func, *args, **kwargs):
    """统一异常捕捉，避免一次错误导致整个程序退出。"""
    try:
        conn.rollback()
        expire_blacklists(conn)
        result = func(conn, *args, **kwargs)
        conn.rollback()
        return result
    except ValueError as exc:
        conn.rollback()
        print(f"操作失败：{exc}")
    except pymysql.IntegrityError as exc:
        conn.rollback()
        message = exc.args[1] if len(exc.args) > 1 else str(exc)
        print(f"操作失败：数据完整性约束不允许该操作。\n数据库提示：{message}")
    except pymysql.MySQLError as exc:
        conn.rollback()
        message = exc.args[1] if len(exc.args) > 1 else str(exc)
        print(f"数据库操作失败：{message}")
    except KeyboardInterrupt:
        conn.rollback()
        print("\n操作已取消。")
    return None


# ==================== 功能讲解：自动结算活动、公告、黑名单和缺席 ====================
# 对应函数：expire_blacklists
# 实现步骤：以数据库时间刷新活动状态、使过期公告/黑名单失效；取消活动同步取消参加记录；结束未签到者标记缺席。
# 讲解要点：先查询编号再单表更新attendance，触发器回写registration，避免外层多表更新冲突；完成后提交。
def expire_blacklists(conn):
    """在登录和每次操作前按数据库时间结算；关闭程序时不运行后台任务。"""
    with conn.cursor() as cur:
        cur.execute("UPDATE blacklist SET status='失效' WHERE status='生效' AND end_date<CURRENT_DATE")
        cur.execute("UPDATE announcement SET status='失效' WHERE status='生效' AND end_time<=NOW()")
        cur.execute("""UPDATE activity SET activity_status=CASE
            WHEN end_time<=NOW() THEN '已结束' WHEN start_time<=NOW() THEN '进行中'
            ELSE '待开始' END WHERE activity_status<>'取消' AND activity_status<>CASE WHEN end_time<=NOW() THEN '已结束' WHEN start_time<=NOW() THEN '进行中' ELSE '待开始' END""")
        # 先读编号，再单表更新，避免 attendance 触发器回写 registration 时
        # 与外层多表 UPDATE 使用同一张表产生 MySQL 1442 错误。
        cur.execute("""SELECT d.attend_id FROM attendance d JOIN registration r ON r.reg_id=d.reg_id
            JOIN activity a ON a.activity_id=r.activity_id
            WHERE a.activity_status='取消' AND d.status<>'已取消'""")
        canceled = [row['attend_id'] for row in cur.fetchall()]
        for attend_id in canceled:
            cur.execute("UPDATE attendance SET status='已取消',checkin_time=NULL WHERE attend_id=%s",(attend_id,))
        cur.execute("""SELECT d.attend_id FROM attendance d JOIN registration r ON r.reg_id=d.reg_id
            JOIN activity a ON a.activity_id=r.activity_id
            WHERE a.end_time<=NOW() AND a.activity_status<>'取消' AND d.status='已报名'""")
        absent = [row['attend_id'] for row in cur.fetchall()]
        for attend_id in absent:
            cur.execute("UPDATE attendance SET status='缺席',checkin_time=NULL WHERE attend_id=%s AND status='已报名'",(attend_id,))
    conn.commit()


# ========================= 登录与密码 =========================

# ==================== 功能讲解：学生登录认证 ====================
# 对应函数：login_student
# 实现步骤：按学号、明文密码和正常状态查询student。
# 讲解要点：本文件使用明文密码进行课程演示；getpass只隐藏输入显示，不代表数据库中已加密。
def login_student(conn, student_id: str, password: str) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT student_id FROM student WHERE student_id=%s AND password=%s AND status='正常'",
            (student_id, password),
        )
        return cur.fetchone() is not None


# ==================== 功能讲解：管理员登录认证 ====================
# 对应函数：login_admin
# 实现步骤：按管理员编号、明文密码和正常状态查询admin。
# 讲解要点：本文件使用明文密码进行课程演示；getpass只隐藏输入显示，不代表数据库中已加密。
def login_admin(conn, admin_id: str, password: str) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT admin_id FROM admin WHERE admin_id=%s AND password=%s AND status='正常'",
            (admin_id, password),
        )
        return cur.fetchone() is not None


# ==================== 功能讲解：修改本人密码 ====================
# 对应函数：change_own_password
# 实现步骤：验证旧密码和新密码输入后更新账号表。
# 讲解要点：本文件使用明文密码进行课程演示；getpass只隐藏输入显示，不代表数据库中已加密。
def change_own_password(conn, role: str, account: str):
    table = "student" if role == "student" else "admin"
    key = "student_id" if role == "student" else "admin_id"
    old_password = getpass("请输入原密码：")
    with conn.cursor() as cur:
        cur.execute(f"SELECT password FROM {table} WHERE {key}=%s", (account,))
        row = cur.fetchone()
        if not row or row["password"] != old_password:
            raise ValueError("原密码错误。")
    new_password = getpass("请输入新密码：")
    if len(new_password) < 6:
        raise ValueError("新密码至少6位。")
    if new_password != getpass("请再次输入新密码："):
        raise ValueError("两次输入的新密码不一致。")
    with conn.cursor() as cur:
        cur.execute(f"UPDATE {table} SET password=%s WHERE {key}=%s", (new_password, account))
    conn.commit()
    print("密码修改成功。")


# ========================= 学生业务 =========================

# ==================== 功能讲解：查询可报名活动 ====================
# 对应函数：query_available_activities
# 实现步骤：联查activity、venue、registration，使用EXISTS判断当前报名日期时段，再按可选条件筛选、分组计数。
# 讲解要点：HAVING排除已满活动；仅显示活动开始前且窗口开放的记录。
def query_available_activities(conn, activity_type="", venue_name="", activity_date=""):
    sql = """
        SELECT a.activity_id, a.activity_name, a.activity_type,
               v.venue_name, v.campus, a.start_time, a.end_time,
               a.max_participants,
               COUNT(CASE WHEN r.status IN ('已报名','已签到') THEN 1 END) AS registered_count
        FROM activity a
        JOIN venue v ON a.venue_id = v.venue_id
        LEFT JOIN registration r ON a.activity_id = r.activity_id
        WHERE a.activity_status IN ('待开始','进行中')
          AND EXISTS (
              SELECT 1 FROM activity_slot ast
              WHERE ast.activity_id=a.activity_id
                AND ast.is_open=TRUE
                AND NOW()>=TIMESTAMP(ast.config_date,(SELECT start_time FROM time_slot WHERE slot_id=ast.slot_id))
                AND NOW()<TIMESTAMP(ast.config_date,(SELECT end_time FROM time_slot WHERE slot_id=ast.slot_id))
                AND a.start_time>NOW()
          )
    """
    params: list[Any] = []
    if activity_type:
        sql += " AND a.activity_type=%s"
        params.append(activity_type)
    if venue_name:
        sql += " AND v.venue_name LIKE %s"
        params.append(f"%{venue_name}%")
    if activity_date:
        sql += " AND DATE(a.start_time)=%s"
        params.append(activity_date)
    sql += """
        GROUP BY a.activity_id, a.activity_name, a.activity_type, v.venue_name,
                 v.campus, a.start_time, a.end_time, a.max_participants
        HAVING registered_count < a.max_participants
        ORDER BY a.start_time
    """
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


# ==================== 功能讲解：检查学生有效黑名单 ====================
# 对应函数：has_active_blacklist
# 实现步骤：查询blacklist中该学生状态为生效且今天处于起止日期内的记录数。
# 讲解要点：本函数直接查询基础表，不是查询黑名单视图；不commit，避免提前结束报名事务。
def has_active_blacklist(conn, student_id: str) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT COUNT(*) AS cnt FROM blacklist
            WHERE student_id=%s AND status='生效'
              AND CURRENT_DATE BETWEEN start_date AND end_date
            """,
            (student_id,),
        )
        return cur.fetchone()["cnt"] > 0


# ==================== 功能讲解：取得最后缺席日期 ====================
# 对应函数：latest_absence_date
# 实现步骤：联查参加、报名、活动，取缺席且未取消活动结束日期的最大值。
# 讲解要点：用于提示原因；不采用易随编辑变化的update_time。
def latest_absence_date(conn, student_id: str):
    with conn.cursor() as cur:
        cur.execute("""SELECT MAX(DATE(a.end_time)) AS last_absence FROM attendance d
            JOIN registration r ON r.reg_id=d.reg_id JOIN activity a ON a.activity_id=r.activity_id
            WHERE d.student_id=%s AND d.status='缺席' AND a.activity_status<>'取消'""", (student_id,))
        return cur.fetchone()['last_absence']


# ==================== 功能讲解：检查一个月缺席限制 ====================
# 对应函数：has_recent_absence
# 实现步骤：查找已结束未取消的缺席活动，判断NOW是否早于活动结束时间加一个日历月。
# 讲解要点：任意一条仍在限制期内就拒绝新报名，边界时刻自动解除对应限制。
def has_recent_absence(conn, student_id: str) -> bool:
    with conn.cursor() as cur:
        cur.execute("""SELECT COUNT(*) AS cnt FROM attendance d
            JOIN registration r ON r.reg_id=d.reg_id JOIN activity a ON a.activity_id=r.activity_id
            WHERE d.student_id=%s AND d.status='缺席' AND a.activity_status<>'取消'
            AND a.end_time<=NOW() AND NOW()<DATE_ADD(a.end_time,INTERVAL 1 MONTH)""", (student_id,))
        return cur.fetchone()['cnt'] > 0


# ==================== 功能讲解：判断当前报名入口是否开放 ====================
# 对应函数：is_activity_open
# 实现步骤：关联activity_slot、time_slot和activity，比较当前时间与配置窗口。
# 讲解要点：窗口左闭右开，而且活动必须尚未开始。
def is_activity_open(conn, activity_id: str) -> bool:
    with conn.cursor() as cur:
        cur.execute("""SELECT COUNT(*) AS cnt FROM activity_slot ast
            JOIN time_slot t ON t.slot_id=ast.slot_id JOIN activity a ON a.activity_id=ast.activity_id
            WHERE ast.activity_id=%s AND ast.is_open=TRUE
            AND NOW()>=TIMESTAMP(ast.config_date,t.start_time)
            AND NOW()<TIMESTAMP(ast.config_date,t.end_time)
            AND NOW()<a.start_time AND a.activity_status='待开始'""", (activity_id,))
        return cur.fetchone()['cnt'] > 0


# ==================== 功能讲解：报名资格集中校验 ====================
# 对应函数：validate_registration_rules
# 实现步骤：依次检查黑名单、近期缺席、开放窗口、账号状态、活动状态及人数上限。
# 讲解要点：恢复取消的报名时也必须重新检查；数据库触发器提供额外约束。
def validate_registration_rules(conn, student_id: str, activity_id: str, exclude_reg_id: str | None = None):
    """应用层再次校验报名规则；数据库触发器作为第二道防线。"""
    if has_active_blacklist(conn, student_id):
        raise ValueError("该学生处于黑名单有效期内，不能报名。")
    if has_recent_absence(conn, student_id):
        last_date = latest_absence_date(conn, student_id)
        raise ValueError(f"该学生近一个月存在缺席记录（最后缺席日期：{last_date}），暂不能报名。")
    if not is_activity_open(conn, activity_id):
        raise ValueError("该活动当前未开放报名。")
    with conn.cursor() as cur:
        cur.execute("SELECT status FROM student WHERE student_id=%s", (student_id,))
        student = cur.fetchone()
        if not student or student["status"] != "正常":
            raise ValueError("学生账号不存在或已禁用。")
        cur.execute(
            "SELECT activity_status,max_participants FROM activity WHERE activity_id=%s",
            (activity_id,),
        )
        activity = cur.fetchone()
        if not activity:
            raise ValueError("活动不存在。")
        if activity["activity_status"] not in ("待开始", "进行中"):
            raise ValueError("活动当前状态不允许报名。")
        sql = "SELECT COUNT(*) AS cnt FROM registration WHERE activity_id=%s AND status IN ('已报名','已签到')"
        params = [activity_id]
        if exclude_reg_id:
            sql += " AND reg_id<>%s"
            params.append(exclude_reg_id)
        cur.execute(sql, params)
        if cur.fetchone()["cnt"] >= activity["max_participants"]:
            raise ValueError("活动报名人数已满。")


# ==================== 功能讲解：报名与恢复报名 ====================
# 对应函数：register_activity
# 实现步骤：先结算业务并锁定活动，验证资格和重复报名；创建或恢复报名，生成签到码并同步参加记录。
# 讲解要点：两张表在一个事务中写入，全部成功再提交；失败交给调用方回滚。
def register_activity(conn, student_id: str, activity_id: str):
    expire_blacklists(conn)
    with conn.cursor() as cur:
        cur.execute("SELECT activity_id FROM activity WHERE activity_id=%s FOR UPDATE", (activity_id,))
    validate_registration_rules(conn, student_id, activity_id)

    with conn.cursor() as cur:
        cur.execute(
            "SELECT reg_id, status FROM registration WHERE student_id=%s AND activity_id=%s",
            (student_id, activity_id),
        )
        existing = cur.fetchone()
        if existing and existing["status"] != "已取消":
            raise ValueError("不能重复报名同一活动。")

        if existing and existing["status"] == "已取消":
            reg_id = existing["reg_id"]
            cur.execute(
                "UPDATE registration SET status='已报名', reg_time=NOW() WHERE reg_id=%s",
                (reg_id,),
            )
            cur.execute("SELECT attend_id FROM attendance WHERE reg_id=%s", (reg_id,))
            atd = cur.fetchone()
            code = make_checkin_code()
            if atd:
                cur.execute(
                    "UPDATE attendance SET status='已报名', checkin_code=%s, checkin_time=NULL WHERE reg_id=%s",
                    (code, reg_id),
                )
            else:
                cur.execute(
                    """
                    INSERT INTO attendance(attend_id,reg_id,student_id,checkin_code,status)
                    VALUES(%s,%s,%s,%s,'已报名')
                    """,
                    (make_id("AT"), reg_id, student_id, code),
                )
        else:
            reg_id = make_id("R")
            code = make_checkin_code()
            cur.execute(
                """
                INSERT INTO registration(reg_id,student_id,activity_id,reg_time,status)
                VALUES(%s,%s,%s,NOW(),'已报名')
                """,
                (reg_id, student_id, activity_id),
            )
            cur.execute(
                """
                INSERT INTO attendance(attend_id,reg_id,student_id,checkin_code,status)
                VALUES(%s,%s,%s,%s,'已报名')
                """,
                (make_id("AT"), reg_id, student_id, code),
            )
    conn.commit()
    print(f"报名成功。签到码：{code}（请妥善保存）")


# ==================== 功能讲解：学生签到 ====================
# 对应函数：check_in
# 实现步骤：锁定活动并查找属于当前学生、状态正确且码匹配的报名，确认活动正在举行后更新attendance。
# 讲解要点：账号需正常；签到码区分大小写；AFTER UPDATE触发器同步registration状态。
def check_in(conn, student_id: str, activity_id: str, checkin_code: str):
    with conn.cursor() as cur:
        cur.execute("SELECT activity_id FROM activity WHERE activity_id=%s FOR UPDATE", (activity_id,))
        cur.execute("""SELECT d.attend_id FROM attendance d
            JOIN registration r ON r.reg_id=d.reg_id JOIN activity a ON a.activity_id=r.activity_id
            JOIN student s ON s.student_id=d.student_id
            WHERE d.student_id=%s AND r.activity_id=%s AND BINARY d.checkin_code=BINARY %s
            AND d.status='已报名' AND r.status='已报名' AND s.status='正常'
            AND a.activity_status<>'取消' AND NOW()>=a.start_time AND NOW()<a.end_time FOR UPDATE""",
            (student_id,activity_id,checkin_code))
        row=cur.fetchone()
        if not row:
            raise ValueError('签到失败：请确认活动正在进行、账号正常、尚未签到且签到码正确。')
        cur.execute("UPDATE attendance SET status='已签到',checkin_time=NOW() WHERE attend_id=%s", (row['attend_id'],))
    conn.commit()
    print('签到成功。')


# ==================== 功能讲解：取消报名 ====================
# 对应函数：cancel_registration
# 实现步骤：查询本人报名，确认仍为已报名且数据库当前时间早于活动开始，再把参加状态改为已取消。
# 讲解要点：保留历史而非物理删除；触发器同步报名状态，名额统计排除取消记录。
def cancel_registration(conn, student_id: str, activity_id: str):
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT r.reg_id,a.start_time,r.status,NOW() AS server_now
            FROM registration r JOIN activity a ON r.activity_id=a.activity_id
            WHERE r.student_id=%s AND r.activity_id=%s
            """,
            (student_id, activity_id),
        )
        row = cur.fetchone()
        if not row:
            raise ValueError("没有找到该活动的报名记录。")
        if row["status"] != "已报名":
            raise ValueError("当前状态不能取消报名。")
        if row["start_time"] <= row["server_now"]:
            raise ValueError("活动已经开始，不能取消报名。")
        cur.execute("UPDATE attendance SET status='已取消' WHERE reg_id=%s", (row["reg_id"],))
    conn.commit()
    print("报名已取消。")


# ==================== 功能讲解：查询本人报名记录 ====================
# 对应函数：query_my_registrations
# 实现步骤：按学生学号与报名日期范围联表查询本人报名、场地和签到状态。
# 讲解要点：SQL使用参数传递输入值，数据库操作异常由上层菜单统一处理。
def query_my_registrations(conn, student_id: str, start_date="", end_date=""):
    if start_date and end_date and start_date>end_date:
        raise ValueError("开始日期不能晚于结束日期。")
    sql = """
        SELECT r.reg_id,a.activity_id,a.activity_name,v.venue_name,r.reg_time,
               r.status AS registration_status,atd.status AS attendance_status,
               atd.checkin_code,atd.checkin_time
        FROM registration r
        JOIN activity a ON r.activity_id=a.activity_id
        JOIN venue v ON a.venue_id=v.venue_id
        LEFT JOIN attendance atd ON r.reg_id=atd.reg_id
        WHERE r.student_id=%s
    """
    params: list[Any] = [student_id]
    if start_date:
        sql += " AND DATE(r.reg_time)>=%s"
        params.append(start_date)
    if end_date:
        sql += " AND DATE(r.reg_time)<=%s"
        params.append(end_date)
    sql += " ORDER BY r.reg_time DESC"
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


# ========================= 管理员查询 =========================

# ==================== 功能讲解：搜索学生信息 ====================
# 对应函数：search_students
# 实现步骤：组合学号、姓名、年级、专业等条件查询学生。
# 讲解要点：SQL使用参数传递输入值，数据库操作异常由上层菜单统一处理。
def search_students(conn, keyword="", student_id="", name="", grade="", major=""):
    sql = "SELECT student_id,name,grade,major,class_name,phone,status FROM student WHERE 1=1"
    params: list[Any] = []
    if keyword:
        sql += " AND (student_id LIKE %s OR name LIKE %s OR class_name LIKE %s OR grade LIKE %s OR major LIKE %s)"
        kw = f"%{keyword}%"
        params.extend([kw, kw, kw, kw, kw])
    if student_id:
        sql += " AND student_id LIKE %s"
        params.append(f"%{student_id}%")
    if name:
        sql += " AND name LIKE %s"
        params.append(f"%{name}%")
    if grade:
        sql += " AND grade LIKE %s"
        params.append(f"%{grade}%")
    if major:
        sql += " AND major LIKE %s"
        params.append(f"%{major}%")
    sql += " ORDER BY student_id"
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


# ==================== 功能讲解：管理员查询学生报名 ====================
# 对应函数：query_student_registrations
# 实现步骤：联查学生、报名、活动和参加信息，按学生属性过滤。
# 讲解要点：SQL使用参数传递输入值，数据库操作异常由上层菜单统一处理。
def query_student_registrations(conn, student_id="", name="", grade="", major="", start_date="", end_date=""):
    sql = """
        SELECT s.student_id,s.name,s.grade,s.major,s.class_name,
               a.activity_id,a.activity_name,r.reg_time,r.status AS registration_status,
               atd.status AS attendance_status,atd.checkin_time
        FROM student s
        JOIN registration r ON s.student_id=r.student_id
        JOIN activity a ON r.activity_id=a.activity_id
        LEFT JOIN attendance atd ON r.reg_id=atd.reg_id
        WHERE 1=1
    """
    params: list[Any] = []
    for column, value in [("s.student_id", student_id), ("s.name", name), ("s.grade", grade), ("s.major", major)]:
        if value:
            sql += f" AND {column} LIKE %s"
            params.append(f"%{value}%")
    if start_date:
        sql += " AND DATE(r.reg_time)>=%s"
        params.append(start_date)
    if end_date:
        sql += " AND DATE(r.reg_time)<=%s"
        params.append(end_date)
    sql += " ORDER BY r.reg_time DESC"
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


# ==================== 功能讲解：管理员查询活动报名 ====================
# 对应函数：query_activity_registrations
# 实现步骤：从活动表出发左连接报名和学生，按活动信息组合筛选。
# 讲解要点：SQL使用参数传递输入值，数据库操作异常由上层菜单统一处理。
def query_activity_registrations(
    conn, activity_id="", activity_name="", venue_name="", activity_type="", activity_date=""
):
    sql = """
        SELECT a.activity_id,a.activity_name,v.venue_name,a.activity_type,DATE(a.start_time) AS activity_date,
               s.student_id,s.name,r.reg_time,r.status AS registration_status,
               atd.status AS attendance_status,atd.checkin_time
        FROM activity a
        JOIN venue v ON a.venue_id=v.venue_id
        LEFT JOIN registration r ON a.activity_id=r.activity_id
        LEFT JOIN student s ON r.student_id=s.student_id
        LEFT JOIN attendance atd ON r.reg_id=atd.reg_id
        WHERE 1=1
    """
    params: list[Any] = []
    fields = [
        ("a.activity_id", activity_id),
        ("a.activity_name", activity_name),
        ("v.venue_name", venue_name),
        ("a.activity_type", activity_type),
    ]
    for column, value in fields:
        if value:
            sql += f" AND {column} LIKE %s"
            params.append(f"%{value}%")
    if activity_date:
        sql += " AND DATE(a.start_time)=%s"
        params.append(activity_date)
    sql += " ORDER BY a.start_time,r.reg_time"
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


# ========================= 活动开放设置 =========================

# ==================== 功能讲解：查询活动开放配置 ====================
# 对应函数：list_activity_slots
# 实现步骤：联查活动报名配置、时段、场地，展示配置日期和状态。
# 讲解要点：SQL使用参数传递输入值，数据库操作异常由上层菜单统一处理。
def list_activity_slots(conn, activity_id=""):
    sql = """
        SELECT ast.config_id,ast.activity_id,a.activity_name,ast.config_date,
               ast.slot_id,t.slot_name,t.start_time,t.end_time,ast.is_open,
               v.venue_name
        FROM activity_slot ast
        JOIN activity a ON ast.activity_id=a.activity_id
        JOIN time_slot t ON ast.slot_id=t.slot_id
        JOIN venue v ON a.venue_id=v.venue_id
        WHERE 1=1
    """
    params = []
    if activity_id:
        sql += " AND ast.activity_id=%s"
        params.append(activity_id)
    sql += " ORDER BY ast.config_date,t.start_time"
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


# ==================== 功能讲解：设置报名开放窗口 ====================
# 对应函数：set_activity_availability
# 实现步骤：交互输入活动、日期、时段和开关，更新已有窗口或插入新窗口。
# 讲解要点：配置的是报名入口窗口，与场地实际使用时间分离；相同活动、日期、时段优先更新已有记录。
def set_activity_availability(conn):
    """配置的是报名入口的开放窗口，与场地实际使用时间分离。"""
    activity_id=prompt_nonempty('活动编号')
    config_date=prompt_date('报名开放日期')
    with conn.cursor() as cur:
        cur.execute('SELECT slot_id,slot_name,start_time,end_time FROM time_slot ORDER BY start_time')
        print_rows(cur.fetchall())
    slot_id=prompt_nonempty('报名开放时段编号')
    is_open=prompt_bool('是否开放报名', True)
    with conn.cursor() as cur:
        cur.execute('SELECT config_id FROM activity_slot WHERE activity_id=%s AND slot_id=%s AND config_date=%s FOR UPDATE',
                    (activity_id,slot_id,config_date))
        row=cur.fetchone()
        if row:
            cur.execute('UPDATE activity_slot SET is_open=%s WHERE config_id=%s',(is_open,row['config_id']))
        else:
            cur.execute('INSERT INTO activity_slot(config_id,activity_id,slot_id,config_date,is_open) VALUES(%s,%s,%s,%s,%s)',
                        (make_id('AS'),activity_id,slot_id,config_date,is_open))
    conn.commit()
    print('报名开放窗口已保存；只有窗口内且活动开始前才能报名。')


# ========================= 黑名单管理 =========================

# ==================== 功能讲解：查询黑名单列表 ====================
# 对应函数：list_blacklists
# 实现步骤：联查黑名单与学生，显示限制期限、原因和设置者。
# 讲解要点：SQL使用参数传递输入值，数据库操作异常由上层菜单统一处理。
def list_blacklists(conn):
    expire_blacklists(conn)
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT b.blacklist_id,b.student_id,s.name,s.grade,s.major,b.start_date,b.end_date,
                   b.status,b.reason,b.admin_id
            FROM blacklist b JOIN student s ON b.student_id=s.student_id
            ORDER BY b.create_time DESC
            """
        )
        return cur.fetchall()


# ==================== 功能讲解：搜索并选择学生 ====================
# 对应函数：choose_student
# 实现步骤：根据关键字列出学生，要求所选学号必须位于查询结果中。
# 讲解要点：最终提交学号必须属于搜索结果，避免选到不相关的学生。
def choose_student(conn) -> str:
    keyword = prompt_nonempty("输入学生学号/姓名/年级/专业关键字")
    rows = search_students(conn, keyword=keyword)
    print_rows(rows)
    if not rows:
        raise ValueError("未找到学生。")
    student_id = prompt_nonempty("请选择学生学号")
    if not any(row["student_id"] == student_id for row in rows):
        raise ValueError("所选学号不在查询结果中。")
    return student_id


# ==================== 功能讲解：添加黑名单 ====================
# 对应函数：add_blacklist
# 实现步骤：选择学生并校验起止日期，插入当前管理员设置的限制记录。
# 讲解要点：SQL使用参数传递输入值，数据库操作异常由上层菜单统一处理。
def add_blacklist(conn, admin_id: str):
    student_id = choose_student(conn)
    start_date = prompt_date("开始日期", default=date.today().isoformat())
    end_date = prompt_date("结束日期")
    if start_date > end_date:
        raise ValueError("开始日期不能晚于结束日期。")
    reason = input("原因(可空)：").strip()
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO blacklist(blacklist_id,student_id,start_date,end_date,status,reason,admin_id)
            VALUES(%s,%s,%s,%s,'生效',%s,%s)
            """,
            (make_id("B"), student_id, start_date, end_date, reason or None, admin_id),
        )
    conn.commit()
    print("黑名单添加成功。")


# ==================== 功能讲解：修改黑名单状态和期限 ====================
# 对应函数：modify_blacklist
# 实现步骤：读取原黑名单，修改状态、日期和原因后提交。
# 讲解要点：SQL使用参数传递输入值，数据库操作异常由上层菜单统一处理。
def modify_blacklist(conn):
    print_rows(list_blacklists(conn))
    blacklist_id = prompt_nonempty("黑名单编号")
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM blacklist WHERE blacklist_id=%s", (blacklist_id,))
        row = cur.fetchone()
        if not row:
            raise ValueError("黑名单记录不存在。")
    status = prompt_choice("状态", ["生效", "失效"], row["status"])
    start_date = prompt_date("开始日期", default=str(row["start_date"]))
    end_date = prompt_date("结束日期", default=str(row["end_date"]))
    if start_date > end_date:
        raise ValueError("开始日期不能晚于结束日期。")
    reason = input(f"原因[当前：{row['reason'] or ''}]（留空保持不变）：").strip()
    with conn.cursor() as cur:
        if reason:
            cur.execute(
                "UPDATE blacklist SET status=%s,start_date=%s,end_date=%s,reason=%s WHERE blacklist_id=%s",
                (status, start_date, end_date, reason, blacklist_id),
            )
        else:
            cur.execute(
                "UPDATE blacklist SET status=%s,start_date=%s,end_date=%s WHERE blacklist_id=%s",
                (status, start_date, end_date, blacklist_id),
            )
    conn.commit()
    print("黑名单修改成功。")


# ========================= 统计分析 =========================

# ==================== 功能讲解：限制排序方向 ====================
# 对应函数：normalize_order
# 实现步骤：仅识别ASC，其余按DESC处理。
# 讲解要点：SQL排序关键字不能作为普通值参数，必须使用固定白名单。
def normalize_order(raw: str) -> str:
    return "ASC" if raw.upper() == "ASC" else "DESC"


# ==================== 功能讲解：活动热度统计 ====================
# 对应函数：statistics_activity_heat
# 实现步骤：按活动开始日期筛选，分组统计非取消报名数并排序。
# 讲解要点：本函数直接联表查询并聚合，不是通过SQL文件中定义的汇总视图查询。
def statistics_activity_heat(conn, start_date: str, end_date: str, order: str):
    if start_date and end_date and start_date>end_date:
        raise ValueError("开始日期不能晚于结束日期。")
    order = normalize_order(order)
    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT a.activity_id,a.activity_name,a.activity_type,v.venue_name,
                   COUNT(CASE WHEN r.status<>'已取消' THEN 1 END) AS registration_count
            FROM activity a
            JOIN venue v ON a.venue_id=v.venue_id
            LEFT JOIN registration r ON a.activity_id=r.activity_id
            WHERE DATE(a.start_time) BETWEEN %s AND %s
            GROUP BY a.activity_id,a.activity_name,a.activity_type,v.venue_name
            ORDER BY registration_count {order},a.activity_id
            """,
            (start_date, end_date),
        )
        return cur.fetchall()


# ==================== 功能讲解：场地利用率统计 ====================
# 对应函数：statistics_venue_usage
# 实现步骤：判断活动与可用时段的时间重叠，按场地计算时段占用率。
# 讲解要点：本函数直接联表查询并聚合，不是通过SQL文件中定义的汇总视图查询。
def statistics_venue_usage(conn, start_date: str, end_date: str, order: str):
    if start_date and end_date and start_date>end_date:
        raise ValueError("开始日期不能晚于结束日期。")
    order=normalize_order(order)
    with conn.cursor() as cur:
        cur.execute(f"""SELECT v.venue_id,v.venue_name,v.campus,
            COUNT(vs.record_id) AS available_slot_count,
            COALESCE(SUM(EXISTS(SELECT 1 FROM activity a WHERE a.venue_id=v.venue_id
                AND a.activity_status<>'取消' AND a.start_time<TIMESTAMP(vs.available_date,t.end_time)
                AND a.end_time>TIMESTAMP(vs.available_date,t.start_time))),0) AS used_slot_count,
            COALESCE(ROUND(100.0*SUM(EXISTS(SELECT 1 FROM activity a WHERE a.venue_id=v.venue_id
                AND a.activity_status<>'取消' AND a.start_time<TIMESTAMP(vs.available_date,t.end_time)
                AND a.end_time>TIMESTAMP(vs.available_date,t.start_time)))/NULLIF(COUNT(vs.record_id),0),2),0) AS utilization_rate
            FROM venue v LEFT JOIN venue_slot vs ON vs.venue_id=v.venue_id AND vs.is_available=TRUE
                AND vs.available_date BETWEEN %s AND %s
            LEFT JOIN time_slot t ON t.slot_id=vs.slot_id
            GROUP BY v.venue_id,v.venue_name,v.campus ORDER BY utilization_rate {order},v.venue_id""",(start_date,end_date))
        return cur.fetchall()


# ==================== 功能讲解：活跃学生统计 ====================
# 对应函数：statistics_active_students
# 实现步骤：按签到日期范围，分组统计学生已签到次数并降序排列。
# 讲解要点：本函数直接联表查询并聚合，不是通过SQL文件中定义的汇总视图查询。
def statistics_active_students(conn, start_date: str, end_date: str):
    if start_date and end_date and start_date>end_date:
        raise ValueError("开始日期不能晚于结束日期。")
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT s.student_id,s.name,s.grade,s.major,COUNT(atd.attend_id) AS checkin_count
            FROM student s
            LEFT JOIN attendance atd ON s.student_id=atd.student_id
                 AND atd.status='已签到' AND DATE(atd.checkin_time) BETWEEN %s AND %s
            GROUP BY s.student_id,s.name,s.grade,s.major
            ORDER BY checkin_count DESC,s.student_id
            """,
            (start_date, end_date),
        )
        return cur.fetchall()


# ==================== 功能讲解：缺席学生统计 ====================
# 对应函数：statistics_absent_students
# 实现步骤：按活动结束日期范围，分组统计学生缺席次数并降序排列。
# 讲解要点：本函数直接联表查询并聚合，不是通过SQL文件中定义的汇总视图查询。
def statistics_absent_students(conn, start_date: str, end_date: str):
    if start_date and end_date and start_date>end_date:
        raise ValueError("开始日期不能晚于结束日期。")
    with conn.cursor() as cur:
        cur.execute("""SELECT s.student_id,s.name,s.grade,s.major,COUNT(x.attend_id) AS absent_count
            FROM student s LEFT JOIN (SELECT d.attend_id,d.student_id FROM attendance d
                JOIN registration r ON r.reg_id=d.reg_id JOIN activity a ON a.activity_id=r.activity_id
                WHERE d.status='缺席' AND a.activity_status<>'取消' AND DATE(a.end_time) BETWEEN %s AND %s) x
            ON x.student_id=s.student_id GROUP BY s.student_id,s.name,s.grade,s.major
            ORDER BY absent_count DESC,s.student_id""",(start_date,end_date))
        return cur.fetchall()


# ==================== 功能讲解：输出文本统计图 ====================
# 对应函数：print_bar_chart
# 实现步骤：将数量按最大值归一化，输出文本条形图。
# 讲解要点：取前15条结果，用相对于最大值的长度显示文本条形图；不是图形界面图表。
def print_bar_chart(rows, label_key: str, value_key: str, title: str):
    if not rows:
        return
    values = [float(row.get(value_key) or 0) for row in rows]
    max_value = max(values) if values else 0
    if max_value <= 0:
        return
    print(f"\n{title}（文本图）")
    for row, value in zip(rows[:15], values[:15]):
        length = int(value / max_value * 30) if max_value else 0
        print(f"{str(row[label_key])[:18]:18} | {'█' * length} {value:g}")


# ==================== 功能讲解：统计功能菜单 ====================
# 对应函数：statistics_menu
# 实现步骤：接收统计类型和日期，调用对应统计函数。
# 讲解要点：本函数直接联表查询并聚合，不是通过SQL文件中定义的汇总视图查询。
def statistics_menu(conn):
    while True:
        print("\n统计分析：1.活动热度 2.场地利用率 3.活跃学生 4.缺席学生 0.返回")
        choice = input("请选择：").strip()
        if choice == "0":
            return
        start_date = prompt_date("开始日期")
        end_date = prompt_date("结束日期")
        if start_date > end_date:
            print("开始日期不能晚于结束日期。")
            continue
        if choice == "1":
            order = prompt_choice("排序", ["ASC", "DESC"], "DESC")
            rows = statistics_activity_heat(conn, start_date, end_date, order)
            print_rows(rows)
            print_bar_chart(rows, "activity_name", "registration_count", "活动热度")
        elif choice == "2":
            order = prompt_choice("排序", ["ASC", "DESC"], "DESC")
            rows = statistics_venue_usage(conn, start_date, end_date, order)
            print_rows(rows)
            print_bar_chart(rows, "venue_name", "utilization_rate", "场地利用率(%)")
        elif choice == "3":
            rows = statistics_active_students(conn, start_date, end_date)
            print_rows(rows)
            print_bar_chart(rows, "name", "checkin_count", "活跃学生")
        elif choice == "4":
            rows = statistics_absent_students(conn, start_date, end_date)
            print_rows(rows)
            print_bar_chart(rows, "name", "absent_count", "缺席学生")
        else:
            print("无效选项。")


# ========================= 全实体信息维护（CRUD） =========================
# 【配置讲解】通用维护字段配置：每项依次为字段名、中文提示、数据类型、是否必填、默认值；增改函数按此自动收集输入。
FIELD_CONFIG = {
    "venue": [
        ("venue_id", "场地编号", "str", True, None),
        ("venue_name", "场地名称", "str", True, None),
        ("contact_phone", "联系电话", "str", False, None),
        ("campus", "所在校区", "str", True, None),
        ("max_capacity", "最大容纳人数", "int", True, None),
    ],
    "time_slot": [
        ("slot_id", "时段编号", "str", True, None),
        ("slot_name", "时段名称", "str", True, None),
        ("start_time", "开始时间", "time", True, None),
        ("end_time", "结束时间", "time", True, None),
    ],
    "student": [
        ("student_id", "学号", "str", True, None),
        ("name", "姓名", "str", True, None),
        ("password", "登录密码", "str", True, "123456"),
        ("class_name", "班级", "str", True, None),
        ("grade", "年级", "str", True, None),
        ("major", "专业", "str", True, None),
        ("phone", "手机号码", "str", False, None),
        ("status", "账号状态", "choice:正常|禁用", True, "正常"),
    ],
    "admin": [
        ("admin_id", "管理员编号", "str", True, None),
        ("name", "姓名", "str", True, None),
        ("password", "登录密码", "str", True, "123456"),
        ("role", "角色", "choice:超级管理员|普通管理员", True, "普通管理员"),
        ("status", "账号状态", "choice:正常|禁用", True, "正常"),
    ],
    "activity": [
        ("activity_id", "活动编号", "str", True, None),
        ("activity_name", "活动名称", "str", True, None),
        ("venue_id", "举办场地编号", "str", True, None),
        ("activity_type", "活动类型", "str", True, None),
        ("max_participants", "最大参与人数", "int", True, None),
        ("start_time", "开始时间", "datetime", True, None),
        ("end_time", "结束时间", "datetime", True, None),
        ("activity_status", "活动状态", "choice:待开始|进行中|已结束|取消", True, "待开始"),
    ],
    "announcement": [
        ("announce_id", "公告编号", "str", True, None),
        ("content", "公告内容", "str", True, None),
        ("status", "公告状态", "choice:生效|失效", True, "生效"),
        ("start_time", "开始时间", "datetime", True, None),
        ("end_time", "结束时间", "datetime", True, None),
        ("admin_id", "发布者编号", "str", True, None),
    ],
    "blacklist": [
        ("blacklist_id", "黑名单编号", "str", True, None),
        ("student_id", "学生编号", "str", True, None),
        ("start_date", "开始日期", "date", True, None),
        ("end_date", "结束日期", "date", True, None),
        ("status", "状态", "choice:生效|失效", True, "生效"),
        ("reason", "原因", "str", False, None),
        ("admin_id", "设置者编号", "str", True, None),
    ],
    "venue_slot": [
        ("record_id", "记录编号", "str", True, None),
        ("slot_id", "时段编号", "str", True, None),
        ("venue_id", "场地编号", "str", True, None),
        ("available_date", "日期", "date", True, None),
        ("is_available", "是否可用", "bool", True, True),
    ],
    "activity_slot": [
        ("config_id", "配置编号", "str", True, None),
        ("activity_id", "活动编号", "str", True, None),
        ("slot_id", "时段编号", "str", True, None),
        ("config_date", "日期", "date", True, None),
        ("is_open", "是否开放报名", "bool", True, True),
    ],
    "registration": [
        ("reg_id", "报名编号", "str", True, None),
        ("student_id", "学号", "str", True, None),
        ("activity_id", "活动编号", "str", True, None),
        ("reg_time", "报名时间", "datetime", True, None),
        ("status", "报名状态", "choice:已报名|已签到|已取消|缺席", True, "已报名"),
    ],
    "attendance": [
        ("attend_id", "参加记录编号", "str", True, None),
        ("reg_id", "报名编号", "str", True, None),
        ("student_id", "学号", "str", True, None),
        ("checkin_code", "签到码", "str", True, None),
        ("status", "参加状态", "choice:已报名|已签到|已取消|缺席", True, "已报名"),
        ("checkin_time", "签到时间", "datetime_nullable", False, None),
    ],
}

# 【配置讲解】菜单编号映射：把用户输入的编号转换为数据库表名和中文实体名称。
ENTITY_INFO = {
    "1": ("venue", "场地"),
    "2": ("activity", "活动"),
    "3": ("time_slot", "时段"),
    "4": ("venue_slot", "场地可用时段"),
    "5": ("student", "学生"),
    "6": ("registration", "报名"),
    "7": ("attendance", "活动参加/签到"),
    "8": ("announcement", "公告"),
    "9": ("blacklist", "黑名单"),
    "10": ("admin", "管理员"),
    "11": ("activity_slot", "活动报名开放时段"),
}

# 【配置讲解】主键映射：通用查询、修改和删除函数用它定位目标记录，表名来自固定配置。
PK_MAP = {
    "venue": "venue_id",
    "activity": "activity_id",
    "time_slot": "slot_id",
    "venue_slot": "record_id",
    "student": "student_id",
    "registration": "reg_id",
    "attendance": "attend_id",
    "announcement": "announce_id",
    "blacklist": "blacklist_id",
    "admin": "admin_id",
    "activity_slot": "config_id",
}

# 【配置讲解】关联检查配置：删除实体前查询引用记录，存在引用时提示并禁止删除。
DEPENDENCY_CHECKS = {
    "venue": [("activity", "venue_id", "活动"), ("venue_slot", "venue_id", "场地时段")],
    "activity": [("registration", "activity_id", "报名"), ("activity_slot", "activity_id", "活动时段配置")],
    "time_slot": [("venue_slot", "slot_id", "场地时段"), ("activity_slot", "slot_id", "活动时段配置")],
    "student": [("registration", "student_id", "报名"), ("attendance", "student_id", "签到"), ("blacklist", "student_id", "黑名单")],
    "registration": [("attendance", "reg_id", "签到")],
    "admin": [("announcement", "admin_id", "公告"), ("blacklist", "admin_id", "黑名单")],
}

# 【配置讲解】编号前缀：不同实体生成不同前缀的随机主键，最终唯一性由数据库主键保证。
PREFIX_MAP = {
    "venue": "V", "activity": "AC", "time_slot": "T", "venue_slot": "VS",
    "student": "S", "registration": "R", "attendance": "AT", "announcement": "N",
    "blacklist": "B", "admin": "A", "activity_slot": "AS",
}


# ==================== 功能讲解：解析通用维护字段 ====================
# 对应函数：_parse_generic_value
# 实现步骤：按str、int、date、datetime、time、bool及choice配置转换输入。
# 讲解要点：检查正整数和枚举范围；日期解析错误通过ValueError交给safe_action处理。
def _parse_generic_value(type_name: str, label: str, raw: str):
    if type_name == "str":
        return raw
    if type_name == "int":
        value = int(raw)
        if value <= 0:
            raise ValueError(f"{label}必须大于0。")
        return value
    if type_name == "date":
        return parse_date_value(raw)
    if type_name == "datetime":
        return parse_datetime_value(raw)
    if type_name == "datetime_nullable":
        return None if raw.upper() == "NULL" else parse_datetime_value(raw)
    if type_name == "time":
        return parse_time_value(raw)
    if type_name == "bool":
        if raw.lower() in ("1", "y", "yes", "true", "是"):
            return True
        if raw.lower() in ("0", "n", "no", "false", "否"):
            return False
        raise ValueError(f"{label}请输入 Y/N。")
    if type_name.startswith("choice:"):
        choices = type_name.split(":", 1)[1].split("|")
        if raw not in choices:
            raise ValueError(f"{label}只能是：{'/'.join(choices)}")
        return raw
    return raw


# ==================== 功能讲解：通用信息查询 ====================
# 对应函数：list_entity
# 实现步骤：按表配置读取记录，并移除密码列后输出。
# 讲解要点：SQL使用参数传递输入值，数据库操作异常由上层菜单统一处理。
def list_entity(conn, table: str):
    pk = PK_MAP[table]
    with conn.cursor() as cur:
        cur.execute(f"SELECT * FROM {table} ORDER BY {pk}")
        rows=cur.fetchall()
        for row in rows:
            row.pop("password", None)
        print_rows(rows)


# ==================== 功能讲解：通用信息新增 ====================
# 对应函数：add_entity
# 实现步骤：根据字段配置收集输入、解析类型后INSERT；报名同时生成参加记录。
# 讲解要点：由FIELD_CONFIG决定字段和类型；新增报名时同步生成参加记录，全部成功才提交。
def add_entity(conn, table: str, current_admin: str):
    require_admin(conn, current_admin, table == "admin")
    fields = FIELD_CONFIG[table]
    values = {}
    for idx, (column, label, type_name, required, default) in enumerate(fields):
        if idx == 0:
            raw = input(f"{label}(留空自动生成)：").strip()
            if not raw:
                raw = make_id(PREFIX_MAP[table])
        elif table in ("announcement", "blacklist") and column == "admin_id":
            raw = input(f"{label}[{current_admin}]：").strip() or current_admin
        elif table == "attendance" and column == "checkin_code":
            raw = input(f"{label}(留空随机生成)：").strip() or make_checkin_code()
        elif table == "registration" and column == "reg_time":
            raw = input(f"{label} YYYY-MM-DD HH:MM:SS(留空为当前时间)：").strip()
            if not raw:
                raw = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        else:
            default_text = default
            suffix = f"[{default_text}]" if default_text is not None else ("(可空)" if not required else "")
            raw = input(f"{label}{suffix}：").strip()
            if not raw and default is not None:
                if isinstance(default, bool):
                    raw = "Y" if default else "N"
                else:
                    raw = str(default)
            if not raw and not required:
                values[column] = None
                continue
            if not raw:
                raise ValueError(f"{label}不能为空。")
        values[column] = _parse_generic_value(type_name, label, raw)

    if table == "activity" and str(values["start_time"]) >= str(values["end_time"]):
        raise ValueError("活动开始时间必须早于结束时间。")
    if table == "time_slot" and str(values["start_time"]) >= str(values["end_time"]):
        raise ValueError("时段开始时间必须早于结束时间。")
    if table == "blacklist" and str(values["start_date"]) > str(values["end_date"]):
        raise ValueError("黑名单开始日期不能晚于结束日期。")
    if table == "attendance" and values.get("status") == "已签到" and not values.get("checkin_time"):
        values["checkin_time"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    if table == "registration" and values.get("status") == "已报名":
        validate_registration_rules(conn, values["student_id"], values["activity_id"])

    if table == "attendance":
        with conn.cursor() as cur:
            cur.execute("SELECT status FROM registration WHERE reg_id=%s AND student_id=%s", (values["reg_id"], values["student_id"]))
            linked = cur.fetchone()
            if not linked or linked["status"] != values["status"]:
                raise ValueError("参加记录状态必须与对应报名记录一致。")
    columns = list(values.keys())
    placeholders = ",".join(["%s"] * len(columns))
    with conn.cursor() as cur:
        cur.execute(
            f"INSERT INTO {table}({','.join(columns)}) VALUES({placeholders})",
            [values[c] for c in columns],
        )
        if table == "registration":
            code = make_checkin_code()
            cur.execute(
                """
                INSERT INTO attendance(attend_id,reg_id,student_id,checkin_code,status,checkin_time)
                VALUES(%s,%s,%s,%s,%s,%s)
                """,
                (
                    make_id("AT"), values["reg_id"], values["student_id"], code,
                    values.get("status", "已报名"),
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S") if values.get("status") == "已签到" else None,
                ),
            )
    conn.commit()
    print(f"新增成功，编号：{values[fields[0][0]]}")
    if table == "registration":
        print(f"已同步生成参加记录，签到码：{code}")


# ==================== 功能讲解：通用信息修改 ====================
# 对应函数：update_entity
# 实现步骤：读取记录，解析需修改的字段并UPDATE；报名状态变化同步参加记录。
# 讲解要点：留空保持原值，NULL仅可清空允许为空的字段；禁止已有报名更换所属学生/活动。
def update_entity(conn, table: str, current_admin: str):
    require_admin(conn, current_admin, table == "admin")
    pk = PK_MAP[table]
    list_entity(conn, table)
    pk_value = prompt_nonempty(f"请输入要修改的{pk}")
    with conn.cursor() as cur:
        cur.execute(f"SELECT * FROM {table} WHERE {pk}=%s", (pk_value,))
        row = cur.fetchone()
    if not row:
        raise ValueError("记录不存在。")

    updates = {}
    for column, label, type_name, required, _default in FIELD_CONFIG[table][1:]:
        if table in ("attendance", "registration") and column in ("student_id", "reg_id", "activity_id"):
            continue
        current = "******" if column == "password" else row.get(column)
        if table in ("announcement", "blacklist") and column == "admin_id":
            print(f"{label}当前值：{current}（通常保持原值）")
        raw = input(f"{label}[当前：{current}]（留空保持，输入NULL清空可空字段）：").strip()
        if not raw:
            continue
        if raw.upper() == "NULL":
            if required:
                raise ValueError(f"{label}不能为空。")
            updates[column] = None
        else:
            updates[column] = _parse_generic_value(type_name, label, raw)

    if not updates:
        print("没有修改任何字段。")
        return
    if table == "attendance" and updates.get("status") == "已签到" and "checkin_time" not in updates:
        updates["checkin_time"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    target_registration_status = updates.get("status", row.get("status")) if table == "registration" else None
    if table == "registration" and target_registration_status == "已报名" and (
        "status" in updates or "student_id" in updates or "activity_id" in updates
    ):
        validate_registration_rules(
            conn,
            updates.get("student_id", row["student_id"]),
            updates.get("activity_id", row["activity_id"]),
            exclude_reg_id=pk_value,
        )
    if table == "admin" and pk_value == current_admin and (updates.get("status") == "禁用" or updates.get("role") == "普通管理员"):
        raise ValueError("不能禁用或降级当前登录管理员。")
    sets = ",".join(f"{col}=%s" for col in updates)
    params = list(updates.values()) + [pk_value]
    with conn.cursor() as cur:
        cur.execute(f"UPDATE {table} SET {sets} WHERE {pk}=%s", params)
        if table == "registration" and "status" in updates:
            checkin_time_sql = ", checkin_time=NOW()" if updates["status"] == "已签到" else ", checkin_time=NULL"
            cur.execute(
                f"UPDATE attendance SET status=%s{checkin_time_sql} WHERE reg_id=%s",
                (updates["status"], pk_value),
            )
    conn.commit()
    expire_blacklists(conn)
    print("修改成功。")


# ==================== 功能讲解：通用信息删除 ====================
# 对应函数：delete_entity
# 实现步骤：检查权限和引用；删除报名时同时删除参加记录，其他实体受外键保护。
# 讲解要点：存在外键引用时禁止删除；报名与参加记录成对删除，确认后再提交事务。
def delete_entity(conn, table: str, current_admin: str):
    require_admin(conn, current_admin, table == "admin")
    pk = PK_MAP[table]
    list_entity(conn, table)
    pk_value = prompt_nonempty(f"请输入要删除的{pk}")
    if table in ('registration','attendance'):
        with conn.cursor() as cur:
            if table=='attendance':
                cur.execute('SELECT reg_id FROM attendance WHERE attend_id=%s',(pk_value,))
                row=cur.fetchone()
                if not row: raise ValueError('记录不存在。')
                reg_id=row['reg_id']
            else: reg_id=pk_value
            cur.execute('SELECT reg_id FROM registration WHERE reg_id=%s FOR UPDATE',(reg_id,))
            if not cur.fetchone(): raise ValueError('记录不存在。')
            if not confirm('确认同时删除此报名及参加记录（历史统计也会受影响）'):
                conn.rollback()
                return
            cur.execute('DELETE FROM attendance WHERE reg_id=%s',(reg_id,))
            cur.execute('DELETE FROM registration WHERE reg_id=%s',(reg_id,))
        conn.commit()
        print('报名及参加记录已一起删除。')
        return
    if table == "admin" and pk_value == current_admin:
        raise ValueError("不能删除当前正在登录的管理员账号。")

    with conn.cursor() as cur:
        cur.execute(f"SELECT 1 FROM {table} WHERE {pk}=%s", (pk_value,))
        if not cur.fetchone():
            raise ValueError("记录不存在。")
        for dep_table, dep_column, dep_name in DEPENDENCY_CHECKS.get(table, []):
            cur.execute(f"SELECT COUNT(*) AS cnt FROM {dep_table} WHERE {dep_column}=%s", (pk_value,))
            count = cur.fetchone()["cnt"]
            if count > 0:
                raise ValueError(f"该记录存在 {count} 条关联{dep_name}数据，为保证完整性，禁止删除。")

    if not confirm("确认删除该记录"):
        print("已取消。")
        return
    with conn.cursor() as cur:
        cur.execute(f"DELETE FROM {table} WHERE {pk}=%s", (pk_value,))
    conn.commit()
    print("删除成功。")


# ==================== 功能讲解：单类实体维护菜单 ====================
# 对应函数：entity_maintenance_menu
# 实现步骤：将查询、新增、修改、删除选项分派给通用维护函数。
# 讲解要点：SQL使用参数传递输入值，数据库操作异常由上层菜单统一处理。
def entity_maintenance_menu(conn, table: str, entity_name: str, current_admin: str):
    while True:
        print(f"\n{entity_name}信息维护：1.查询 2.新增 3.修改 4.删除 0.返回")
        choice = input("请选择：").strip()
        if choice == "0":
            return
        if choice == "1":
            safe_action(conn, list_entity, table)
        elif choice == "2":
            safe_action(conn, add_entity, table, current_admin)
        elif choice == "3":
            safe_action(conn, update_entity, table, current_admin)
        elif choice == "4":
            safe_action(conn, delete_entity, table, current_admin)
        else:
            print("无效选项。")


# ==================== 功能讲解：全部信息维护入口 ====================
# 对应函数：information_maintenance_menu
# 实现步骤：把实体菜单编号映射为表名，进入对应维护菜单。
# 讲解要点：SQL使用参数传递输入值，数据库操作异常由上层菜单统一处理。
def information_maintenance_menu(conn, current_admin: str):
    while True:
        print("\n信息维护（所有实体及联系）")
        for key, (_table, name) in ENTITY_INFO.items():
            print(f"{key}.{name}", end="  ")
            if key in ("4", "8"):
                print()
        print("\n0.返回")
        choice = input("请选择：").strip()
        if choice == "0":
            return
        if choice in ENTITY_INFO:
            table, name = ENTITY_INFO[choice]
            entity_maintenance_menu(conn, table, name, current_admin)
        else:
            print("无效选项。")


# ========================= 用户管理 =========================

# ==================== 功能讲解：密码重置与账号启停 ====================
# 对应函数：user_management
# 实现步骤：选择学生或管理员账号，执行重置密码或状态切换。
# 讲解要点：本文件使用明文密码进行课程演示；getpass只隐藏输入显示，不代表数据库中已加密。
def user_management(conn, current_admin: str):
    while True:
        print("\n用户管理：1.查询学生 2.查询管理员 3.重置学生密码 4.重置管理员密码 5.启用/禁用学生 6.启用/禁用管理员 0.返回")
        choice = input("请选择：").strip()
        if choice == "0":
            return
        if choice == "1":
            keyword = input("学号/姓名/年级/专业关键字(可空)：").strip()
            print_rows(search_students(conn, keyword=keyword))
            continue
        if choice == "2":
            with conn.cursor() as cur:
                cur.execute("SELECT admin_id,name,role,status,create_time FROM admin ORDER BY admin_id")
                print_rows(cur.fetchall())
            continue
        if choice in ("3", "5"):
            table, key = "student", "student_id"
        elif choice in ("4", "6"):
            table, key = "admin", "admin_id"
        else:
            print("无效选项。")
            continue
        require_admin(conn, current_admin, table == "admin")
        account = prompt_nonempty("账号编号")
        with conn.cursor() as cur:
            cur.execute(f"SELECT {key},name,status FROM {table} WHERE {key}=%s", (account,))
            row = cur.fetchone()
        if not row:
            print("账号不存在。")
            continue
        if table == "admin" and account == current_admin and choice == "6":
            print("不能禁用当前正在登录的管理员。")
            continue
        if choice in ("3", "4"):
            if not confirm(f"确认将 {row['name']} 的密码重置为 123456"):
                continue
            with conn.cursor() as cur:
                cur.execute(f"UPDATE {table} SET password='123456' WHERE {key}=%s", (account,))
            conn.commit()
            print("密码已重置为 123456。")
        else:
            new_status = "禁用" if row["status"] == "正常" else "正常"
            if not confirm(f"确认将 {row['name']} 的账号状态改为“{new_status}”"):
                continue
            with conn.cursor() as cur:
                cur.execute(f"UPDATE {table} SET status=%s WHERE {key}=%s", (new_status, account))
            conn.commit()
            print(f"账号状态已修改为：{new_status}")


# ========================= 菜单 =========================

# ==================== 功能讲解：学生功能入口 ====================
# 对应函数：student_menu
# 实现步骤：根据数字选项调用学生查询、报名、签到、取消、改密和公告函数。
# 讲解要点：SQL使用参数传递输入值，数据库操作异常由上层菜单统一处理。
def student_menu(conn, student_id: str):
    while True:
        expire_blacklists(conn)
        if not account_enabled(conn, "student", student_id):
            print("账号已被禁用，请重新登录。")
            return
        print("\n学生菜单：1.查询可报名活动 2.报名 3.签到 4.我的报名记录 5.取消报名 6.修改密码 7.查看有效公告 0.退出")
        choice = input("请选择：").strip()
        if choice == "1":
            activity_type = input("活动类型(可空)：").strip()
            venue_name = input("场地名称(可空)：").strip()
            activity_date = prompt_date("活动日期", allow_empty=True)
            rows = safe_action(conn, query_available_activities, activity_type, venue_name, activity_date)
            if rows is not None:
                print_rows(rows)
        elif choice == "2":
            safe_action(conn, register_activity, student_id, prompt_nonempty("活动编号"))
        elif choice == "3":
            safe_action(
                conn,
                check_in,
                student_id,
                prompt_nonempty("活动编号"),
                prompt_nonempty("签到码"),
            )
        elif choice == "4":
            start_date = prompt_date("开始日期", allow_empty=True)
            end_date = prompt_date("结束日期", allow_empty=True)
            rows = safe_action(conn, query_my_registrations, student_id, start_date, end_date)
            if rows is not None:
                print_rows(rows)
        elif choice == "5":
            safe_action(conn, cancel_registration, student_id, prompt_nonempty("活动编号"))
        elif choice == "6":
            safe_action(conn, change_own_password, "student", student_id)
        elif choice == "7":
            safe_action(conn, show_announcements)
        elif choice == "0":
            return
        else:
            print("无效选项。")


# ==================== 功能讲解：黑名单管理入口 ====================
# 对应函数：blacklist_menu
# 实现步骤：分派搜索学生、查看、添加、修改黑名单操作。
# 讲解要点：SQL使用参数传递输入值，数据库操作异常由上层菜单统一处理。
def blacklist_menu(conn, admin_id: str):
    while True:
        expire_blacklists(conn)
        print("\n黑名单管理：1.查询学生 2.查看黑名单 3.添加黑名单 4.修改状态/有效期 0.返回")
        choice = input("请选择：").strip()
        if choice == "1":
            keyword = input("学号/姓名/年级/专业关键字：").strip()
            print_rows(search_students(conn, keyword=keyword))
        elif choice == "2":
            print_rows(list_blacklists(conn))
        elif choice == "3":
            safe_action(conn, add_blacklist, admin_id)
        elif choice == "4":
            safe_action(conn, modify_blacklist)
        elif choice == "0":
            return
        else:
            print("无效选项。")


# ==================== 功能讲解：管理员功能入口 ====================
# 对应函数：admin_menu
# 实现步骤：分派信息维护、窗口、黑名单、报名查询、统计和用户管理。
# 讲解要点：SQL使用参数传递输入值，数据库操作异常由上层菜单统一处理。
def admin_menu(conn, admin_id: str):
    while True:
        expire_blacklists(conn)
        if not account_enabled(conn, "admin", admin_id):
            print("账号已被禁用，请重新登录。")
            return
        print(
            "\n管理员菜单：\n"
            "1.全部信息维护(CRUD)\n"
            "2.设置活动日期/时段报名开放状态\n"
            "3.黑名单管理\n"
            "4.查询特定学生报名情况\n"
            "5.查询活动报名情况\n"
            "6.统计分析\n"
            "7.用户管理(重置密码/禁用账号)\n"
            "8.修改本人密码\n"
            "0.退出"
        )
        choice = input("请选择：").strip()
        if choice == "1":
            information_maintenance_menu(conn, admin_id)
        elif choice == "2":
            print_rows(list_activity_slots(conn))
            safe_action(conn, set_activity_availability)
        elif choice == "3":
            blacklist_menu(conn, admin_id)
        elif choice == "4":
            print("请输入查询条件（可全部留空）：")
            student_id = input("学号：").strip()
            name = input("姓名：").strip()
            grade = input("年级：").strip()
            major = input("专业：").strip()
            start_date = prompt_date("报名开始日期", allow_empty=True)
            end_date = prompt_date("报名结束日期", allow_empty=True)
            rows = safe_action(
                conn, query_student_registrations, student_id, name, grade, major, start_date, end_date
            )
            if rows is not None:
                print_rows(rows)
        elif choice == "5":
            print("请输入查询条件（可全部留空）：")
            activity_id = input("活动编号：").strip()
            activity_name = input("活动名称：").strip()
            venue_name = input("场地名称：").strip()
            activity_type = input("活动类型：").strip()
            activity_date = prompt_date("活动日期", allow_empty=True)
            rows = safe_action(
                conn,
                query_activity_registrations,
                activity_id,
                activity_name,
                venue_name,
                activity_type,
                activity_date,
            )
            if rows is not None:
                print_rows(rows)
        elif choice == "6":
            safe_action(conn, statistics_menu)
        elif choice == "7":
            safe_action(conn, user_management, admin_id)
        elif choice == "8":
            safe_action(conn, change_own_password, "admin", admin_id)
        elif choice == "0":
            return
        else:
            print("无效选项。")


# ==================== 功能讲解：程序启动与登录分流 ====================
# 对应函数：main
# 实现步骤：连接数据库，交互输入身份和密码后进入命令行菜单。
# 讲解要点：先建立连接，再按身份验证后进入学生或管理员菜单；连接失败和中断给出提示。
def main():
    try:
        with get_connection() as conn:
            expire_blacklists(conn)
            print("校园活动报名与签到系统（完整版）")
            role = prompt_choice("登录类型", ["student", "admin"])
            account = prompt_nonempty("账号")
            password = getpass("密码：")
            if role == "student" and login_student(conn, account, password):
                student_menu(conn, account)
            elif role == "admin" and login_admin(conn, account, password):
                admin_menu(conn, account)
            else:
                print("账号、密码错误或账号已被禁用。")
    except pymysql.MySQLError as exc:
        message = exc.args[1] if len(exc.args) > 1 else str(exc)
        print(f"无法连接或访问数据库：{message}")
        print("请检查：MySQL服务是否启动、数据库是否已导入、用户名/密码/端口是否正确。")
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")


# ==================== 功能讲解：检查账号是否正常 ====================
# 对应函数：account_enabled
# 实现步骤：查询当前账号状态，判断是否仍然正常。
# 讲解要点：菜单循环时复查账号状态，账号禁用后不应继续使用原身份操作。
def account_enabled(conn, role, account):
    key='student_id' if role=='student' else 'admin_id'
    with conn.cursor() as cur:
        cur.execute(f"SELECT status FROM {role} WHERE {key}=%s",(account,))
        row=cur.fetchone()
        return bool(row and row['status']=='正常')


# ==================== 功能讲解：校验管理员权限 ====================
# 对应函数：require_admin
# 实现步骤：校验管理员状态，并根据参数要求超级管理员角色。
# 讲解要点：账号必须正常；super_only为真时还必须拥有超级管理员角色。
def require_admin(conn, account, super_only=False):
    with conn.cursor() as cur:
        cur.execute('SELECT role,status FROM admin WHERE admin_id=%s',(account,))
        row=cur.fetchone()
        if not row or row['status']!='正常' or (super_only and row['role']!='超级管理员'):
            raise ValueError('当前账号无权执行此操作。管理管理员账号需要超级管理员。')


# ==================== 功能讲解：查看有效公告 ====================
# 对应函数：show_announcements
# 实现步骤：查询当前有效公告并在命令行全文输出。
# 讲解要点：状态生效且开始时间≤当前时间<结束时间才显示，公告正文完整输出。
def show_announcements(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT announce_id,content,start_time,end_time FROM announcement WHERE status='生效' AND start_time<=NOW() AND end_time>NOW() ORDER BY start_time DESC")
        rows=cur.fetchall()
    if not rows:
        print('暂无有效公告。')
    for row in rows:
        print(f"\n[{row['announce_id']}] {row['start_time']} 至 {row['end_time']}\n{row['content']}")


if __name__ == "__main__":
    main()
