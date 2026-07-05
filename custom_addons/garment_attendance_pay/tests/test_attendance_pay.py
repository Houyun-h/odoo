from datetime import timedelta
from calendar import monthrange
import re

from odoo.tests.common import HttpCase, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestGarmentAttendancePay(TransactionCase):
    def _weekday_count(self, year, month):
        return sum(
            1
            for day in range(1, monthrange(year, month)[1] + 1)
            if self.env["garment.daily.wage"]._fields["work_date"].from_string("%04d-%02d-%02d" % (year, month, day)).weekday() < 5
        )

    def test_upload_hourly_attendance_creates_wage_with_late_and_early_flags(self):
        result = self.env["garment.attendance.upload.service"].upload_records({
            "records": [{
                "name": "张三",
                "employee_code": "800901",
                "morning_check_in": "20260701-8.29",
                "morning_check_out": "20260701-12.32",
                "evening_check_in": "20260701-13.27",
                "evening_check_out": "20260701-21.08",
                "pay_type": "hourly",
                "hourly_rate": 30,
                "rounding": "floor",
            }],
            "rule": {
                "name": "默认服装厂考勤规则",
                "morning_start": "08:30",
                "morning_end": "12:30",
                "evening_start": "13:30",
                "evening_end": "21:30",
            },
        })

        self.assertEqual(result["count"], 1)
        wage = self.env["garment.daily.wage"].search([
            ("employee_code", "=", "800901"),
            ("work_date", "=", "2026-07-01"),
        ])
        self.assertEqual(len(wage), 1)
        self.assertEqual(wage.employee_id.name, "张三")
        self.assertEqual(wage.pay_type, "hourly")
        self.assertEqual(wage.rounding, "floor")
        self.assertEqual(wage.late_count, 0)
        self.assertEqual(wage.early_leave_count, 1)
        self.assertEqual(wage.worked_hours, 11.0)
        self.assertEqual(wage.hourly_rate, 30.0)
        self.assertEqual(wage.deduction_amount, 0.0)
        self.assertEqual(wage.total_wage, 330.0)

        raw = self.env["garment.attendance.raw"].search([
            ("employee_code", "=", "800901"),
            ("work_date", "=", "2026-07-01"),
        ])
        self.assertEqual(len(raw), 1)
        self.assertEqual(raw.employee_name, "张三")

    def test_upload_rejects_ambiguous_pm_times(self):
        with self.assertRaisesRegex(ValueError, "Use 24-hour time"):
            self.env["garment.attendance.upload.service"].upload_records({
                "records": [{
                    "name": "张三",
                    "employee_code": "800901",
                    "morning_check_in": "20260701-8.29",
                    "morning_check_out": "20260701-12.32",
                    "evening_check_in": "20260701-1.27",
                    "evening_check_out": "20260701-9.08",
                    "pay_type": "hourly",
                    "hourly_rate": 30,
                    "rounding": "floor",
                }],
            })

    def test_backend_menu_actions_and_views_are_registered(self):
        xmlids = [
            "garment_attendance_pay.menu_garment_erp_root",
            "garment_attendance_pay.menu_garment_attendance_data",
            "garment_attendance_pay.menu_garment_wage_calculation",
            "garment_attendance_pay.menu_garment_system_settings",
            "garment_attendance_pay.action_garment_attendance_raw",
            "garment_attendance_pay.action_garment_daily_wage",
            "garment_attendance_pay.action_garment_attendance_rule",
            "garment_attendance_pay.action_garment_pay_rule",
            "garment_attendance_pay.view_garment_daily_wage_list",
            "garment_attendance_pay.view_garment_daily_wage_form",
        ]
        for xmlid in xmlids:
            self.assertTrue(self.env.ref(xmlid), "%s should be registered" % xmlid)

    def test_daily_wage_action_returns_current_wage_payload(self):
        self.env["garment.attendance.upload.service"].upload_records({
            "records": [{
                "name": "王五",
                "employee_code": "800903",
                "morning_check_in": "20260701-8.30",
                "morning_check_out": "20260701-12.30",
                "evening_check_in": "20260701-13.30",
                "evening_check_out": "20260701-21.30",
                "pay_type": "hourly",
                "hourly_rate": 30,
                "rounding": "floor",
            }],
        })
        wage = self.env["garment.daily.wage"].search([("employee_code", "=", "800903")], limit=1)

        result = wage.action_get_wage_payload()

        self.assertEqual(result["employee_code"], "800903")
        self.assertEqual(result["total_wage"], 360.0)

    def test_raw_attendance_list_action_computes_selected_wages(self):
        employees = self.env["hr.employee"].create([
            {"name": "赵六", "barcode": "800904"},
            {"name": "钱七", "barcode": "800905"},
        ])
        raw_records = self.env["garment.attendance.raw"].create([
            {
                "employee_id": employees[0].id,
                "employee_name": "赵六",
                "employee_code": "800904",
                "work_date": "2026-07-01",
                "morning_check_in_raw": "20260701-8.30",
                "morning_check_out_raw": "20260701-12.30",
                "evening_check_in_raw": "20260701-13.30",
                "evening_check_out_raw": "20260701-21.30",
                "pay_type": "hourly",
                "hourly_rate": 30,
                "rounding": "floor",
            },
            {
                "employee_id": employees[1].id,
                "employee_name": "钱七",
                "employee_code": "800905",
                "work_date": "2026-07-01",
                "morning_check_in_raw": "20260701-8.31",
                "morning_check_out_raw": "20260701-12.30",
                "evening_check_in_raw": "20260701-13.30",
                "evening_check_out_raw": "20260701-21.30",
                "pay_type": "hourly",
                "hourly_rate": 30,
                "rounding": "floor",
            },
        ])

        action = raw_records.action_compute_wage()

        wages = self.env["garment.daily.wage"].search([
            ("employee_code", "in", ["800904", "800905"]),
            ("work_date", "=", "2026-07-01"),
        ])
        self.assertEqual(len(wages), 2)
        self.assertEqual(action["tag"], "display_notification")
        self.assertIn("2", action["params"]["message"])

    def test_raw_attendance_compute_action_is_bound_to_list_only(self):
        server_action = self.env.ref("garment_attendance_pay.action_compute_selected_attendance_wages")
        self.assertEqual(server_action.binding_model_id.model, "garment.attendance.raw")
        self.assertEqual(server_action.binding_view_types, "list")

        form_view = self.env.ref("garment_attendance_pay.view_garment_attendance_raw_form")
        self.assertNotIn("action_compute_wage", form_view.arch_db)

    def test_compute_wage_reuses_inactive_employee_with_same_badge(self):
        employee = self.env["hr.employee"].create({"name": "停用员工", "barcode": "800950", "active": False})
        raw = self.env["garment.attendance.raw"].create({
            "employee_id": employee.id,
            "employee_name": "停用员工",
            "employee_code": "800950",
            "work_date": "2026-07-04",
            "morning_check_in_raw": "20260704-8.30",
            "morning_check_out_raw": "20260704-12.30",
            "evening_check_in_raw": "20260704-13.30",
            "evening_check_out_raw": "20260704-21.30",
            "pay_type": "hourly",
            "hourly_rate": 30,
            "rounding": "floor",
        })

        raw.action_compute_wage()

        employees = self.env["hr.employee"].with_context(active_test=False).search([("barcode", "=", "800950")])
        self.assertEqual(len(employees), 1)
        wage = self.env["garment.daily.wage"].search([("employee_code", "=", "800950")], limit=1)
        self.assertEqual(wage.employee_id, employee)

    def test_employee_pay_rule_is_authoritative_for_hourly_piece_and_fixed_wages(self):
        employees = self.env["hr.employee"].create([
            {"name": "计时员工", "barcode": "812001"},
            {"name": "计件员工", "barcode": "812002"},
            {"name": "固定员工", "barcode": "812003"},
        ])
        self.env["garment.pay.rule"].create([
            {
                "employee_id": employees[0].id,
                "employee_code": "812001",
                "pay_type": "hourly",
                "hourly_rate": 30,
                "default_rounding": "floor",
            },
            {
                "employee_id": employees[1].id,
                "employee_code": "812002",
                "pay_type": "piece",
                "piece_rate": 2.5,
                "default_rounding": "floor",
            },
            {
                "employee_id": employees[2].id,
                "employee_code": "812003",
                "pay_type": "fixed",
                "fixed_salary": 5200,
                "fixed_salary_period": "monthly",
                "default_rounding": "floor",
            },
        ])
        raw_records = self.env["garment.attendance.raw"].create([
            {
                "employee_id": employees[0].id,
                "employee_name": "计时员工",
                "employee_code": "812001",
                "work_date": "2026-07-06",
                "morning_check_in_raw": "20260706-8.30",
                "morning_check_out_raw": "20260706-12.30",
                "evening_check_in_raw": "20260706-13.30",
                "evening_check_out_raw": "20260706-21.30",
                "pay_type": "fixed",
                "rounding": "floor",
            },
            {
                "employee_id": employees[1].id,
                "employee_name": "计件员工",
                "employee_code": "812002",
                "work_date": "2026-07-06",
                "morning_check_in_raw": "20260706-8.30",
                "morning_check_out_raw": "20260706-12.30",
                "evening_check_in_raw": "20260706-13.30",
                "evening_check_out_raw": "20260706-21.30",
                "pay_type": "hourly",
                "hourly_rate": 999,
                "piece_quantity": 80,
                "rounding": "floor",
            },
            {
                "employee_id": employees[2].id,
                "employee_name": "固定员工",
                "employee_code": "812003",
                "work_date": "2026-07-06",
                "morning_check_in_raw": "20260706-8.30",
                "morning_check_out_raw": "20260706-12.30",
                "evening_check_in_raw": "20260706-13.30",
                "evening_check_out_raw": "20260706-21.30",
                "pay_type": "hourly",
                "hourly_rate": 999,
                "rounding": "floor",
            },
        ])

        raw_records.action_compute_wage()

        hourly = self.env["garment.daily.wage"].search([("employee_code", "=", "812001")], limit=1)
        piece = self.env["garment.daily.wage"].search([("employee_code", "=", "812002")], limit=1)
        fixed = self.env["garment.daily.wage"].search([("employee_code", "=", "812003")], limit=1)
        self.assertEqual(hourly.pay_type, "hourly")
        self.assertEqual(hourly.total_wage, 360)
        self.assertEqual(piece.pay_type, "piece")
        self.assertEqual(piece.total_wage, 200)
        self.assertEqual(fixed.pay_type, "fixed")
        self.assertAlmostEqual(fixed.total_wage, 5200 / self._weekday_count(2026, 7), places=2)


@tagged("post_install", "-at_install")
class TestGarmentAttendancePayApi(HttpCase):
    def test_default_login_redirects_to_garment_app(self):
        login_page = self.url_open("/web/login")
        csrf_token = re.search('name="csrf_token" value="([^"]+)"', login_page.text).group(1)
        response = self.url_open("/web/login", data={
            "login": "admin",
            "password": "admin",
            "csrf_token": csrf_token,
        })
        response.raise_for_status()

        self.assertEqual(response.request.path_url, "/garment/app")

    def test_login_page_uses_garment_branding_without_odoo_promo(self):
        response = self.url_open("/web/login")
        response.raise_for_status()

        text = response.text
        self.assertIn("服装生产管理", text)
        self.assertIn("裁", text)
        self.assertIn(">账号<", text)
        self.assertIn("请输入账号", text)
        self.assertNotIn(">Email<", text)
        self.assertNotIn("Enter your email", text)
        self.assertNotIn("Don't have an account?", text)
        self.assertNotIn("Use a Passkey", text)
        self.assertNotIn("Your logo", text)
        self.assertNotIn("Manage Databases", text)
        self.assertNotIn("Powered by", text)

    def test_admin_role_is_called_xingzheng_and_can_manage_employees(self):
        group = self.env.ref("garment_attendance_pay.group_garment_attendance")
        user = self.env["res.users"].create({
            "name": "行政账号",
            "login": "xingzheng-test",
            "password": "xingzheng-test",
            "group_ids": [(6, 0, [group.id, self.env.ref("base.group_user").id])],
        })
        self.authenticate(user.login, "xingzheng-test")

        data = self.make_jsonrpc_request("/garment/app/data")
        attendance_role = [role for role in data["permissions"]["roles"] if role["名称"] == "员工考勤"][0]
        self.assertEqual(attendance_role["角色"], "行政")
        self.assertIn("员工管理", attendance_role["说明"])
        self.assertTrue(data["permissions"]["can_manage_employees"])
        self.assertFalse(data["permissions"]["can_manage_settings"])
        self.assertIn("员工管理", data["navigation"])
        self.assertNotIn("系统设置", data["navigation"])

        saved = self.make_jsonrpc_request("/garment/app/employee/save", {
            "values": {
                "employee_code": "816001",
                "name": "行政新增员工",
                "department": "裁剪部",
                "status": "在职",
            },
        })
        self.assertEqual(saved["员工ID"], "816001")

    def test_warehouse_role_cannot_see_or_manage_employees(self):
        group = self.env.ref("garment_attendance_pay.group_garment_warehouse")
        user = self.env["res.users"].create({
            "name": "仓管账号",
            "login": "warehouse-test",
            "password": "warehouse-test",
            "group_ids": [(6, 0, [group.id, self.env.ref("base.group_user").id])],
        })
        self.authenticate(user.login, "warehouse-test")

        data = self.make_jsonrpc_request("/garment/app/data")

        self.assertTrue(data["permissions"]["can_manage_warehouse"])
        self.assertFalse(data["permissions"]["can_manage_employees"])
        self.assertNotIn("员工管理", data["navigation"])
        self.assertIn("产品库存", data["navigation"])

        denied = self.make_jsonrpc_request("/garment/app/employee/save", {
            "values": {
                "employee_code": "816002",
                "name": "仓管不应新增",
                "department": "仓储部",
                "status": "在职",
            },
        })
        self.assertEqual(denied["错误"], "没有权限操作员工档案")

    def test_garment_app_shell_is_standalone_chinese_ui(self):
        self.authenticate("admin", "admin")

        response = self.url_open("/garment/app")

        self.assertEqual(response.status_code, 200)
        text = response.text
        self.assertIn("服装生产管理", text)
        self.assertNotIn("My Company", text)
        self.assertNotIn("Discuss", text)

    def test_garment_app_data_returns_clean_chinese_business_payload(self):
        self.authenticate("admin", "admin")
        today = self.env["garment.daily.wage"]._fields["work_date"].today()
        yesterday = today - timedelta(days=1)
        active_employee = self.env["hr.employee"].create({"name": "首页员工", "barcode": "820001"})
        inactive_employee = self.env["hr.employee"].create({"name": "离职员工", "barcode": "820002", "active": False})
        self.env["garment.daily.wage"].create({
            "employee_id": active_employee.id,
            "employee_code": "820001",
            "work_date": today,
            "pay_type": "hourly",
            "rounding": "floor",
            "worked_hours": 8,
            "hourly_rate": 30,
            "total_wage": 240,
            "review_state": "confirmed",
        })
        self.env["garment.daily.wage"].create({
            "employee_id": inactive_employee.id,
            "employee_code": "820002",
            "work_date": yesterday,
            "pay_type": "hourly",
            "rounding": "floor",
            "worked_hours": 8,
            "hourly_rate": 30,
            "total_wage": 999,
        })
        self.env["garment.inventory.item"].create({
            "sku": "SKU-001",
            "name": "棉布",
            "category": "面料",
            "warehouse": "主仓",
            "quantity": 120,
            "unit_cost": 18,
            "status": "normal",
        })

        result = self.make_jsonrpc_request("/garment/app/data")

        self.assertEqual(result["title"], "服装生产管理")
        self.assertIn("员工管理", result["navigation"])
        self.assertIn("产品库存", result["navigation"])
        self.assertIn("进货库存", result["navigation"])
        self.assertEqual(result["inventory"]["items"][0]["库存状态"], "正常")
        self.assertIn("低库存SKU", result["cards"])
        self.assertIn("待复核工资", result["cards"])
        self.assertIn("在职员工数", result["cards"])
        self.assertNotIn("今日应发工资", result["cards"])
        self.assertGreaterEqual(result["cards"]["在职员工数"], 1)
        self.assertIn("总资产", result["finance_summary"])
        self.assertIn("账户余额", result["finance_summary"])
        self.assertIn("库存总额", result["finance_summary"])
        self.assertIn("应收欠款", result["finance_summary"])
        self.assertIn("应付欠款", result["finance_summary"])
        self.assertIn("本期出库数量", result["inventory_analysis"])
        self.assertIn("本期出库金额", result["inventory_analysis"])
        self.assertIn("积压数量", result["inventory_analysis"])
        self.assertIn("资金占用", result["inventory_analysis"])
        self.assertTrue(result["inventory"]["items"][0]["id"])

    def test_attendance_workflow_validates_calculates_confirms_and_exports(self):
        self.authenticate("admin", "admin")
        employee = self.env["hr.employee"].create({"name": "孙八", "barcode": "800906"})
        self.env["garment.attendance.raw"].create([
            {
                "employee_id": employee.id,
                "employee_name": "孙八",
                "employee_code": "800906",
                "work_date": "2026-07-03",
                "morning_check_in_raw": "20260703-8.30",
                "morning_check_out_raw": "20260703-12.30",
                "evening_check_in_raw": "20260703-13.30",
                "evening_check_out_raw": "20260703-21.30",
                "pay_type": "hourly",
                "hourly_rate": 30,
                "rounding": "floor",
            },
            {
                "employee_id": employee.id,
                "employee_name": "Invalid Name",
                "employee_code": "",
                "work_date": "2026-07-03",
                "morning_check_in_raw": "8.30",
                "morning_check_out_raw": "",
                "evening_check_in_raw": "13.30",
                "evening_check_out_raw": "21.30",
                "pay_type": "hourly",
                "hourly_rate": 30,
                "rounding": "floor",
            },
        ])

        validation = self.make_jsonrpc_request("/garment/app/attendance/validate")
        self.assertGreaterEqual(validation["异常数量"], 1)
        self.assertTrue(self.env["garment.attendance.exception"].search([("状态", "=", "待处理")]))

        valid_raw = self.env["garment.attendance.raw"].search([("employee_code", "=", "800906")], limit=1)
        invalid_raw = self.env["garment.attendance.raw"].search([("employee_code", "=", "")], limit=1)

        calculation = self.make_jsonrpc_request("/garment/app/wages/calculate", {"raw_ids": [valid_raw.id]})
        self.assertGreaterEqual(calculation["已计算"], 1)
        wage = self.env["garment.daily.wage"].search([("employee_code", "=", "800906")], limit=1)
        self.assertEqual(wage.review_state, "draft")
        self.assertIn("取整后工时", wage.get_readable_detail())

        skipped = self.make_jsonrpc_request("/garment/app/wages/calculate", {"raw_ids": [invalid_raw.id]})
        self.assertEqual(skipped["已计算"], 0)

        confirmation = self.make_jsonrpc_request("/garment/app/wages/confirm", {"wage_ids": [wage.id]})
        self.assertEqual(confirmation["复核完成"], 1)
        self.assertEqual(wage.review_state, "confirmed")

        export = self.make_jsonrpc_request("/garment/app/wages/export", {"wage_ids": [wage.id]})
        self.assertIn("员工ID,姓名,日期,工资类型,原始/取整工时,迟到,早退,扣款,工资,复核状态,计算明细", export["文件内容"])
        self.assertIn("取整后工时", export["文件内容"])
        self.assertIn("800906", export["文件内容"])

        data_after_confirm = self.make_jsonrpc_request("/garment/app/data")
        self.assertNotIn(wage.id, [row["id"] for row in data_after_confirm["wages"]])

    def test_attendance_manual_import_and_exception_repair_flow(self):
        self.authenticate("admin", "admin")

        imported = self.make_jsonrpc_request("/garment/app/attendance/import", {
            "rows": [{
                "name": "陈九",
                "employee_code": "800909",
                "morning_check_in": "20260704-8.30",
                "morning_check_out": "20260704-12.30",
                "evening_check_in": "20260704-13.30",
                "evening_check_out": "20260704-21.30",
                "pay_type": "hourly",
                "hourly_rate": 26,
                "rounding": "floor",
            }]
        })
        self.assertEqual(imported["已导入"], 1)
        self.assertTrue(self.env["garment.attendance.raw"].search([("employee_code", "=", "800909")]))

        employee = self.env["hr.employee"].create({"name": "异常员工", "barcode": "800910"})
        raw = self.env["garment.attendance.raw"].create({
            "employee_id": employee.id,
            "employee_name": "Bad Name",
            "employee_code": "800910",
            "work_date": "2026-07-04",
            "morning_check_in_raw": "8.30",
            "morning_check_out_raw": "",
            "evening_check_in_raw": "13.30",
            "evening_check_out_raw": "21.30",
            "pay_type": "hourly",
            "hourly_rate": 26,
            "rounding": "floor",
        })
        self.make_jsonrpc_request("/garment/app/attendance/validate")
        exception = self.env["garment.attendance.exception"].search([("raw_id", "=", raw.id)], limit=1)
        self.assertTrue(exception)

        repaired = self.make_jsonrpc_request("/garment/app/attendance/exception/update", {
            "exception_id": exception.id,
            "values": {
                "employee_code": "800910",
                "employee_name": "郑十",
                "morning_check_in_raw": "20260704-8.30",
                "morning_check_out_raw": "20260704-12.30",
                "evening_check_in_raw": "20260704-13.30",
                "evening_check_out_raw": "20260704-21.30",
            },
        })
        self.assertEqual(repaired["状态"], "已处理")
        self.assertFalse(self.env["garment.attendance.exception"].search([("raw_id", "=", raw.id), ("状态", "=", "待处理")]))

    def test_attendance_import_accepts_date_and_time_only_fields_and_exports_exceptions(self):
        self.authenticate("admin", "admin")

        imported = self.make_jsonrpc_request("/garment/app/attendance/import", {
            "rows": [{
                "work_date": "2026-07-04",
                "name": "周一",
                "employee_code": "801001",
                "morning_check_in": "08:28",
                "morning_check_out": "12:28",
                "evening_check_in": "13:29",
                "evening_check_out": "21:03",
                "hourly_rate": 30,
                "rounding": "floor",
            }]
        })
        self.assertEqual(imported["已导入"], 1)

        data = self.make_jsonrpc_request("/garment/app/data")
        row = [record for record in data["attendance"] if record["员工ID"] == "801001"][0]
        self.assertEqual(row["早班签到"], "08:28")
        self.assertEqual(row["早班签离"], "12:28")
        self.assertEqual(row["晚班签到"], "13:29")
        self.assertEqual(row["晚班签离"], "21:03")

        employee = self.env["hr.employee"].create({"name": "异常时间员工", "barcode": "801002"})
        self.env["garment.attendance.raw"].create({
            "employee_id": employee.id,
            "employee_name": "异常时间员工",
            "employee_code": "801002",
            "work_date": "2026-07-04",
            "morning_check_in_raw": "25:22",
            "morning_check_out_raw": "12:60",
            "evening_check_in_raw": "13:61",
            "evening_check_out_raw": "21:00",
            "pay_type": "hourly",
            "hourly_rate": 30,
            "rounding": "floor",
        })

        validation = self.make_jsonrpc_request("/garment/app/attendance/validate")
        self.assertGreaterEqual(validation["异常数量"], 1)
        export = self.make_jsonrpc_request("/garment/app/attendance/exceptions/export")
        self.assertIn("原始早班签到", export["文件内容"])
        self.assertIn("25:22", export["文件内容"])
        self.assertIn("时间格式错误", export["文件内容"])

    def test_employee_payroll_page_supports_update_delete_and_daily_wage_date(self):
        self.authenticate("admin", "admin")
        department = self.env["hr.department"].create({"name": "裁剪部"})
        employee = self.env["hr.employee"].create({
            "name": "员工甲",
            "barcode": "810001",
            "department_id": department.id,
        })
        self.env["garment.pay.rule"].create({
            "employee_id": employee.id,
            "employee_code": "810001",
            "pay_type": "fixed",
            "fixed_salary": 260,
            "default_rounding": "floor",
        })
        self.env["garment.daily.wage"].create({
            "employee_id": employee.id,
            "employee_code": "810001",
            "work_date": "2026-07-04",
            "pay_type": "fixed",
            "rounding": "floor",
            "total_wage": 260,
        })

        data = self.make_jsonrpc_request("/garment/app/data", {"work_date": "2026-07-04"})
        row = [item for item in data["employees"] if item["员工ID"] == "810001"][0]
        self.assertEqual(row["部门"], "裁剪部")
        self.assertEqual(row["工种"], "")
        self.assertNotIn("工资", row)

        updated = self.make_jsonrpc_request("/garment/app/employee/update", {
            "employee_id": employee.id,
            "values": {
                "employee_code": "810002",
                "name": "员工乙",
                "department": "缝制部",
                "job_title": "锁边工",
                "pay_type": "piece",
                "piece_rate": 2.5,
                "fixed_salary_period": "monthly",
                "status": "停用",
            },
        })
        employee.invalidate_recordset()
        self.assertEqual(updated["员工ID"], "810002")
        self.assertEqual(updated["姓名"], "员工乙")
        self.assertEqual(updated["部门"], "缝制部")
        self.assertEqual(updated["工种"], "锁边工")
        self.assertEqual(updated["状态"], "停用")
        self.assertEqual(updated["fixed_salary_period"], "monthly")
        self.assertFalse(employee.active)

        deleted = self.make_jsonrpc_request("/garment/app/employee/delete", {"employee_id": employee.id})
        employee.invalidate_recordset()
        self.assertEqual(deleted["已删除"], "810002")
        self.assertFalse(employee.active)

    def test_wage_summary_and_reject_flow_returns_wage_to_attendance_exception(self):
        self.authenticate("admin", "admin")
        employee = self.env["hr.employee"].create({"name": "复核员工", "barcode": "813001"})
        raw = self.env["garment.attendance.raw"].create({
            "employee_id": employee.id,
            "employee_name": "复核员工",
            "employee_code": "813001",
            "work_date": "2026-07-04",
            "morning_check_in_raw": "20260704-8.30",
            "morning_check_out_raw": "20260704-12.30",
            "evening_check_in_raw": "20260704-13.30",
            "evening_check_out_raw": "20260704-21.30",
            "pay_type": "hourly",
            "hourly_rate": 30,
            "rounding": "floor",
        })
        wage = self.env["garment.daily.wage"].create({
            "employee_id": employee.id,
            "employee_code": "813001",
            "work_date": "2026-07-04",
            "pay_type": "hourly",
            "rounding": "floor",
            "worked_hours": 12,
            "hourly_rate": 30,
            "total_wage": 360,
            "review_state": "draft",
        })

        data = self.make_jsonrpc_request("/garment/app/data", {"work_date": "2026-07-04", "wage_state": "draft"})
        self.assertEqual(data["wage_summary"]["待复核人数"], 1)
        self.assertIn("今日新增待复核", data["wage_summary"])
        self.assertIn("今日审核完成", data["wage_summary"])

        rejected = self.make_jsonrpc_request("/garment/app/wages/reject", {"wage_ids": [wage.id], "reason": "复核失败"})
        self.assertEqual(rejected["已打回"], 1)
        self.assertFalse(self.env["garment.daily.wage"].browse(wage.id).exists())
        exception = self.env["garment.attendance.exception"].search([("raw_id", "=", raw.id), ("exception_type", "=", "复核失败")], limit=1)
        self.assertTrue(exception)

    def test_employee_summary_returns_wage_totals_and_attendance_exceptions(self):
        self.authenticate("admin", "admin")
        employee = self.env["hr.employee"].create({"name": "汇总员工", "barcode": "813100"})
        raw = self.env["garment.attendance.raw"].create({
            "employee_id": employee.id,
            "employee_name": "汇总员工",
            "employee_code": "813100",
            "work_date": "2026-07-04",
            "morning_check_in_raw": "25:22",
            "morning_check_out_raw": "20260704-12.30",
            "evening_check_in_raw": "20260704-13.30",
            "evening_check_out_raw": "20260704-21.30",
            "pay_type": "hourly",
            "hourly_rate": 30,
            "rounding": "floor",
        })
        self.env["garment.daily.wage"].create([
            {
                "employee_id": employee.id,
                "employee_code": "813100",
                "work_date": "2026-07-03",
                "pay_type": "hourly",
                "rounding": "floor",
                "worked_hours": 10,
                "hourly_rate": 30,
                "total_wage": 300,
            },
            {
                "employee_id": employee.id,
                "employee_code": "813100",
                "work_date": "2026-07-04",
                "pay_type": "piece",
                "rounding": "floor",
                "piece_quantity": 100,
                "piece_rate": 2.5,
                "total_wage": 250,
            },
        ])
        self.env["garment.attendance.exception"].create({
            "raw_id": raw.id,
            "employee_code": "813100",
            "employee_name": "汇总员工",
            "work_date": "2026-07-04",
            "exception_type": "时间格式错误",
            "message": "早班签到错误",
        })

        result = self.make_jsonrpc_request("/garment/app/employee/summary", {
            "employee_code": "813100",
            "start_date": "2026-07-01",
            "end_date": "2026-07-31",
        })

        self.assertEqual(result["员工"]["员工ID"], "813100")
        self.assertEqual(result["汇总"]["总工时"], 10)
        self.assertEqual(result["汇总"]["总件数"], 100)
        self.assertEqual(result["汇总"]["出勤天数"], 2)
        self.assertEqual(result["汇总"]["异常考勤次数"], 1)
        self.assertEqual(result["汇总"]["总工资"], "¥550.00")

    def test_dated_employee_and_attendance_pages_track_status_and_replacement(self):
        self.authenticate("admin", "admin")
        employee = self.env["hr.employee"].create({"name": "替换员工", "barcode": "811001"})
        raw = self.env["garment.attendance.raw"].create({
            "employee_id": employee.id,
            "employee_name": "替换员工",
            "employee_code": "811001",
            "work_date": "2026-07-04",
            "morning_check_in_raw": "20260704-8.30",
            "morning_check_out_raw": "20260704-12.30",
            "evening_check_in_raw": "20260704-13.30",
            "evening_check_out_raw": "20260704-21.30",
            "pay_type": "hourly",
            "hourly_rate": 30,
            "rounding": "floor",
        })
        self.env["garment.daily.wage"].create({
            "employee_id": employee.id,
            "employee_code": "811001",
            "work_date": "2026-07-04",
            "pay_type": "hourly",
            "rounding": "floor",
            "total_wage": 360,
        })
        bad_employee = self.env["hr.employee"].create({"name": "异常员工", "barcode": "811002"})
        bad_raw = self.env["garment.attendance.raw"].create({
            "employee_id": bad_employee.id,
            "employee_name": "异常员工",
            "employee_code": "811002",
            "work_date": "2026-07-04",
            "morning_check_in_raw": "25:22",
            "morning_check_out_raw": "12:30",
            "evening_check_in_raw": "13:30",
            "evening_check_out_raw": "21:30",
            "pay_type": "hourly",
            "hourly_rate": 30,
            "rounding": "floor",
        })
        self.env["garment.attendance.exception"].create({
            "raw_id": bad_raw.id,
            "employee_code": "811002",
            "employee_name": "异常员工",
            "work_date": "2026-07-04",
            "exception_type": "时间格式错误",
            "message": "打卡时间错误",
        })

        may_data = self.make_jsonrpc_request("/garment/app/data", {"work_date": "2026-05-01"})
        self.assertFalse([row for row in may_data["attendance"] if row["员工ID"] == "811001"])

        july_data = self.make_jsonrpc_request("/garment/app/data", {"work_date": "2026-07-04"})
        attendance_by_code = {row["员工ID"]: row for row in july_data["attendance"]}
        self.assertEqual(attendance_by_code["811001"]["状态"], "已计算")
        self.assertEqual(attendance_by_code["811002"]["状态"], "异常")

        imported = self.make_jsonrpc_request("/garment/app/attendance/import", {
            "rows": [{
                "work_date": "2026-07-04",
                "name": "替换员工",
                "employee_code": "811001",
                "morning_check_in": "08:10",
                "morning_check_out": "12:20",
                "evening_check_in": "13:20",
                "evening_check_out": "21:10",
                "hourly_rate": 30,
                "rounding": "floor",
            }]
        })
        self.assertEqual(imported["已导入"], 1)
        self.assertFalse(self.env["garment.daily.wage"].search([("employee_code", "=", "811001"), ("work_date", "=", "2026-07-04")]))
        raw.invalidate_recordset()
        self.assertEqual(raw.morning_check_in_raw, "20260704-08.10")
        self.assertEqual(len(self.env["garment.attendance.raw"].search([("employee_code", "=", "811001"), ("work_date", "=", "2026-07-04")])), 1)

        replaced_data = self.make_jsonrpc_request("/garment/app/data", {"work_date": "2026-07-04"})
        replaced_row = [row for row in replaced_data["attendance"] if row["员工ID"] == "811001"][0]
        self.assertEqual(replaced_row["早班签到"], "08:10")
        self.assertEqual(replaced_row["状态"], "未处理")

    def test_employee_management_and_wage_range_payloads_are_separated(self):
        self.authenticate("admin", "admin")
        department = self.env["hr.department"].create({"name": "缝制部"})
        manager = self.env["hr.employee"].create({"name": "主管甲", "barcode": "812900"})
        employee = self.env["hr.employee"].create({
            "name": "工资查询员工",
            "barcode": "812001",
            "department_id": department.id,
            "job_title": "平车工",
            "parent_id": manager.id,
            "mobile_phone": "13800000000",
            "work_email": "worker@example.com",
        })
        draft = self.env["garment.daily.wage"].create({
            "employee_id": employee.id,
            "employee_code": "812001",
            "work_date": "2025-12-02",
            "pay_type": "hourly",
            "rounding": "floor",
            "worked_hours": 10,
            "hourly_rate": 30,
            "total_wage": 300,
        })
        confirmed = self.env["garment.daily.wage"].create({
            "employee_id": employee.id,
            "employee_code": "812001",
            "work_date": "2025-12-18",
            "pay_type": "hourly",
            "rounding": "floor",
            "worked_hours": 9,
            "hourly_rate": 30,
            "total_wage": 270,
            "review_state": "confirmed",
        })

        data = self.make_jsonrpc_request("/garment/app/data", {
            "start_date": "2025-12-01",
            "end_date": "2025-12-31",
            "wage_state": "all",
        })

        employee_row = [row for row in data["employees"] if row["员工ID"] == "812001"][0]
        self.assertEqual(employee_row["工种"], "平车工")
        self.assertNotIn("工资", employee_row)
        wage_rows = [row for row in data["wages"] if row["员工ID"] == "812001"]
        self.assertEqual(len(wage_rows), 1)
        self.assertEqual(wage_rows[0]["复核状态"], "部分复核")
        self.assertEqual(wage_rows[0]["原始工时"], 19)
        self.assertEqual(wage_rows[0]["出勤时长"], 19)
        self.assertEqual(wage_rows[0]["工资"], "¥570.00")
        self.assertEqual(wage_rows[0]["日期"], "2025-12-01 至 2025-12-31")
        self.assertEqual(data["wage_summary"]["待复核人数"], 1)
        self.assertIn("今日新增待复核", data["wage_summary"])
        self.assertIn("今日审核完成", data["wage_summary"])

        confirmed_only = self.make_jsonrpc_request("/garment/app/data", {
            "start_date": "2025-12-01",
            "end_date": "2025-12-31",
            "wage_state": "confirmed",
        })
        confirmed_ids = [wage_id for row in confirmed_only["wages"] for wage_id in row["wage_ids"]]
        self.assertIn(confirmed.id, confirmed_ids)
        self.assertNotIn(draft.id, confirmed_ids)

        export = self.make_jsonrpc_request("/garment/app/wages/export", {
            "start_date": "2025-12-01",
            "end_date": "2025-12-31",
            "wage_state": "confirmed",
        })
        self.assertIn("复核完成", export["文件内容"])
        self.assertIn("812001", export["文件内容"])

    def test_employee_detail_page_payload_and_save_validation(self):
        self.authenticate("admin", "admin")
        department = self.env["hr.department"].create({"name": "后整部"})
        manager = self.env["hr.employee"].create({"name": "后整主管", "barcode": "814900"})
        employee = self.env["hr.employee"].create({
            "name": "详情员工",
            "barcode": "814001",
            "department_id": department.id,
            "job_title": "锁眼工",
            "parent_id": manager.id,
            "mobile_phone": "13900000000",
            "work_email": "detail@example.com",
        })

        data = self.make_jsonrpc_request("/garment/app/data")
        detail = [row for row in data["employees"] if row["员工ID"] == "814001"][0]
        self.assertEqual(detail["直属领导"], "后整主管")
        self.assertEqual(detail["手机"], "13900000000")
        self.assertEqual(detail["邮箱"], "detail@example.com")
        self.assertEqual(detail["pay_type"], "hourly")
        self.assertIn("头像", detail)

        missing_required = self.make_jsonrpc_request("/garment/app/employee/create", {
            "values": {
                "employee_code": "814002",
                "name": "缺部门员工",
                "department": "",
                "status": "在职",
            }
        })
        self.assertEqual(missing_required["错误"], "员工ID、姓名、部门、状态不能为空")

        created = self.make_jsonrpc_request("/garment/app/employee/save", {
            "values": {
                "employee_code": "814002",
                "name": "新增详情员工",
                "department": "裁剪部",
                "status": "在职",
                "job_title": "裁床工",
                "mobile_phone": "13700000000",
                "work_email": "new@example.com",
                "pay_type": "piece",
                "hourly_rate": 31,
                "piece_rate": 2.6,
                "fixed_salary": 280,
                "private_address": "杭州市一号路",
                "entry_date": "2026-07-01",
                "grade": "A",
                "work_location": "一号厂房",
                "work_schedule": "早晚班",
            }
        })
        self.assertEqual(created["员工ID"], "814002")
        self.assertEqual(created["部门"], "裁剪部")
        self.assertEqual(created["手机"], "13700000000")
        self.assertEqual(created["pay_type"], "piece")
        self.assertEqual(created["件薪"], 2.6)
        self.assertEqual(created["地址"], "杭州市一号路")
        self.assertEqual(created["入职时间"], "2026-07-01")
        self.assertEqual(created["等级"], "A")
        self.assertEqual(created["工作地点"], "一号厂房")
        self.assertEqual(created["工作时间"], "早晚班")

        updated = self.make_jsonrpc_request("/garment/app/employee/save", {
            "employee_id": employee.id,
            "values": {
                "employee_code": "814001",
                "name": "详情员工改",
                "department": "后整部",
                "status": "停用",
                "job_title": "组检",
                "mobile_phone": "13600000000",
            }
        })
        self.assertEqual(updated["姓名"], "详情员工改")
        self.assertEqual(updated["状态"], "停用")
        self.assertEqual(updated["工种"], "组检")

    def test_employee_pay_rule_and_attendance_rule_drive_wage_calculation(self):
        self.authenticate("admin", "admin")

        employee = self.make_jsonrpc_request("/garment/app/employee/save", {
            "values": {
                "employee_code": "815001",
                "name": "规则工资员工",
                "department": "缝制部",
                "status": "在职",
                "pay_type": "hourly",
                "hourly_rate": 40,
                "piece_rate": 3.5,
                "fixed_salary": 300,
            }
        })
        self.assertEqual(employee["时薪"], 40.0)
        self.assertEqual(employee["工资类型"], "计时")

        rule = self.make_jsonrpc_request("/garment/app/attendance/rule/save", {
            "values": {
                "morning_start": "08:30",
                "morning_end": "12:30",
                "evening_start": "13:30",
                "evening_end": "21:30",
                "default_rounding": "floor",
                "deduction_per_late": 5,
                "deduction_per_early_leave": 7,
            }
        })
        self.assertEqual(rule["取整规则"], "向下取整")
        data = self.make_jsonrpc_request("/garment/app/data")
        self.assertEqual(data["attendance_rule"]["morning_start"], "08:30")

        imported = self.make_jsonrpc_request("/garment/app/attendance/import", {
            "rows": [{
                "work_date": "2026-07-04",
                "name": "规则工资员工",
                "employee_code": "815001",
                "morning_check_in": "08:45",
                "morning_check_out": "12:30",
                "evening_check_in": "13:30",
                "evening_check_out": "21:20",
            }]
        })
        self.assertEqual(imported["已导入"], 1)
        raw = self.env["garment.attendance.raw"].search([("employee_code", "=", "815001"), ("work_date", "=", "2026-07-04")], limit=1)
        self.assertEqual(raw.hourly_rate, 40.0)

        calculation = self.make_jsonrpc_request("/garment/app/wages/calculate", {"raw_ids": [raw.id]})
        self.assertEqual(calculation["已计算"], 1)
        wage = self.env["garment.daily.wage"].search([("employee_code", "=", "815001"), ("work_date", "=", "2026-07-04")], limit=1)
        self.assertEqual(wage.rounding, "floor")
        self.assertEqual(wage.late_count, 1)
        self.assertEqual(wage.early_leave_count, 1)
        self.assertEqual(wage.deduction_amount, 12.0)
        self.assertEqual(wage.total_wage, 428.0)

    def test_attendance_status_uses_any_wage_and_selected_delete_clears_workflow_data(self):
        self.authenticate("admin", "admin")
        employee = self.env["hr.employee"].create({"name": "删除闭环员工", "barcode": "813001"})
        raw = self.env["garment.attendance.raw"].create({
            "employee_id": employee.id,
            "employee_name": "删除闭环员工",
            "employee_code": "813001",
            "work_date": "2026-06-10",
            "morning_check_in_raw": "08:30",
            "morning_check_out_raw": "12:30",
            "evening_check_in_raw": "13:30",
            "evening_check_out_raw": "21:30",
            "pay_type": "hourly",
            "hourly_rate": 30,
            "rounding": "floor",
        })
        wage = self.env["garment.daily.wage"].create({
            "employee_id": employee.id,
            "employee_code": "813001",
            "work_date": "2026-06-10",
            "pay_type": "hourly",
            "rounding": "floor",
            "worked_hours": 11,
            "hourly_rate": 30,
            "total_wage": 330,
            "review_state": "confirmed",
        })
        exception = self.env["garment.attendance.exception"].create({
            "raw_id": raw.id,
            "employee_code": "813001",
            "employee_name": "删除闭环员工",
            "work_date": "2026-06-10",
            "exception_type": "测试异常",
            "message": "用于验证删除闭环",
        })

        data = self.make_jsonrpc_request("/garment/app/data", {
            "work_date": "2026-06-10",
            "wage_state": "draft",
        })
        row = [item for item in data["attendance"] if item["员工ID"] == "813001"][0]
        self.assertEqual(row["状态"], "异常")

        exception.write({"状态": "已处理"})
        data_after_exception = self.make_jsonrpc_request("/garment/app/data", {
            "work_date": "2026-06-10",
            "wage_state": "draft",
        })
        row_after_exception = [item for item in data_after_exception["attendance"] if item["员工ID"] == "813001"][0]
        self.assertEqual(row_after_exception["状态"], "已计算")

        deleted = self.make_jsonrpc_request("/garment/app/attendance/delete", {"raw_ids": [raw.id]})
        self.assertEqual(deleted["已删除"], 1)
        self.assertFalse(raw.exists())
        self.assertFalse(wage.exists())
        self.assertFalse(exception.exists())

    def test_inventory_movement_updates_stock_and_low_stock_status(self):
        self.authenticate("admin", "admin")
        item = self.env["garment.inventory.item"].create({
            "sku": "SKU-LOW",
            "name": "低库存成品",
            "category": "成品",
            "warehouse": "成品仓",
            "quantity": 8,
            "unit_cost": 2,
            "low_threshold": 10,
            "status": "normal",
        })

        result = self.make_jsonrpc_request("/garment/app/inventory/move", {
            "item_id": item.id,
            "move_type": "out",
            "quantity": 3,
            "reference": "领料测试",
        })

        item.invalidate_recordset()
        self.assertEqual(result["库存"], 5)
        self.assertEqual(item.status, "low")
        self.assertTrue(self.env["garment.inventory.move"].search([("item_id", "=", item.id)]))

        data = self.make_jsonrpc_request("/garment/app/data")
        move = data["inventory"]["moves"][0]
        self.assertIn("id", move)
        self.assertEqual(move["SKU"], "SKU-LOW")

    def test_inventory_item_create_and_default_low_stock_threshold(self):
        self.authenticate("admin", "admin")

        created = self.make_jsonrpc_request("/garment/app/inventory/item/create", {
            "sku": "SKU-NEW",
            "name": "新增成品",
            "category": "成品",
            "warehouse": "主仓",
            "quantity": 20,
            "unit_cost": 12.5,
        })

        item = self.env["garment.inventory.item"].search([("sku", "=", "SKU-NEW")], limit=1)
        self.assertTrue(item)
        self.assertEqual(created["SKU"], "SKU-NEW")
        self.assertEqual(item.low_threshold, 10)
        self.assertEqual(item.status, "normal")

        result = self.make_jsonrpc_request("/garment/app/inventory/move", {
            "item_id": item.id,
            "move_type": "out",
            "quantity": 15,
            "reference": "领料到低库存",
        })

        item.invalidate_recordset()
        self.assertEqual(result["库存"], 5)
        self.assertEqual(result["库存状态"], "库存偏低")
        self.assertEqual(item.status, "low")

        restored = self.make_jsonrpc_request("/garment/app/inventory/move", {
            "item_id": item.id,
            "move_type": "in",
            "quantity": 10,
            "reference": "补货恢复库存",
        })

        item.invalidate_recordset()
        self.assertEqual(restored["库存"], 15)
        self.assertEqual(restored["库存状态"], "正常")
        self.assertEqual(item.status, "normal")

    def test_inventory_item_update_and_delete_from_app(self):
        self.authenticate("admin", "admin")
        item = self.env["garment.inventory.item"].create({
            "sku": "SKU-EDIT",
            "name": "待修改产品",
            "category": "半成品",
            "warehouse": "成品仓",
            "quantity": 12,
            "unit_cost": 3,
            "low_threshold": 10,
            "status": "normal",
        })

        updated = self.make_jsonrpc_request("/garment/app/inventory/item/update", {
            "item_id": item.id,
            "values": {
                "sku": "SKU-EDIT-OK",
                "name": "已修改产品",
                "category": "残次品",
                "warehouse": "主仓",
                "quantity": 5,
                "unit_cost": 4.5,
                "low_threshold": 8,
            },
        })

        item.invalidate_recordset()
        self.assertEqual(updated["SKU"], "SKU-EDIT-OK")
        self.assertEqual(updated["库存状态"], "库存偏低")
        self.assertEqual(item.name, "已修改产品")
        self.assertEqual(item.status, "low")

        deleted = self.make_jsonrpc_request("/garment/app/inventory/item/delete", {"item_id": item.id})

        item.invalidate_recordset()
        self.assertEqual(deleted["已删除"], "SKU-EDIT-OK")
        self.assertFalse(item.active)
        data = self.make_jsonrpc_request("/garment/app/data")
        self.assertNotIn("SKU-EDIT-OK", [row["SKU"] for row in data["inventory"]["items"]])

    def test_product_inventory_and_sales_return_documents_are_separated_from_purchase_stock(self):
        self.authenticate("admin", "admin")

        warehouse = self.make_jsonrpc_request("/garment/app/warehouse/save", {
            "values": {
                "code": "TESTCK",
                "name": "测试仓库",
                "contact_name": "仓管甲",
                "contact_phone": "13800000000",
                "is_default": True,
            }
        })
        self.assertEqual(warehouse["编号"], "TESTCK")
        self.assertTrue(warehouse["默认仓库"])

        created = self.make_jsonrpc_request("/garment/app/inventory/item/create", {
            "sku": "SKU-DOC",
            "name": "进退货测试商品",
            "category": "成品",
            "warehouse": "测试仓库",
            "quantity": 10,
            "unit_cost": 20,
        })
        item = self.env["garment.inventory.item"].search([("sku", "=", "SKU-DOC")], limit=1)
        self.assertEqual(created["分类"], "成品")
        self.assertEqual(created["仓库"], "测试仓库")

        purchase = self.make_jsonrpc_request("/garment/app/stock/document/save", {
            "values": {
                "document_type": "sale_out",
                "business_date": "2026-07-04",
                "document_no": "CK-TEST-001",
                "related_order_no": "ORDER-001",
                "customer_name": "客户A",
                "item_id": item.id,
                "warehouse_id": warehouse["id"],
                "quantity": 5,
                "unit_price": 20,
                "discount_amount": 10,
                "paid_amount": 70,
                "payment_method": "cash",
                "need_invoice": True,
            }
        })
        item.invalidate_recordset()
        self.assertEqual(purchase["单据类型"], "出货")
        self.assertEqual(purchase["应付金额"], "¥90.00")
        self.assertEqual(purchase["本单欠款"], "¥20.00")
        self.assertEqual(item.quantity, 5)

        returned = self.make_jsonrpc_request("/garment/app/stock/document/save", {
            "values": {
                "document_type": "sale_return",
                "business_date": "2026-07-04",
                "document_no": "XT-TEST-001",
                "customer_name": "客户A",
                "item_id": item.id,
                "warehouse_id": warehouse["id"],
                "quantity": 3,
                "unit_price": 20,
                "paid_amount": 0,
                "payment_method": "credit",
            }
        })
        item.invalidate_recordset()
        self.assertEqual(returned["单据类型"], "退货")
        self.assertEqual(item.quantity, 8)

        data = self.make_jsonrpc_request("/garment/app/data")
        self.assertEqual(data["inventory"]["categories"], ["成品", "半成品", "残次品"])
        self.assertIn("测试仓库", [row["名称"] for row in data["inventory"]["warehouses"]])
        self.assertIn("CK-TEST-001", [row["单据编号"] for row in data["inventory"]["documents"]])
        self.assertNotIn("M-1001", [row["SKU"] for row in data["inventory"]["items"]])

    def test_product_stock_document_update_and_delete_rebalance_inventory(self):
        self.authenticate("admin", "admin")

        warehouse = self.env["garment.warehouse.location"].search([("name", "=", "成品仓")], limit=1)
        item = self.env["garment.inventory.item"].create({
            "sku": "SKU-SALE-EDIT",
            "name": "出退货编辑产品",
            "category": "成品",
            "warehouse": warehouse.name,
            "quantity": 20,
            "unit_cost": 15,
            "status": "normal",
        })
        document = self.make_jsonrpc_request("/garment/app/stock/document/save", {
            "values": {
                "document_type": "sale_out",
                "business_date": "2026-07-04",
                "document_no": "CK-EDIT-001",
                "customer_name": "客户编辑",
                "item_id": item.id,
                "warehouse_id": warehouse.id,
                "quantity": 5,
                "unit_price": 15,
                "paid_amount": 75,
            }
        })
        item.invalidate_recordset()
        self.assertEqual(item.quantity, 15)

        updated = self.make_jsonrpc_request("/garment/app/stock/document/save", {
            "document_id": document["id"],
            "values": {
                "document_type": "sale_out",
                "business_date": "2026-07-04",
                "document_no": "CK-EDIT-OK",
                "customer_name": "客户已编辑",
                "item_id": item.id,
                "warehouse_id": warehouse.id,
                "quantity": 8,
                "unit_price": 15,
                "paid_amount": 120,
            }
        })
        item.invalidate_recordset()
        self.assertEqual(updated["单据编号"], "CK-EDIT-OK")
        self.assertEqual(item.quantity, 12)

        deleted = self.make_jsonrpc_request("/garment/app/stock/document/delete", {"document_id": document["id"]})
        item.invalidate_recordset()
        self.assertEqual(deleted["已删除"], "CK-EDIT-OK")
        self.assertEqual(item.quantity, 20)

    def test_warehouse_location_can_be_updated_from_app(self):
        self.authenticate("admin", "admin")

        warehouse = self.make_jsonrpc_request("/garment/app/warehouse/save", {
            "values": {
                "code": "EDITCK",
                "name": "待编辑仓库",
                "contact_name": "旧联系人",
                "contact_phone": "10086",
            }
        })

        updated = self.make_jsonrpc_request("/garment/app/warehouse/save", {
            "warehouse_id": warehouse["id"],
            "values": {
                "code": "EDITOK",
                "name": "已编辑仓库",
                "contact_name": "新联系人",
                "contact_phone": "13812345678",
                "address": "东莞一号仓",
                "email": "warehouse@example.com",
                "zip_code": "523000",
                "note": "编辑保存测试",
                "is_default": False,
            }
        })

        self.assertEqual(updated["编号"], "EDITOK")
        self.assertEqual(updated["名称"], "已编辑仓库")
        self.assertEqual(updated["联系人"], "新联系人")
        self.assertEqual(updated["联系电话"], "13812345678")
        data = self.make_jsonrpc_request("/garment/app/data")
        self.assertIn("EDITOK", [row["编号"] for row in data["inventory"]["warehouses"]])
        self.assertNotIn("EDITCK", [row["编号"] for row in data["inventory"]["warehouses"]])

    def test_settings_config_options_and_warehouse_usage_are_managed_from_app(self):
        self.authenticate("admin", "admin")

        department = self.make_jsonrpc_request("/garment/app/config/save", {
            "values": {"config_type": "department", "name": "打样部", "sequence": 20}
        })
        job = self.make_jsonrpc_request("/garment/app/config/save", {
            "values": {"config_type": "job_type", "name": "测试锁边", "sequence": 21}
        })
        product_category = self.make_jsonrpc_request("/garment/app/config/save", {
            "values": {"config_type": "product_category", "name": "测试样衣", "sequence": 22}
        })
        purchase_category = self.make_jsonrpc_request("/garment/app/config/save", {
            "values": {"config_type": "purchase_category", "name": "测试包装材料", "sequence": 23}
        })
        product_warehouse = self.make_jsonrpc_request("/garment/app/warehouse/save", {
            "values": {
                "code": "PRODONLY",
                "name": "只放产品",
                "usage": "product",
                "active": True,
            }
        })
        purchase_warehouse = self.make_jsonrpc_request("/garment/app/warehouse/save", {
            "values": {
                "code": "PURONLY",
                "name": "只放采购",
                "usage": "purchase",
                "active": True,
            }
        })

        data = self.make_jsonrpc_request("/garment/app/data")

        self.assertIn("打样部", [row["名称"] for row in data["settings"]["departments"]])
        self.assertIn("测试锁边", [row["名称"] for row in data["settings"]["job_types"]])
        self.assertIn("测试样衣", data["inventory"]["categories"])
        self.assertIn("测试包装材料", data["purchase_inventory"]["categories"])
        self.assertIn("只放产品", [row["名称"] for row in data["inventory"]["warehouses"]])
        self.assertNotIn("只放产品", [row["名称"] for row in data["purchase_inventory"]["warehouses"]])
        self.assertIn("只放采购", [row["名称"] for row in data["purchase_inventory"]["warehouses"]])
        self.assertNotIn("只放采购", [row["名称"] for row in data["inventory"]["warehouses"]])
        self.assertIn("权限管理", [row["名称"] for row in data["settings"]["permissions"]])

        updated_warehouse = self.make_jsonrpc_request("/garment/app/warehouse/save", {
            "warehouse_id": product_warehouse["id"],
            "values": {
                "code": "PRODONLY",
                "name": "只放产品",
                "usage": "product",
                "active": False,
            }
        })
        self.assertEqual(updated_warehouse["状态"], "停用")
        disabled_data = self.make_jsonrpc_request("/garment/app/data")
        self.assertNotIn("只放产品", [row["名称"] for row in disabled_data["inventory"]["warehouses"]])

        deleted = self.make_jsonrpc_request("/garment/app/config/delete", {"config_id": product_category["id"]})
        self.assertEqual(deleted["已删除"], "测试样衣")
        self.assertTrue(department["id"])
        self.assertTrue(job["id"])
        self.assertTrue(purchase_category["id"])
        self.assertTrue(purchase_warehouse["id"])

    def test_permission_payload_and_write_guards_use_odoo_groups(self):
        readonly_user = self.env["res.users"].create({
            "name": "只读账号",
            "login": "readonly_garment",
            "password": "readonly_garment",
            "group_ids": [(6, 0, [
                self.env.ref("base.group_user").id,
                self.env.ref("garment_attendance_pay.group_garment_readonly").id,
            ])],
        })
        self.authenticate(readonly_user.login, "readonly_garment")

        data = self.make_jsonrpc_request("/garment/app/data")
        self.assertTrue(data["session"]["已登录"])
        self.assertEqual(data["session"]["用户"], "只读账号")
        self.assertFalse(data["permissions"]["can_manage_settings"])
        self.assertFalse(data["permissions"]["can_manage_warehouse"])
        self.assertIn("首页", data["navigation"])
        self.assertNotIn("系统设置", data["navigation"])

        denied_config = self.make_jsonrpc_request("/garment/app/config/save", {
            "values": {"config_type": "department", "name": "非法部门"}
        })
        denied_warehouse = self.make_jsonrpc_request("/garment/app/warehouse/save", {
            "values": {"code": "NOAUTH", "name": "无权限仓"}
        })
        self.assertEqual(denied_config["错误"], "没有权限操作系统设置")
        self.assertEqual(denied_warehouse["错误"], "没有权限操作仓库")

        self.authenticate("admin", "admin")
        admin_data = self.make_jsonrpc_request("/garment/app/data")
        self.assertTrue(admin_data["permissions"]["can_manage_settings"])
        self.assertTrue(admin_data["permissions"]["can_manage_warehouse"])
        self.assertIn("系统设置", admin_data["navigation"])

    def test_manager_can_maintain_business_accounts_without_granting_settings_access(self):
        self.authenticate("admin", "admin")

        created = self.make_jsonrpc_request("/garment/app/account/save", {
            "values": {
                "name": "财务账号",
                "login": "finance_role_user",
                "password": "finance_role_user",
                "role": "payroll",
                "active": True,
            }
        })
        self.assertEqual(created["角色"], "财务")
        self.assertEqual(created["登录名"], "finance_role_user")

        self.authenticate("finance_role_user", "finance_role_user")
        data = self.make_jsonrpc_request("/garment/app/data")
        self.assertTrue(data["permissions"]["can_manage_payroll"])
        self.assertFalse(data["permissions"]["can_manage_settings"])
        self.assertIn("工资", data["navigation"])
        self.assertNotIn("系统设置", data["navigation"])
        self.assertNotIn("accounts", data["settings"])

        denied = self.make_jsonrpc_request("/garment/app/account/save", {
            "values": {
                "name": "非法仓管",
                "login": "illegal_warehouse_user",
                "password": "illegal_warehouse_user",
                "role": "warehouse",
            }
        })
        self.assertEqual(denied["错误"], "没有权限操作账号")

    def test_purchase_inventory_has_own_items_and_purchase_return_flow(self):
        self.authenticate("admin", "admin")

        warehouse = self.env["garment.warehouse.location"].search([("name", "=", "默认仓库")], limit=1)
        created = self.make_jsonrpc_request("/garment/app/purchase/item/create", {
            "sku": "P-MAIN-001",
            "name": "采购主料测试",
            "category": "主料",
            "warehouse": warehouse.name,
            "quantity": 12,
            "unit_cost": 9,
        })
        self.assertEqual(created["分类"], "主料")
        item = self.env["garment.purchase.item"].search([("sku", "=", "P-MAIN-001")], limit=1)

        purchase = self.make_jsonrpc_request("/garment/app/purchase/document/save", {
            "values": {
                "document_type": "purchase_in",
                "business_date": "2026-07-04",
                "document_no": "JH-PUR-001",
                "related_order_no": "PO-001",
                "supplier_name": "供应商B",
                "item_id": item.id,
                "warehouse_id": warehouse.id,
                "product_kind": "main_material",
                "quantity": 8,
                "unit_price": 9,
                "discount_amount": 2,
                "paid_amount": 50,
                "payment_method": "bank",
                "need_invoice": True,
            }
        })
        item.invalidate_recordset()
        self.assertEqual(purchase["单据类型"], "进货")
        self.assertEqual(purchase["应付金额"], "¥70.00")
        self.assertEqual(purchase["本单欠款"], "¥20.00")
        self.assertEqual(item.quantity, 20)

        returned = self.make_jsonrpc_request("/garment/app/purchase/document/save", {
            "values": {
                "document_type": "purchase_return",
                "business_date": "2026-07-04",
                "document_no": "TH-PUR-001",
                "supplier_name": "供应商B",
                "item_id": item.id,
                "warehouse_id": warehouse.id,
                "product_kind": "main_material",
                "quantity": 5,
                "unit_price": 9,
                "paid_amount": 0,
                "payment_method": "credit",
            }
        })
        item.invalidate_recordset()
        self.assertEqual(returned["单据类型"], "退货")
        self.assertEqual(item.quantity, 15)

        data = self.make_jsonrpc_request("/garment/app/data")
        self.assertEqual(data["purchase_inventory"]["categories"], ["主料", "辅料", "面料", "采购"])
        self.assertIn("P-MAIN-001", [row["SKU"] for row in data["purchase_inventory"]["items"]])
        self.assertIn("JH-PUR-001", [row["单据编号"] for row in data["purchase_inventory"]["documents"]])
        self.assertNotIn("P-MAIN-001", [row["SKU"] for row in data["inventory"]["items"]])

    def test_purchase_document_update_and_delete_rebalance_purchase_inventory(self):
        self.authenticate("admin", "admin")

        warehouse = self.env["garment.warehouse.location"].search([("name", "=", "默认仓库")], limit=1)
        item = self.env["garment.purchase.item"].create({
            "sku": "P-EDIT-001",
            "name": "进货编辑商品",
            "category": "辅料",
            "warehouse": warehouse.name,
            "quantity": 10,
            "unit_cost": 3,
            "status": "normal",
        })
        document = self.make_jsonrpc_request("/garment/app/purchase/document/save", {
            "values": {
                "document_type": "purchase_in",
                "business_date": "2026-07-04",
                "document_no": "JH-EDIT-001",
                "supplier_name": "供应商编辑",
                "item_id": item.id,
                "warehouse_id": warehouse.id,
                "product_kind": "accessory",
                "quantity": 6,
                "unit_price": 3,
                "paid_amount": 18,
            }
        })
        item.invalidate_recordset()
        self.assertEqual(item.quantity, 16)

        updated = self.make_jsonrpc_request("/garment/app/purchase/document/save", {
            "document_id": document["id"],
            "values": {
                "document_type": "purchase_in",
                "business_date": "2026-07-04",
                "document_no": "JH-EDIT-OK",
                "supplier_name": "供应商已编辑",
                "item_id": item.id,
                "warehouse_id": warehouse.id,
                "product_kind": "accessory",
                "quantity": 9,
                "unit_price": 3,
                "paid_amount": 27,
            }
        })
        item.invalidate_recordset()
        self.assertEqual(updated["单据编号"], "JH-EDIT-OK")
        self.assertEqual(item.quantity, 19)

        deleted = self.make_jsonrpc_request("/garment/app/purchase/document/delete", {"document_id": document["id"]})
        item.invalidate_recordset()
        self.assertEqual(deleted["已删除"], "JH-EDIT-OK")
        self.assertEqual(item.quantity, 10)

    def test_security_groups_are_defined_for_real_erp_roles(self):
        for xmlid in [
            "garment_attendance_pay.group_garment_manager",
            "garment_attendance_pay.group_garment_payroll",
            "garment_attendance_pay.group_garment_attendance",
            "garment_attendance_pay.group_garment_warehouse",
            "garment_attendance_pay.group_garment_readonly",
        ]:
            self.assertTrue(self.env.ref(xmlid), "%s should exist" % xmlid)

    def test_jsonrpc_upload_endpoint_creates_wage(self):
        self.authenticate("admin", "admin")

        result = self.make_jsonrpc_request("/garment/api/attendance/upload", {
            "records": [{
                "name": "李四",
                "employee_code": "800902",
                "morning_check_in": "20260701-8.30",
                "morning_check_out": "20260701-12.30",
                "evening_check_in": "20260701-13.30",
                "evening_check_out": "20260701-21.30",
                "pay_type": "hourly",
                "hourly_rate": 30,
                "rounding": "floor",
            }],
            "rule": {
                "name": "API 默认服装厂考勤规则",
                "morning_start": "08:30",
                "morning_end": "12:30",
                "evening_start": "13:30",
                "evening_end": "21:30",
            },
        })

        self.assertEqual(result["count"], 1)
        self.assertEqual(result["wages"][0]["employee_code"], "800902")
        self.assertEqual(result["wages"][0]["total_wage"], 360.0)

        wage = self.env["garment.daily.wage"].search([
            ("employee_code", "=", "800902"),
            ("work_date", "=", "2026-07-01"),
        ])
        self.assertEqual(len(wage), 1)
