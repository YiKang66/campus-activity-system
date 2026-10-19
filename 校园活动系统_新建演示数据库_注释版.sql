-- 【脚本讲解】本文件依次创建数据库、基础表、统计视图、示例数据、存储过程和触发器。
-- 表、存储过程和连接统一使用 utf8mb4_unicode_ci，避免 MySQL 8 默认排序规则不同导致报名报错。
-- 触发器会随对应数据操作自动执行；存储过程由CALL调用；视图由SELECT查询。
CREATE DATABASE campus_activity_db_v2
  DEFAULT CHARACTER SET utf8mb4
  DEFAULT COLLATE utf8mb4_unicode_ci;
USE campus_activity_db_v2;
SET NAMES utf8mb4 COLLATE utf8mb4_unicode_ci;
-- ==================== 功能讲解：admin ====================
-- 对象类型：TABLE。
-- 实现说明：管理员账号及角色，主键admin_id；被公告和黑名单作为设置者引用。
CREATE TABLE admin (
  admin_id VARCHAR(20) PRIMARY KEY,
  name VARCHAR(30) NOT NULL,
  password VARCHAR(64) NOT NULL,
  role VARCHAR(20) NOT NULL DEFAULT '普通管理员',
  status VARCHAR(10) NOT NULL DEFAULT '正常',
  create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT ck_admin_status CHECK (status IN ('正常', '禁用'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='管理员信息表';

-- ==================== 功能讲解：venue ====================
-- 对象类型：TABLE。
-- 实现说明：场地基本信息及最大容量，活动用venue_id关联，外键阻止错误删除。
CREATE TABLE venue (
  venue_id VARCHAR(20) PRIMARY KEY,
  venue_name VARCHAR(50) NOT NULL,
  contact_phone VARCHAR(20),
  campus VARCHAR(50) NOT NULL,
  max_capacity INT NOT NULL,
  create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT ck_venue_capacity CHECK (max_capacity > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='活动场地表';

-- ==================== 功能讲解：time_slot ====================
-- 对象类型：TABLE。
-- 实现说明：可复用的日内时段定义，开始时间必须早于结束时间。
CREATE TABLE time_slot (
  slot_id VARCHAR(20) PRIMARY KEY,
  slot_name VARCHAR(50) NOT NULL,
  start_time TIME NOT NULL,
  end_time TIME NOT NULL,
  create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT ck_time_slot_time CHECK (start_time < end_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='时段表';

-- ==================== 功能讲解：student ====================
-- 对象类型：TABLE。
-- 实现说明：学生基本信息和账号状态，主键student_id；通过报名表关联活动。
CREATE TABLE student (
  student_id VARCHAR(20) PRIMARY KEY,
  name VARCHAR(30) NOT NULL,
  password VARCHAR(64) NOT NULL,
  class_name VARCHAR(50) NOT NULL,
  grade VARCHAR(20) NOT NULL,
  major VARCHAR(80) NOT NULL,
  phone VARCHAR(20),
  status VARCHAR(10) NOT NULL DEFAULT '正常',
  create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT ck_student_status CHECK (status IN ('正常', '禁用'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='学生信息表';

-- ==================== 功能讲解：activity ====================
-- 对象类型：TABLE。
-- 实现说明：活动名称、类型、举行时间和人数上限，外键关联场地。
CREATE TABLE activity (
  activity_id VARCHAR(20) PRIMARY KEY,
  activity_name VARCHAR(100) NOT NULL,
  venue_id VARCHAR(20) NOT NULL,
  activity_type VARCHAR(30) NOT NULL,
  max_participants INT NOT NULL,
  start_time DATETIME NOT NULL,
  end_time DATETIME NOT NULL,
  activity_status VARCHAR(10) NOT NULL DEFAULT '待开始',
  create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_activity_venue FOREIGN KEY (venue_id) REFERENCES venue(venue_id) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT ck_activity_capacity CHECK (max_participants > 0),
  CONSTRAINT ck_activity_time CHECK (start_time < end_time),
  CONSTRAINT ck_activity_status CHECK (activity_status IN ('待开始', '进行中', '已结束', '取消'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='活动信息表';

-- ==================== 功能讲解：announcement ====================
-- 对象类型：TABLE。
-- 实现说明：保存公告全文、有效期和发布者；页面只查当前有效公告。
CREATE TABLE announcement (
  announce_id VARCHAR(20) PRIMARY KEY,
  content TEXT NOT NULL,
  status VARCHAR(10) NOT NULL DEFAULT '生效',
  start_time DATETIME NOT NULL,
  end_time DATETIME NOT NULL,
  admin_id VARCHAR(20) NOT NULL,
  create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_announcement_admin FOREIGN KEY (admin_id) REFERENCES admin(admin_id) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT ck_announcement_status CHECK (status IN ('生效', '失效')),
  CONSTRAINT ck_announcement_time CHECK (start_time < end_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='公告信息表';

-- ==================== 功能讲解：blacklist ====================
-- 对象类型：TABLE。
-- 实现说明：保存限制期限、原因和设置者；状态和有效期共同决定是否受限。
CREATE TABLE blacklist (
  blacklist_id VARCHAR(20) PRIMARY KEY,
  student_id VARCHAR(20) NOT NULL,
  start_date DATE NOT NULL,
  end_date DATE NOT NULL,
  status VARCHAR(10) NOT NULL DEFAULT '生效',
  reason VARCHAR(200),
  admin_id VARCHAR(20) NOT NULL,
  create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_blacklist_student FOREIGN KEY (student_id) REFERENCES student(student_id) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT fk_blacklist_admin FOREIGN KEY (admin_id) REFERENCES admin(admin_id) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT ck_blacklist_status CHECK (status IN ('生效', '失效')),
  CONSTRAINT ck_blacklist_date CHECK (start_date <= end_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='黑名单表';

-- ==================== 功能讲解：venue_slot ====================
-- 对象类型：TABLE。
-- 实现说明：某场地某日期某时段是否可用；组合唯一约束防止重复配置。
CREATE TABLE venue_slot (
  record_id VARCHAR(20) PRIMARY KEY,
  slot_id VARCHAR(20) NOT NULL,
  venue_id VARCHAR(20) NOT NULL,
  available_date DATE NOT NULL,
  is_available BOOLEAN NOT NULL DEFAULT TRUE,
  create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_venue_slot_slot FOREIGN KEY (slot_id) REFERENCES time_slot(slot_id) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT fk_venue_slot_venue FOREIGN KEY (venue_id) REFERENCES venue(venue_id) ON UPDATE CASCADE ON DELETE RESTRICT,
  UNIQUE KEY uk_venue_slot (venue_id, slot_id, available_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='场地可用时段信息表';

-- ==================== 功能讲解：activity_slot ====================
-- 对象类型：TABLE。
-- 实现说明：报名入口的日期时段开关，不表示场地实际占用时间。
CREATE TABLE activity_slot (
  config_id VARCHAR(20) PRIMARY KEY,
  activity_id VARCHAR(20) NOT NULL,
  slot_id VARCHAR(20) NOT NULL,
  config_date DATE NOT NULL,
  is_open BOOLEAN NOT NULL DEFAULT TRUE,
  create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_activity_slot_activity FOREIGN KEY (activity_id) REFERENCES activity(activity_id) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT fk_activity_slot_slot FOREIGN KEY (slot_id) REFERENCES time_slot(slot_id) ON UPDATE CASCADE ON DELETE RESTRICT,
  UNIQUE KEY uk_activity_slot (activity_id, slot_id, config_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='活动报名开放时段配置表';

-- ==================== 功能讲解：registration ====================
-- 对象类型：TABLE。
-- 实现说明：连接学生和活动；学生+活动唯一，避免重复报名。
CREATE TABLE registration (
  reg_id VARCHAR(20) PRIMARY KEY,
  student_id VARCHAR(20) NOT NULL,
  activity_id VARCHAR(20) NOT NULL,
  reg_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  status VARCHAR(10) NOT NULL DEFAULT '已报名',
  create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_registration_student FOREIGN KEY (student_id) REFERENCES student(student_id) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT fk_registration_activity FOREIGN KEY (activity_id) REFERENCES activity(activity_id) ON UPDATE CASCADE ON DELETE RESTRICT,
  UNIQUE KEY uk_student_activity (student_id, activity_id),
  UNIQUE KEY uk_registration_reg_student (reg_id, student_id),
  CONSTRAINT ck_registration_status CHECK (status IN ('已报名', '已签到', '已取消', '缺席'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='报名信息表';

-- ==================== 功能讲解：attendance ====================
-- 对象类型：TABLE。
-- 实现说明：保存报名对应的签到码、状态和时间；与报名构成一对一对应。
CREATE TABLE attendance (
  attend_id VARCHAR(20) PRIMARY KEY,
  reg_id VARCHAR(20) NOT NULL,
  student_id VARCHAR(20) NOT NULL,
  checkin_code VARCHAR(32) NOT NULL,
  status VARCHAR(10) NOT NULL DEFAULT '已报名',
  checkin_time DATETIME NULL,
  create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_attendance_registration FOREIGN KEY (reg_id, student_id)
      REFERENCES registration(reg_id, student_id) ON UPDATE CASCADE ON DELETE RESTRICT,
  UNIQUE KEY uk_attendance_registration (reg_id),
  UNIQUE KEY uk_checkin_code (checkin_code),
  CONSTRAINT ck_attendance_status CHECK (status IN ('已报名', '已签到', '已取消', '缺席'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='活动参加信息表';

-- -------------------- 视图 --------------------
-- ==================== 功能讲解：v_activity_registration_stats ====================
-- 对象类型：VIEW。
-- 实现说明：关联活动、场地、报名和参加记录，按活动分组统计报名、签到和缺席人数。视图保存查询定义，可用SELECT查询；Python统计函数目前主要直接联表查询。
CREATE OR REPLACE VIEW v_activity_registration_stats AS
SELECT a.activity_id, a.activity_name, a.activity_type, v.venue_name,
       COUNT(CASE WHEN r.status <> '已取消' THEN 1 END) AS registration_count,
       SUM(CASE WHEN atd.status = '已签到' THEN 1 ELSE 0 END) AS checkin_count,
       SUM(CASE WHEN atd.status = '缺席' THEN 1 ELSE 0 END) AS absent_count
FROM activity a
JOIN venue v ON a.venue_id = v.venue_id
LEFT JOIN registration r ON a.activity_id = r.activity_id
LEFT JOIN attendance atd ON r.reg_id = atd.reg_id
GROUP BY a.activity_id, a.activity_name, a.activity_type, v.venue_name;

-- ==================== 功能讲解：v_student_attendance_stats ====================
-- 对象类型：VIEW。
-- 实现说明：按学生汇总报名、签到和缺席次数，集中复用统计SQL；普通视图不独立存储一份统计数据。
CREATE OR REPLACE VIEW v_student_attendance_stats AS
SELECT s.student_id, s.name, s.grade, s.major, s.class_name,
       COUNT(CASE WHEN r.status <> '已取消' THEN 1 END) AS registration_count,
       SUM(CASE WHEN atd.status = '已签到' THEN 1 ELSE 0 END) AS checkin_count,
       SUM(CASE WHEN atd.status = '缺席' THEN 1 ELSE 0 END) AS absent_count
FROM student s
LEFT JOIN registration r ON s.student_id = r.student_id
LEFT JOIN attendance atd ON r.reg_id = atd.reg_id
GROUP BY s.student_id, s.name, s.grade, s.major, s.class_name;

-- ==================== 功能讲解：v_venue_usage_stats ====================
-- 对象类型：VIEW。
-- 实现说明：按场地可用时段与活动实际起止时间是否重叠计算利用率；不把报名窗口当成场地占用。没有可用时段时利用率为0。
CREATE OR REPLACE VIEW v_venue_usage_stats AS
SELECT v.venue_id,v.venue_name,v.campus,COUNT(vs.record_id) AS available_slot_count,
COALESCE(SUM(EXISTS(SELECT 1 FROM activity a WHERE a.venue_id=v.venue_id AND a.activity_status<>'取消'
AND a.start_time<TIMESTAMP(vs.available_date,t.end_time) AND a.end_time>TIMESTAMP(vs.available_date,t.start_time))),0) AS used_slot_count,
COALESCE(ROUND(100.0*SUM(EXISTS(SELECT 1 FROM activity a WHERE a.venue_id=v.venue_id AND a.activity_status<>'取消'
AND a.start_time<TIMESTAMP(vs.available_date,t.end_time) AND a.end_time>TIMESTAMP(vs.available_date,t.start_time)))/NULLIF(COUNT(vs.record_id),0),2),0) AS utilization_rate
FROM venue v LEFT JOIN venue_slot vs ON v.venue_id=vs.venue_id AND vs.is_available=TRUE
LEFT JOIN time_slot t ON t.slot_id=vs.slot_id GROUP BY v.venue_id,v.venue_name,v.campus;

-- ==================== 功能讲解：v_current_blacklist ====================
-- 对象类型：VIEW。
-- 实现说明：关联学生信息，封装状态为生效且今天在起止日期内的名单查询；创建视图不等于Python已经调用该视图。
CREATE OR REPLACE VIEW v_current_blacklist AS
SELECT b.blacklist_id, b.student_id, s.name, s.grade, s.major, s.class_name,
       b.start_date, b.end_date, b.status, b.reason, b.admin_id
FROM blacklist b
JOIN student s ON s.student_id = b.student_id
WHERE b.status = '生效' AND CURRENT_DATE BETWEEN b.start_date AND b.end_date;

-- -------------------- 示例数据 --------------------
-- 【示例数据】向admin插入演示记录，便于测试后续关联查询和业务规则。
INSERT INTO admin(admin_id, name, password, role, status) VALUES
('A001', '王老师', '123456', '超级管理员', '正常'),
('A002', '李老师', '123456', '普通管理员', '正常');

-- 【示例数据】向venue插入演示记录，便于测试后续关联查询和业务规则。
INSERT INTO venue(venue_id, venue_name, contact_phone, campus, max_capacity) VALUES
('V001', '学术报告厅', '0101001001', '东校区', 300),
('V002', '体育馆', '0101001002', '西校区', 800),
('V003', '大学生活动中心', '0101001003', '主校区', 200),
('V004', '创新创业教室', '0101001004', '主校区', 80);

-- 【示例数据】向time_slot插入演示记录，便于测试后续关联查询和业务规则。
INSERT INTO time_slot(slot_id, slot_name, start_time, end_time) VALUES
('T001', '上午第一时段', '08:00:00', '10:00:00'),
('T002', '上午第二时段', '10:15:00', '12:00:00'),
('T003', '下午第一时段', '14:00:00', '16:00:00'),
('T004', '晚上时段', '19:00:00', '21:00:00');

-- 【示例数据】向student插入演示记录，便于测试后续关联查询和业务规则。
INSERT INTO student(student_id, name, password, class_name, grade, major, phone, status) VALUES
('S202401', '陈明', '123456', '软工2403', '2024', '软件工程', '13800000001', '正常'),
('S202402', '刘洋', '123456', '软工2403', '2024', '软件工程', '13800000002', '正常'),
('S202403', '张婷', '123456', '软工2402', '2024', '软件工程', '13800000003', '正常'),
('S202404', '赵强', '123456', '计科2401', '2024', '计算机科学与技术', '13800000004', '正常'),
('S202405', '周琳', '123456', '计科2401', '2024', '计算机科学与技术', '13800000005', '正常'),
('S202406', '孙浩', '123456', '软工2401', '2024', '软件工程', '13800000006', '正常');

-- 采用相对日期，保证重新导入后仍有“未来可报名活动”和“近期缺席”可用于验收。
-- 【示例数据】向activity插入演示记录，便于测试后续关联查询和业务规则。
INSERT INTO activity(activity_id, activity_name, venue_id, activity_type, max_participants, start_time, end_time, activity_status) VALUES
('AC001', '人工智能专题讲座', 'V001', '讲座', 260,
 TIMESTAMP(DATE_ADD(CURRENT_DATE, INTERVAL 2 DAY), '14:00:00'), TIMESTAMP(DATE_ADD(CURRENT_DATE, INTERVAL 2 DAY), '16:00:00'), '待开始'),
('AC002', '校园篮球友谊赛', 'V002', '比赛', 120,
 TIMESTAMP(DATE_ADD(CURRENT_DATE, INTERVAL 3 DAY), '19:00:00'), TIMESTAMP(DATE_ADD(CURRENT_DATE, INTERVAL 3 DAY), '21:00:00'), '待开始'),
('AC003', '迎新文艺演出', 'V003', '演出', 180,
 TIMESTAMP(DATE_ADD(CURRENT_DATE, INTERVAL 5 DAY), '19:00:00'), TIMESTAMP(DATE_ADD(CURRENT_DATE, INTERVAL 5 DAY), '21:00:00'), '待开始'),
('AC004', '数据库实践分享会', 'V004', '讲座', 70,
 TIMESTAMP(DATE_SUB(CURRENT_DATE, INTERVAL 10 DAY), '10:15:00'), TIMESTAMP(DATE_SUB(CURRENT_DATE, INTERVAL 10 DAY), '12:00:00'), '已结束');

-- 【示例数据】向venue_slot插入演示记录，便于测试后续关联查询和业务规则。
INSERT INTO venue_slot(record_id, slot_id, venue_id, available_date, is_available) VALUES
('VS001', 'T003', 'V001', DATE_ADD(CURRENT_DATE, INTERVAL 2 DAY), TRUE),
('VS002', 'T004', 'V002', DATE_ADD(CURRENT_DATE, INTERVAL 3 DAY), TRUE),
('VS003', 'T004', 'V003', DATE_ADD(CURRENT_DATE, INTERVAL 5 DAY), TRUE),
('VS004', 'T002', 'V004', DATE_SUB(CURRENT_DATE, INTERVAL 10 DAY), TRUE),
('VS005', 'T003', 'V004', DATE_ADD(CURRENT_DATE, INTERVAL 4 DAY), FALSE),
('VS006', 'T001', 'V001', DATE_ADD(CURRENT_DATE, INTERVAL 4 DAY), TRUE),
('VS007', 'T002', 'V001', DATE_ADD(CURRENT_DATE, INTERVAL 4 DAY), TRUE),
('VS008', 'T003', 'V002', DATE_ADD(CURRENT_DATE, INTERVAL 4 DAY), TRUE);

-- 【示例数据】向activity_slot插入演示记录，便于测试后续关联查询和业务规则。
INSERT INTO activity_slot(config_id, activity_id, slot_id, config_date, is_open) VALUES
('AS001', 'AC001', 'T003', DATE_ADD(CURRENT_DATE, INTERVAL 2 DAY), TRUE),
('AS002', 'AC002', 'T004', DATE_ADD(CURRENT_DATE, INTERVAL 3 DAY), TRUE),
('AS003', 'AC003', 'T004', DATE_ADD(CURRENT_DATE, INTERVAL 5 DAY), TRUE),
('AS004', 'AC004', 'T002', DATE_SUB(CURRENT_DATE, INTERVAL 10 DAY), FALSE);

-- 先插入历史/示例数据，再创建业务触发器，避免初始化数据被当前业务规则拦截。
-- 【示例数据】向registration插入演示记录，便于测试后续关联查询和业务规则。
INSERT INTO registration(reg_id, student_id, activity_id, reg_time, status) VALUES
('R001', 'S202401', 'AC001', DATE_SUB(NOW(), INTERVAL 1 DAY), '已报名'),
('R002', 'S202402', 'AC001', DATE_SUB(NOW(), INTERVAL 1 DAY), '已报名'),
('R003', 'S202403', 'AC002', DATE_SUB(NOW(), INTERVAL 1 DAY), '已报名'),
('R004', 'S202401', 'AC004', DATE_SUB(NOW(), INTERVAL 12 DAY), '已签到'),
('R005', 'S202405', 'AC004', DATE_SUB(NOW(), INTERVAL 12 DAY), '缺席');

-- 【示例数据】向attendance插入演示记录，便于测试后续关联查询和业务规则。
INSERT INTO attendance(attend_id, reg_id, student_id, checkin_code, status, checkin_time, create_time, update_time) VALUES
('AT001', 'R001', 'S202401', 'AI202601', '已报名', NULL, DATE_SUB(NOW(), INTERVAL 1 DAY), DATE_SUB(NOW(), INTERVAL 1 DAY)),
('AT002', 'R002', 'S202402', 'AI202602', '已报名', NULL, DATE_SUB(NOW(), INTERVAL 1 DAY), DATE_SUB(NOW(), INTERVAL 1 DAY)),
('AT003', 'R003', 'S202403', 'BB202603', '已报名', NULL, DATE_SUB(NOW(), INTERVAL 1 DAY), DATE_SUB(NOW(), INTERVAL 1 DAY)),
('AT004', 'R004', 'S202401', 'DB202604', '已签到', TIMESTAMP(DATE_SUB(CURRENT_DATE, INTERVAL 10 DAY), '10:30:00'), DATE_SUB(NOW(), INTERVAL 12 DAY), TIMESTAMP(DATE_SUB(CURRENT_DATE, INTERVAL 10 DAY), '10:30:00')),
('AT005', 'R005', 'S202405', 'DB202605', '缺席', NULL, DATE_SUB(NOW(), INTERVAL 10 DAY), DATE_SUB(NOW(), INTERVAL 10 DAY));

-- 【示例数据】向announcement插入演示记录，便于测试后续关联查询和业务规则。
INSERT INTO announcement(announce_id, content, status, start_time, end_time, admin_id) VALUES
('N001', '人工智能专题讲座开放报名，请同学们按时参加。', '生效', NOW(), TIMESTAMP(DATE_ADD(CURRENT_DATE, INTERVAL 2 DAY), '14:00:00'), 'A001'),
('N002', '校园篮球友谊赛报名人数有限，额满即止。', '生效', NOW(), TIMESTAMP(DATE_ADD(CURRENT_DATE, INTERVAL 3 DAY), '19:00:00'), 'A002');

-- 【示例数据】向blacklist插入演示记录，便于测试后续关联查询和业务规则。
INSERT INTO blacklist(blacklist_id, student_id, start_date, end_date, status, reason, admin_id) VALUES
('B001', 'S202404', CURRENT_DATE, DATE_ADD(CURRENT_DATE, INTERVAL 30 DAY), '生效', '多次报名后未参加活动', 'A001');


-- 报名窗口与场地使用时段分别管理。
-- 【示例数据】向time_slot插入演示记录，便于测试后续关联查询和业务规则。
INSERT INTO time_slot(slot_id,slot_name,start_time,end_time) VALUES('TREG','全天报名窗口','00:00:00','23:59:59');
DELETE FROM activity_slot
WHERE config_id IN ('AS001', 'AS002', 'AS003', 'AS004');
-- 【示例数据】向activity_slot插入演示记录，便于测试后续关联查询和业务规则。
INSERT INTO activity_slot(config_id,activity_id,slot_id,config_date,is_open) VALUES
('AS001','AC001','TREG',CURRENT_DATE,TRUE),('AS002','AC002','TREG',CURRENT_DATE,TRUE),('AS003','AC003','TREG',CURRENT_DATE,TRUE);
-- MySQL 8.0.16+。升级前请备份；DDL 隐式提交，升级时关闭其他程序连接。
DROP TRIGGER IF EXISTS trg_registration_before_insert;
DROP TRIGGER IF EXISTS trg_registration_before_update;
DROP TRIGGER IF EXISTS trg_attendance_after_update;
DROP TRIGGER IF EXISTS trg_attendance_before_update;
DROP TRIGGER IF EXISTS trg_attendance_before_insert;
DROP PROCEDURE IF EXISTS validate_new_registration;
DELIMITER $$
-- ==================== 功能讲解：validate_new_registration ====================
-- 对象类型：PROCEDURE。
-- 实现说明：存储过程：锁定活动后检查账号、黑名单、缺席、人数及报名窗口；失败用SIGNAL拒绝。
CREATE PROCEDURE validate_new_registration(IN sid VARCHAR(20), IN aid VARCHAR(20), IN rid VARCHAR(20))
BEGIN
 DECLARE cap INT DEFAULT NULL;
 DECLARE ast VARCHAR(10);
 DECLARE begins DATETIME;
 DECLARE n INT DEFAULT 0;
 SELECT max_participants,activity_status,start_time INTO cap,ast,begins FROM activity WHERE activity_id=aid FOR UPDATE;
 IF cap IS NULL OR ast NOT IN ('待开始','进行中') OR begins<=NOW() THEN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='活动不存在、已取消或已经开始，不能报名';
 END IF;
 SELECT COUNT(*) INTO n FROM student WHERE student_id=sid AND status='正常';
 IF n=0 THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='学生不存在或已禁用'; END IF;
 SELECT COUNT(*) INTO n FROM blacklist WHERE student_id=sid AND status='生效' AND CURRENT_DATE BETWEEN start_date AND end_date;
 IF n>0 THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='黑名单有效期内禁止报名'; END IF;
 -- 即使程序尚未结算，也识别已经结束却未签到的报名。
 SELECT COUNT(*) INTO n FROM registration r JOIN activity a ON a.activity_id=r.activity_id
 WHERE r.student_id=sid AND r.status IN ('已报名','缺席') AND a.activity_status<>'取消'
 AND a.end_time<=NOW() AND NOW()<DATE_ADD(a.end_time,INTERVAL 1 MONTH);
 IF n>0 THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='最后一次缺席后一个月内禁止报名'; END IF;
 SELECT COUNT(*) INTO n FROM registration WHERE activity_id=aid AND status IN ('已报名','已签到') AND (rid IS NULL OR reg_id<>rid);
 IF n>=cap THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='活动报名人数已满'; END IF;
 SELECT COUNT(*) INTO n FROM activity_slot w JOIN time_slot t ON t.slot_id=w.slot_id
 WHERE w.activity_id=aid AND w.is_open=TRUE AND NOW()>=TIMESTAMP(w.config_date,t.start_time) AND NOW()<TIMESTAMP(w.config_date,t.end_time);
 IF n=0 THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='当前不在开放报名日期和时段内'; END IF;
END$$
-- ==================== 功能讲解：trg_registration_before_insert ====================
-- 对象类型：TRIGGER。
-- 实现说明：新增已报名记录之前调用集中报名校验，阻止无资格或超额报名。
CREATE TRIGGER trg_registration_before_insert BEFORE INSERT ON registration FOR EACH ROW
BEGIN
 IF NEW.status='已报名' THEN CALL validate_new_registration(NEW.student_id,NEW.activity_id,NULL); END IF;
END$$
-- ==================== 功能讲解：trg_registration_before_update ====================
-- 对象类型：TRIGGER。
-- 实现说明：阻止报名换绑学生/活动；由其他状态恢复已报名时重新调用资格检查。
CREATE TRIGGER trg_registration_before_update BEFORE UPDATE ON registration FOR EACH ROW
BEGIN
 IF NEW.student_id<>OLD.student_id OR NEW.activity_id<>OLD.activity_id OR NEW.reg_id<>OLD.reg_id THEN
 SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='已有报名不能更换学生或活动，请删除后重新建立'; END IF;
 IF NEW.status='已报名' AND OLD.status<>'已报名' THEN CALL validate_new_registration(NEW.student_id,NEW.activity_id,NEW.reg_id); END IF;
END$$
-- ==================== 功能讲解：trg_attendance_after_update ====================
-- 对象类型：TRIGGER。
-- 实现说明：参加状态改变后同步registration状态，维护两表冗余状态的一致性。
CREATE TRIGGER trg_attendance_after_update AFTER UPDATE ON attendance FOR EACH ROW
BEGIN
 IF NEW.status<>OLD.status THEN UPDATE registration SET status=NEW.status WHERE reg_id=NEW.reg_id; END IF;
END$$
-- ==================== 功能讲解：trg_attendance_before_update ====================
-- 对象类型：TRIGGER。
-- 实现说明：防止参加记录换绑，检查签到时间和缺席条件；非签到状态清空签到时间。
CREATE TRIGGER trg_attendance_before_update BEFORE UPDATE ON attendance FOR EACH ROW
BEGIN
 DECLARE ended DATETIME;
 DECLARE begun DATETIME;
 DECLARE ast VARCHAR(10);
 IF NEW.reg_id<>OLD.reg_id OR NEW.student_id<>OLD.student_id OR NEW.attend_id<>OLD.attend_id THEN
 SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='已有参加记录不能更换所属报名或学生'; END IF;
 SELECT a.start_time,a.end_time,a.activity_status INTO begun,ended,ast FROM registration r JOIN activity a ON a.activity_id=r.activity_id WHERE r.reg_id=NEW.reg_id;
 IF NEW.status='缺席' AND (ended>NOW() OR ast='取消') THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='只有结束且未取消的活动可以标记缺席'; END IF;
 IF NEW.status='已签到' THEN
  IF ast='取消' OR NEW.checkin_time IS NULL OR NEW.checkin_time<begun OR NEW.checkin_time>=ended OR NEW.checkin_time>NOW() THEN
   SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='签到时间须在活动举行期间且不能在未来'; END IF;
 ELSE SET NEW.checkin_time=NULL;
 END IF;
END$$
-- ==================== 功能讲解：trg_attendance_before_insert ====================
-- 对象类型：TRIGGER。
-- 实现说明：检查参加记录与报名所属学生、状态一致，并检查签到/缺席时间合法性。
CREATE TRIGGER trg_attendance_before_insert BEFORE INSERT ON attendance FOR EACH ROW
BEGIN
 DECLARE rs VARCHAR(10);
 DECLARE begun DATETIME;
 DECLARE ended DATETIME;
 DECLARE ast VARCHAR(10);
 SELECT r.status,a.start_time,a.end_time,a.activity_status INTO rs,begun,ended,ast
 FROM registration r JOIN activity a ON a.activity_id=r.activity_id WHERE r.reg_id=NEW.reg_id AND r.student_id=NEW.student_id;
 IF rs IS NULL OR rs<>NEW.status THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='参加记录必须与报名所属学生和状态一致'; END IF;
 IF NEW.status='缺席' AND (ended>NOW() OR ast='取消') THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='活动尚未结束或已取消，不能标记缺席'; END IF;
 IF NEW.status='已签到' THEN
 IF ast='取消' OR NEW.checkin_time IS NULL OR NEW.checkin_time<begun OR NEW.checkin_time>=ended OR NEW.checkin_time>NOW() THEN
 SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='签到时间必须在活动举行期间且不能在未来'; END IF;
 ELSE SET NEW.checkin_time=NULL; END IF;
END$$
DELIMITER ;

DROP TRIGGER IF EXISTS trg_activity_guard_insert;
DELIMITER $$
-- ==================== 功能讲解：trg_activity_guard_insert ====================
-- 对象类型：TRIGGER。
-- 实现说明：新增活动时检查场地容量、同场地活动时间冲突和不可用时段。
CREATE TRIGGER trg_activity_guard_insert BEFORE INSERT ON activity FOR EACH ROW
BEGIN
 DECLARE cap INT DEFAULT NULL;
 DECLARE n INT DEFAULT 0;
 SELECT max_capacity INTO cap FROM venue WHERE venue_id=NEW.venue_id FOR UPDATE;
 IF cap IS NULL OR NEW.max_participants>cap THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='活动人数不得超过场地容量'; END IF;
 IF NEW.activity_status<>'取消' THEN
 SELECT COUNT(*) INTO n FROM activity WHERE venue_id=NEW.venue_id AND activity_id<>NEW.activity_id AND activity_status<>'取消' AND start_time<NEW.end_time AND end_time>NEW.start_time;
 IF n>0 THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='同一场地的活动时间冲突'; END IF;
 SELECT COUNT(*) INTO n FROM venue_slot vs JOIN time_slot t ON t.slot_id=vs.slot_id WHERE vs.venue_id=NEW.venue_id AND vs.is_available=FALSE AND TIMESTAMP(vs.available_date,t.start_time)<NEW.end_time AND TIMESTAMP(vs.available_date,t.end_time)>NEW.start_time;
 IF n>0 THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='活动与场地不可用时段冲突'; END IF;
 END IF;
END$$
DELIMITER ;

DROP TRIGGER IF EXISTS trg_activity_guard_update;
DELIMITER $$
-- ==================== 功能讲解：trg_activity_guard_update ====================
-- 对象类型：TRIGGER。
-- 实现说明：编辑活动时检查容量和冲突；有签到/缺席历史后不可更改举行时间，保护历史统计依据。
CREATE TRIGGER trg_activity_guard_update BEFORE UPDATE ON activity FOR EACH ROW
BEGIN
 DECLARE cap INT DEFAULT NULL;
 DECLARE n INT DEFAULT 0;
 SELECT max_capacity INTO cap FROM venue WHERE venue_id=NEW.venue_id FOR UPDATE;
 IF cap IS NULL OR NEW.max_participants>cap THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='活动人数不得超过场地容量'; END IF;
 IF NEW.start_time<>OLD.start_time OR NEW.end_time<>OLD.end_time THEN
 SELECT COUNT(*) INTO n FROM registration WHERE activity_id=OLD.activity_id AND status IN ('已签到','缺席');
 IF n>0 THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='活动已有签到或缺席历史，不能修改举行时间'; END IF;
 END IF;
 SELECT COUNT(*) INTO n FROM registration WHERE activity_id=OLD.activity_id AND status IN ('已报名','已签到');
 IF NEW.max_participants<n THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='活动人数上限不能低于现有有效报名数'; END IF;
 IF NEW.activity_status<>'取消' THEN
 SELECT COUNT(*) INTO n FROM activity WHERE venue_id=NEW.venue_id AND activity_id<>NEW.activity_id AND activity_status<>'取消' AND start_time<NEW.end_time AND end_time>NEW.start_time;
 IF n>0 THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='同一场地的活动时间冲突'; END IF;
 SELECT COUNT(*) INTO n FROM venue_slot vs JOIN time_slot t ON t.slot_id=vs.slot_id WHERE vs.venue_id=NEW.venue_id AND vs.is_available=FALSE AND TIMESTAMP(vs.available_date,t.start_time)<NEW.end_time AND TIMESTAMP(vs.available_date,t.end_time)>NEW.start_time;
 IF n>0 THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='活动与场地不可用时段冲突'; END IF;
 END IF;
END$$
DELIMITER ;

DROP TRIGGER IF EXISTS trg_window_insert;
DELIMITER $$
-- ==================== 功能讲解：trg_window_insert ====================
-- 对象类型：TRIGGER。
-- 实现说明：报名窗口开始必须早于活动开始，避免配置完全无效的开放入口。
CREATE TRIGGER trg_window_insert BEFORE INSERT ON activity_slot FOR EACH ROW
BEGIN
 DECLARE begun DATETIME;
 DECLARE ts TIME;
 SELECT start_time INTO begun FROM activity WHERE activity_id=NEW.activity_id;
 SELECT start_time INTO ts FROM time_slot WHERE slot_id=NEW.slot_id;
 IF NEW.is_open AND TIMESTAMP(NEW.config_date,ts)>=begun THEN
 SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='报名窗口应从活动开始前开放'; END IF;
END$$
DELIMITER ;

DROP TRIGGER IF EXISTS trg_window_update;
DELIMITER $$
-- ==================== 功能讲解：trg_window_update ====================
-- 对象类型：TRIGGER。
-- 实现说明：编辑报名窗口时同样检查窗口开始与活动开始的先后关系。
CREATE TRIGGER trg_window_update BEFORE UPDATE ON activity_slot FOR EACH ROW
BEGIN
 DECLARE begun DATETIME;
 DECLARE ts TIME;
 SELECT start_time INTO begun FROM activity WHERE activity_id=NEW.activity_id;
 SELECT start_time INTO ts FROM time_slot WHERE slot_id=NEW.slot_id;
 IF NEW.is_open AND TIMESTAMP(NEW.config_date,ts)>=begun THEN
 SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='报名窗口应从活动开始前开放'; END IF;
END$$
DELIMITER ;

DROP TRIGGER IF EXISTS trg_venue_capacity;
DELIMITER $$
-- ==================== 功能讲解：trg_venue_capacity ====================
-- 对象类型：TRIGGER。
-- 实现说明：场地容量不能调低到小于关联非取消活动的人数上限。
CREATE TRIGGER trg_venue_capacity BEFORE UPDATE ON venue FOR EACH ROW
BEGIN
 DECLARE n INT;
 SELECT COUNT(*) INTO n FROM activity WHERE venue_id=OLD.venue_id AND activity_status<>'取消' AND max_participants>NEW.max_capacity;
 IF n>0 THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='场地容量不能低于关联活动人数上限'; END IF;
END$$
DELIMITER ;

DROP TRIGGER IF EXISTS trg_venue_slot_insert;
DELIMITER $$
-- ==================== 功能讲解：trg_venue_slot_insert ====================
-- 对象类型：TRIGGER。
-- 实现说明：新增不可用场地时段时检查是否已有活动重叠，存在则拒绝。
CREATE TRIGGER trg_venue_slot_insert BEFORE INSERT ON venue_slot FOR EACH ROW
BEGIN
 DECLARE n INT;
 DECLARE ts TIME;
 DECLARE te TIME;
 SELECT start_time,end_time INTO ts,te FROM time_slot WHERE slot_id=NEW.slot_id;
 IF NEW.is_available=FALSE THEN
 SELECT COUNT(*) INTO n FROM activity WHERE venue_id=NEW.venue_id AND activity_status<>'取消'
 AND start_time<TIMESTAMP(NEW.available_date,te) AND end_time>TIMESTAMP(NEW.available_date,ts);
 IF n>0 THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='该场地时段已有活动，不能设为不可用'; END IF;
 END IF;
END$$
DELIMITER ;

DROP TRIGGER IF EXISTS trg_venue_slot_update;
DELIMITER $$
-- ==================== 功能讲解：trg_venue_slot_update ====================
-- 对象类型：TRIGGER。
-- 实现说明：修改场地可用性时检查现有活动，避免关闭已经安排活动的时段。
CREATE TRIGGER trg_venue_slot_update BEFORE UPDATE ON venue_slot FOR EACH ROW
BEGIN
 DECLARE n INT;
 DECLARE ts TIME;
 DECLARE te TIME;
 SELECT start_time,end_time INTO ts,te FROM time_slot WHERE slot_id=NEW.slot_id;
 IF NEW.is_available=FALSE THEN
 SELECT COUNT(*) INTO n FROM activity WHERE venue_id=NEW.venue_id AND activity_status<>'取消'
 AND start_time<TIMESTAMP(NEW.available_date,te) AND end_time>TIMESTAMP(NEW.available_date,ts);
 IF n>0 THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='该场地时段已有活动，不能设为不可用'; END IF;
 END IF;
END$$
DELIMITER ;

DROP TRIGGER IF EXISTS trg_time_slot_guard;
DELIMITER $$
-- ==================== 功能讲解：trg_time_slot_guard ====================
-- 对象类型：TRIGGER。
-- 实现说明：已被配置引用的时段不能直接修改起止时间，避免已有窗口或占用安排被悄悄改变。
CREATE TRIGGER trg_time_slot_guard BEFORE UPDATE ON time_slot FOR EACH ROW
BEGIN
 DECLARE n INT;
 IF NEW.start_time<>OLD.start_time OR NEW.end_time<>OLD.end_time THEN
 SELECT (SELECT COUNT(*) FROM venue_slot WHERE slot_id=OLD.slot_id)+(SELECT COUNT(*) FROM activity_slot WHERE slot_id=OLD.slot_id) INTO n;
 IF n>0 THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='时段已有配置引用，请先移除引用或新建时段'; END IF;
 END IF;
END$$
DELIMITER ;
