"""真实 MySQL 集成测试；仅创建/删除本进程生成的 campus_test_* 数据库。"""
import contextlib
import importlib.util
import io
import os
from pathlib import Path
import unittest
from unittest.mock import patch
import uuid
from concurrent.futures import ThreadPoolExecutor

import pymysql
from pymysql.cursors import DictCursor

ROOT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('campus', ROOT / '校园活动系统_改进版_注释版.py')
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)
SQL = (ROOT / '校园活动系统_新建演示数据库_注释版.sql').read_text(encoding='utf-8-sig')
CONFIG = dict(host=os.getenv('TEST_DB_HOST', '127.0.0.1'),
              port=int(os.getenv('TEST_DB_PORT', '3306')),
              user=os.getenv('TEST_DB_USER', 'root'),
              password=os.getenv('TEST_DB_PASSWORD', ''), charset='utf8mb4', cursorclass=DictCursor)

def import_sql(conn, sql):
    delimiter, pending = ';', []
    with conn.cursor() as cur:
        for line in sql.splitlines():
            if line.strip().startswith('--') or not line.strip():
                continue
            if line.upper().startswith('DELIMITER '):
                delimiter = line.split()[1]
                continue
            pending.append(line)
            if line.rstrip().endswith(delimiter):
                cur.execute('\n'.join(pending).rstrip()[:-len(delimiter)])
                pending = []
    if pending:
        raise AssertionError('Unterminated SQL')
    conn.commit()

class SystemTests(unittest.TestCase):
    def setUp(self):
        self.db = 'campus_test_' + uuid.uuid4().hex[:16]
        self.conn = pymysql.connect(**CONFIG)
        self.addCleanup(self.cleanup)
        import_sql(self.conn, SQL.replace('campus_activity_db_v2', self.db))
        self.run_sql('SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED')
        self.output = io.StringIO()
        self.silence = contextlib.redirect_stdout(self.output)
        self.silence.__enter__()
        self.addCleanup(self.silence.__exit__, None, None, None)

    def cleanup(self):
        self.conn.rollback()
        with self.conn.cursor() as cur:
            cur.execute('DROP DATABASE `' + self.db + '`')
        self.conn.close()

    def run_sql(self, sql, args=None):
        with self.conn.cursor() as cur:
            cur.execute(sql, args)
            rows = cur.fetchall()
        self.conn.commit()
        return rows

    def status(self, sid='S202406', aid='AC001'):
        return self.run_sql('SELECT r.status AS r,d.status AS d,d.checkin_code AS code FROM registration r JOIN attendance d ON r.reg_id=d.reg_id WHERE r.student_id=%s AND r.activity_id=%s', (sid, aid))[0]

    def invoke(self, fn, inputs, *args):
        with patch('builtins.input', side_effect=inputs):
            return fn(self.conn, *args)

    def update(self, table, pk, changes):
        fields = [f for f in app.FIELD_CONFIG[table][1:] if not (table in ('attendance','registration') and f[0] in ('student_id','reg_id','activity_id'))]
        self.invoke(app.update_entity, [pk] + [str(changes.get(f[0], '')) for f in fields], table, 'A001')

    def test_schema_and_views(self):
        self.assertEqual(len(self.run_sql("SHOW FULL TABLES WHERE Table_type='BASE TABLE'")), 11)
        self.assertEqual(len(self.run_sql('SHOW TRIGGERS')), 13)
        for view in ('v_activity_registration_stats','v_student_attendance_stats','v_venue_usage_stats','v_current_blacklist'):
            self.assertTrue(self.run_sql('SELECT * FROM ' + view))
        self.assertFalse(self.run_sql("SELECT d.attend_id FROM attendance d JOIN registration r ON r.reg_id=d.reg_id JOIN activity a ON a.activity_id=r.activity_id WHERE d.status='已签到' AND (d.checkin_time<a.start_time OR d.checkin_time>=a.end_time)"))

    def test_last_seat_concurrency(self):
        self.run_sql("UPDATE activity SET max_participants=3 WHERE activity_id='AC001'")
        def attempt(sid):
            conn=pymysql.connect(**CONFIG,database=self.db)
            try:
                with conn.cursor() as cur: cur.execute('SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED')
                app.register_activity(conn,sid,'AC001')
                return 'ok'
            except ValueError:
                conn.rollback()
                return 'full'
            finally: conn.close()
        with ThreadPoolExecutor(max_workers=2) as pool:
            result=list(pool.map(attempt,['S202403','S202406']))
        self.assertCountEqual(result,['ok','full'])
        self.assertEqual(self.run_sql("SELECT COUNT(*) AS n FROM registration WHERE activity_id='AC001' AND status='已报名'")[0]['n'],3)

    def test_crud_related_entities(self):
        dates=self.run_sql("SELECT CURRENT_DATE AS today, DATE_ADD(CURRENT_DATE,INTERVAL 20 DAY) AS future, NOW() AS now, DATE_ADD(NOW(),INTERVAL 1 DAY) AS tomorrow")[0]
        today,future=str(dates['today']),str(dates['future'])
        rows={
            'activity':['ACX','测试活动','V001','讲座','20',future+' 14:00:00',future+' 16:00:00',''],
            'announcement':['NX','测试公告','',str(dates['now']),str(dates['tomorrow']),''],
            'blacklist':['BX','S202406',today,future,'','测试原因',''],
            'venue_slot':['VSX','T001','V004',future,''],
            'activity_slot':['ASX','AC003','T001',today,'']}
        changes={'activity':{'activity_name':'修改活动'},'announcement':{'content':'修改公告'},'blacklist':{'reason':'修改原因'},'venue_slot':{'is_available':'N'},'activity_slot':{'is_open':'N'}}
        for table,inputs in rows.items():
            with self.subTest(table=table):
                self.invoke(app.add_entity,inputs,table,'A001')
                self.update(table,inputs[0],changes[table])
                self.invoke(app.delete_entity,[inputs[0],'y'],table,'A001')
                self.assertFalse(self.run_sql(f'SELECT * FROM {table} WHERE {app.PK_MAP[table]}=%s',(inputs[0],)))

    def test_attendance_maintenance(self):
        self.run_sql("INSERT INTO registration(reg_id,student_id,activity_id) VALUES('RX','S202406','AC001')")
        self.invoke(app.add_entity,['ATX','RX','S202406','','',''],'attendance','A001')
        self.update('attendance','ATX',{'status':'已取消'})
        self.assertEqual(self.status()['r'],'已取消')
        self.invoke(app.delete_entity,['ATX','y'],'attendance','A001')
        self.assertFalse(self.run_sql("SELECT * FROM registration WHERE reg_id='RX'"))

    def test_login_and_permissions(self):
        self.assertTrue(app.login_student(self.conn,'S202401','123456'))
        self.assertFalse(app.login_student(self.conn,'S202401','wrong'))
        self.assertTrue(app.login_admin(self.conn,'A001','123456'))
        app.require_admin(self.conn, 'A002')
        with self.assertRaises(ValueError): app.require_admin(self.conn, 'A002', True)
        self.run_sql("UPDATE student SET status='禁用' WHERE student_id='S202406'")
        self.assertFalse(app.login_student(self.conn,'S202406','123456'))
        with self.assertRaises(ValueError): app.register_activity(self.conn,'S202406','AC001')

    def test_registration_cancel_restore(self):
        app.register_activity(self.conn,'S202406','AC001')
        before = self.status()
        self.assertEqual((before['r'],before['d']), ('已报名','已报名'))
        with self.assertRaises(ValueError): app.register_activity(self.conn,'S202406','AC001')
        self.conn.rollback()
        app.cancel_registration(self.conn,'S202406','AC001')
        self.assertEqual(self.status()['r'], '已取消')
        app.register_activity(self.conn,'S202406','AC001')
        self.assertEqual(self.status()['r'], '已报名')
        self.assertNotEqual(self.status()['code'], before['code'])

    def test_blacklist_and_absence_restrictions(self):
        for sid in ('S202404','S202405'):
            with self.assertRaises(ValueError): app.register_activity(self.conn,sid,'AC001')
            self.conn.rollback()
        self.run_sql("UPDATE blacklist SET end_date=DATE_SUB(CURRENT_DATE,INTERVAL 1 DAY), start_date=DATE_SUB(CURRENT_DATE,INTERVAL 2 DAY)")
        app.expire_blacklists(self.conn)
        self.assertFalse(app.has_active_blacklist(self.conn,'S202404'))
        app.register_activity(self.conn,'S202404','AC001')

    def test_capacity_window_and_direct_sql_guards(self):
        self.run_sql("UPDATE activity SET max_participants=2 WHERE activity_id='AC001'")
        with self.assertRaises(ValueError): app.register_activity(self.conn,'S202406','AC001')
        self.conn.rollback()
        with self.assertRaises(pymysql.MySQLError):
            self.run_sql("INSERT INTO registration(reg_id,student_id,activity_id) VALUES('RX','S202406','AC001')")
        self.conn.rollback()
        self.run_sql("UPDATE activity_slot SET is_open=FALSE WHERE activity_id='AC002'")
        with self.assertRaises(ValueError): app.register_activity(self.conn,'S202406','AC002')

    def test_checkin_and_invalid_codes(self):
        app.register_activity(self.conn,'S202406','AC001')
        code = self.status()['code']
        with self.assertRaises(ValueError): app.check_in(self.conn,'S202406','AC001',code)
        self.conn.rollback()
        self.run_sql("UPDATE activity SET start_time=DATE_SUB(NOW(),INTERVAL 10 MINUTE),end_time=DATE_ADD(NOW(),INTERVAL 1 HOUR) WHERE activity_id='AC001'")
        for sid, bad in [('S202406','WRONG'),('S202403',code)]:
            with self.assertRaises(ValueError): app.check_in(self.conn,sid,'AC001',bad)
            self.conn.rollback()
        app.check_in(self.conn,'S202406','AC001',code)
        self.assertEqual(self.status()['r'], '已签到')
        with self.assertRaises(ValueError): app.check_in(self.conn,'S202406','AC001',code)
        self.conn.rollback()
        with self.assertRaises(ValueError): app.cancel_registration(self.conn,'S202406','AC001')

    def test_automatic_absence_and_cancel_settlement(self):
        self.run_sql("UPDATE activity SET start_time=DATE_SUB(NOW(),INTERVAL 2 HOUR),end_time=DATE_SUB(NOW(),INTERVAL 1 HOUR) WHERE activity_id='AC001'")
        app.expire_blacklists(self.conn)
        self.assertEqual(self.status('S202401')['r'], '缺席')
        self.run_sql("UPDATE activity SET activity_status='取消' WHERE activity_id='AC002'")
        app.expire_blacklists(self.conn)
        self.assertEqual(self.status('S202403','AC002')['r'], '已取消')

    def test_queries_and_statistics(self):
        self.assertEqual(len(app.query_available_activities(self.conn)),3)
        self.assertTrue(app.query_available_activities(self.conn,'讲座','学术'))
        self.assertTrue(app.query_my_registrations(self.conn,'S202401'))
        self.assertEqual(len(app.search_students(self.conn,student_id='S202401')),1)
        self.assertTrue(app.query_student_registrations(self.conn))
        self.assertTrue(app.query_activity_registrations(self.conn))
        self.assertTrue(app.list_activity_slots(self.conn))
        self.assertTrue(app.list_blacklists(self.conn))
        dates=('2000-01-01','2099-12-31')
        heat=app.statistics_activity_heat(self.conn,*dates,'DESC')
        self.assertEqual(sum(int(r['registration_count']) for r in heat),5)
        usage=app.statistics_venue_usage(self.conn,*dates,'DESC')
        self.assertTrue(all(0<=r['utilization_rate']<=100 for r in usage))
        self.assertEqual(sum(r['checkin_count'] for r in app.statistics_active_students(self.conn,*dates)),1)
        self.assertEqual(sum(r['absent_count'] for r in app.statistics_absent_students(self.conn,*dates)),1)
        app.show_announcements(self.conn)
        self.assertIn('人工智能',self.output.getvalue())
        for table in app.FIELD_CONFIG: app.list_entity(self.conn,table)
        self.assertNotIn('123456', self.output.getvalue())

    def test_venue_and_time_guards(self):
        for sql in ["UPDATE venue SET max_capacity=1 WHERE venue_id='V001'",
                    "UPDATE activity SET max_participants=301 WHERE activity_id='AC001'",
                    "UPDATE time_slot SET start_time='01:00:00' WHERE slot_id='TREG'",
                    "UPDATE activity_slot SET config_date=DATE_ADD(CURRENT_DATE,INTERVAL 10 DAY) WHERE config_id='AS001'",
                    "UPDATE activity SET end_time=NOW() WHERE activity_id='AC004'"]:
            with self.assertRaises(pymysql.MySQLError): self.run_sql(sql)
            self.conn.rollback()

    def test_password_change_and_user_management(self):
        with patch.object(app,'getpass',side_effect=['123456','newpass123','newpass123']):
            app.change_own_password(self.conn,'student','S202406')
        self.assertTrue(app.login_student(self.conn,'S202406','newpass123'))
        self.invoke(app.user_management,['3','S202406','y','5','S202406','y','0'],'A001')
        self.assertFalse(app.account_enabled(self.conn,'student','S202406'))
        self.invoke(app.user_management,['5','S202406','y','0'],'A001')
        self.assertTrue(app.login_student(self.conn,'S202406','123456'))

    def test_crud_basic_entities(self):
        rows={'venue':['VX','测试场地','','测试校区','50'],
              'time_slot':['TX','测试时段','01:00:00','02:00:00'],
              'student':['SX','测试学生','','测试班','2026','软件工程','',''],
              'admin':['AX','测试管理员','','','']}
        for table, inputs in rows.items():
            with self.subTest(table=table):
                self.invoke(app.add_entity, inputs, table, 'A001')
                column={'venue':'venue_name','time_slot':'slot_name','student':'name','admin':'name'}[table]
                self.update(table,inputs[0],{column:'修改后'})
                self.assertEqual(self.run_sql(f'SELECT {column} AS value FROM {table} WHERE {app.PK_MAP[table]}=%s',(inputs[0],))[0]['value'],'修改后')
                self.invoke(app.delete_entity,[inputs[0],'y'],table,'A001')

    def test_admin_registration_crud(self):
        self.invoke(app.add_entity,['RX','S202406','AC001','',''],'registration','A001')
        self.update('registration','RX',{'status':'已取消'})
        self.assertEqual(self.status()['d'],'已取消')
        self.update('registration','RX',{'status':'已报名'})
        self.assertEqual(self.status()['d'],'已报名')
        self.invoke(app.delete_entity,['RX','y'],'registration','A001')
        self.assertFalse(self.run_sql("SELECT * FROM attendance WHERE reg_id='RX'"))

    def test_main_student_and_admin_menus(self):
        cfg=dict(app.DB_CONFIG, **CONFIG, database=self.db)
        with patch.dict(app.DB_CONFIG,cfg), patch.object(app,'getpass',return_value='123456'):
            with patch('builtins.input',side_effect=['student','S202406','1','','','','4','','','7','0']): app.main()
            with patch('builtins.input',side_effect=['admin','A001','0']): app.main()
        text=self.output.getvalue()
        self.assertIn('学生菜单',text)
        self.assertIn('管理员菜单',text)
        self.assertNotIn('操作失败',text)
        self.assertNotIn('无法连接',text)

if __name__ == '__main__':
    unittest.main(verbosity=2)
