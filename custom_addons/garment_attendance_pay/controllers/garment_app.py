import re
from datetime import datetime

from odoo import http
from odoo.http import request


PAY_TYPE_LABELS = {
    "hourly": "计时",
    "piece": "计件",
    "fixed": "固定工资",
}

ROUNDING_LABELS = {
    "none": "不取整",
    "floor": "向下取整",
    "ceil": "向上取整",
}

INVENTORY_STATUS_LABELS = {
    "normal": "正常",
    "low": "库存偏低",
    "blocked": "锁定",
}

INVENTORY_CATEGORY_OPTIONS = ["成品", "半成品", "残次品"]
PURCHASE_CATEGORY_OPTIONS = ["主料", "辅料", "面料", "采购"]
DEPARTMENT_OPTIONS = ["裁剪部", "缝制部", "后整部", "仓储部", "财务部", "管理部"]
JOB_TYPE_OPTIONS = ["裁剪", "车缝", "锁边", "后整", "仓管", "财务", "管理"]
INVENTORY_CATEGORY_ALIASES = {
    "成衣": "成品",
}

STOCK_DOCUMENT_TYPE_LABELS = {
    "sale_out": "出货",
    "sale_return": "退货",
}

PURCHASE_DOCUMENT_TYPE_LABELS = {
    "purchase_in": "进货",
    "purchase_return": "退货",
}

PAYMENT_METHOD_LABELS = {
    "cash": "现金",
    "bank": "银行转账",
    "wechat": "微信",
    "alipay": "支付宝",
    "credit": "欠款",
}

PRODUCT_KIND_LABELS = {
    "order": "订单",
    "main_material": "主料",
    "accessory": "辅料",
    "fabric": "面料",
    "purchase": "采购",
}

BUSINESS_ACCOUNT_ROLES = {
    "attendance": ("考勤", "garment_attendance_pay.group_garment_attendance"),
    "payroll": ("财务", "garment_attendance_pay.group_garment_payroll"),
    "warehouse": ("仓管", "garment_attendance_pay.group_garment_warehouse"),
}

TIME_ONLY_RE = re.compile(r"^\d{1,2}:\d{2}$")
LEGACY_TIME_RE = re.compile(r"^\d{8}-(\d{1,2})\.(\d{1,2})$")


class GarmentAppController(http.Controller):
    @http.route(["/garment/app", "/zh_CN/garment/app"], type="http", auth="user")
    def garment_app(self, **kwargs):
        response = request.render("garment_attendance_pay.garment_app")
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        return response

    @http.route("/garment/app/data", type="jsonrpc", auth="user", methods=["POST"])
    def garment_app_data(self, work_date=None, start_date=None, end_date=None, selected_dates=None, wage_state="draft"):
        env = request.env
        self._ensure_config_options()
        start_date, end_date = self._date_range(work_date, start_date, end_date)
        raw_domain = self._date_domain("work_date", start_date, end_date, selected_dates)
        raw_records = env["garment.attendance.raw"].sudo().search(raw_domain, limit=200, order="work_date desc, id desc")
        wage_domain = self._wage_domain(start_date, end_date, wage_state, selected_dates)
        wages = env["garment.daily.wage"].sudo().search(wage_domain, limit=300, order="work_date desc, id desc")
        employee_status_domain = []
        employees = env["hr.employee"].sudo().with_context(active_test=False).search(employee_status_domain, limit=300, order="barcode desc, id desc")
        employees = employees.filtered(lambda employee: self._is_clean_business_text(employee.name))
        raw_records = raw_records.filtered(lambda raw: self._is_clean_business_text(raw.employee_name))
        wages = wages.filtered(lambda wage: self._is_clean_business_text(wage.employee_id.name))
        inventory_categories = self._config_option_names("product_category")
        purchase_categories = self._config_option_names("purchase_category")
        all_inventory_items = env["garment.inventory.item"].sudo().search([("active", "=", True), ("category", "in", inventory_categories + list(INVENTORY_CATEGORY_ALIASES))], order="sku")
        inventory_items = all_inventory_items[:40]
        purchase_all_items = env["garment.purchase.item"].sudo().search([("active", "=", True)], order="sku")
        purchase_items = purchase_all_items[:80]
        all_warehouses = env["garment.warehouse.location"].sudo().with_context(active_test=False).search([], order="is_default desc, code")
        product_warehouses = all_warehouses.filtered(lambda warehouse: warehouse.active and warehouse.usage in ("both", "product"))
        purchase_warehouses = all_warehouses.filtered(lambda warehouse: warehouse.active and warehouse.usage in ("both", "purchase"))
        stock_documents = env["garment.stock.document"].sudo().search([], limit=80, order="business_date desc, id desc")
        purchase_documents = env["garment.purchase.document"].sudo().search([], limit=80, order="business_date desc, id desc")
        exception_domain = [("状态", "=", "待处理")]
        exception_domain += self._date_domain("work_date", start_date, end_date, selected_dates)
        exceptions = env["garment.attendance.exception"].sudo().search(exception_domain, limit=200)
        summary_wages = env["garment.daily.wage"].sudo().search(
            self._date_domain("work_date", start_date, end_date, selected_dates),
            limit=1000,
            order="work_date desc, id desc",
        )
        summary_wages = summary_wages.filtered(lambda wage: self._is_clean_business_text(wage.employee_id.name))
        low_stock_count = len(all_inventory_items.filtered(lambda item: item.status == "low"))
        today = request.env["garment.daily.wage"]._fields["work_date"].today()
        today_wages = env["garment.daily.wage"].sudo().search([("work_date", "=", today)], limit=300, order="employee_code")
        today_wages = today_wages.filtered(lambda wage: self._is_clean_business_text(wage.employee_id.name))
        active_employee_count = len(employees.filtered(lambda employee: employee.active))
        attendance_rule = self._get_default_attendance_rule()

        permissions = self._permission_payloads()
        session_payload = self._session_payload()
        settings_payload = {}
        if permissions.get("can_manage_settings"):
            settings_payload = {
                "permissions": permissions.get("roles", []),
                "accounts": self._business_account_payloads(),
                "departments": [self._config_payload(option) for option in self._config_options("department")],
                "job_types": [self._config_payload(option) for option in self._config_options("job_type")],
                "product_categories": [self._config_payload(option) for option in self._config_options("product_category")],
                "purchase_categories": [self._config_payload(option) for option in self._config_options("purchase_category")],
            }
        return {
            "title": "服装生产管理",
            "navigation": self._navigation_payload(permissions),
            "session": session_payload,
            "permissions": permissions,
            "cards": {
                "在职员工数": active_employee_count,
                "异常考勤人数": len(set(exceptions.mapped("employee_code"))),
                "低库存SKU": low_stock_count,
                "计件产量": sum(wage.piece_quantity for wage in today_wages),
                "待复核工资": len(wages.filtered(lambda wage: wage.review_state == "draft")),
            },
            "employees": [self._employee_payload(employee) for employee in employees],
            "attendance": [self._attendance_payload(raw, wages, exceptions) for raw in raw_records],
            "dashboard_wages": self._wage_group_payloads(today_wages, today.isoformat(), today.isoformat(), [today.isoformat()]),
            "finance_summary": self._finance_summary_payload(all_inventory_items),
            "inventory_analysis": self._inventory_analysis_payload(all_inventory_items, today),
            "wages": self._wage_group_payloads(wages, start_date, end_date, selected_dates),
            "attendance_rule": self._attendance_rule_payload(attendance_rule),
            "wage_summary": {
                "待复核人数": len(set(summary_wages.filtered(lambda wage: wage.review_state == "draft").mapped("employee_code"))),
                "今日新增待复核": len(set(summary_wages.filtered(lambda wage: wage.review_state == "draft" and wage.create_date and wage.create_date.date() == today).mapped("employee_code"))),
                "今日审核完成": len(set(summary_wages.filtered(lambda wage: wage.review_state == "confirmed" and wage.write_date and wage.write_date.date() == today).mapped("employee_code"))),
            },
            "exceptions": [self._exception_payload(exception) for exception in exceptions],
            "inventory": {
                "items": [self._inventory_payload(item) for item in inventory_items],
                "moves": [self._inventory_move_payload(move) for move in env["garment.inventory.move"].sudo().search([], limit=30)],
                "warehouses": [self._warehouse_payload(warehouse) for warehouse in product_warehouses],
                "all_warehouses": [self._warehouse_payload(warehouse) for warehouse in all_warehouses],
                "documents": [self._stock_document_payload(document) for document in stock_documents],
                "categories": inventory_categories,
            },
            "purchase_inventory": {
                "items": [self._purchase_item_payload(item) for item in purchase_items],
                "moves": [self._purchase_move_payload(move) for move in env["garment.purchase.move"].sudo().search([], limit=30)],
                "warehouses": [self._warehouse_payload(warehouse) for warehouse in purchase_warehouses],
                "documents": [self._purchase_document_payload(document) for document in purchase_documents],
                "categories": purchase_categories,
            },
            "settings": settings_payload,
        }

    @http.route("/garment/app/attendance/import_sample", type="jsonrpc", auth="user", methods=["POST"])
    def import_sample_attendance(self):
        denied = self._deny_unless("attendance", "考勤")
        if denied:
            return denied
        result = request.env["garment.attendance.upload.service"].sudo().upload_records({
            "records": [{
                "name": "样衣组员工",
                "employee_code": "900001",
                "morning_check_in": "20260703-8.28",
                "morning_check_out": "20260703-12.30",
                "evening_check_in": "20260703-13.30",
                "evening_check_out": "20260703-21.20",
                "pay_type": "hourly",
                "hourly_rate": 28,
                "rounding": "floor",
            }],
        })
        return {"已导入": result["count"]}

    @http.route("/garment/app/attendance/import", type="jsonrpc", auth="user", methods=["POST"])
    def import_attendance(self, rows=None):
        denied = self._deny_unless("attendance", "考勤")
        if denied:
            return denied
        rows = rows or []
        cleaned_rows = []
        for row in rows:
            work_date = row.get("work_date") or row.get("日期") or row.get("date")
            pay_type_value = row.get("pay_type") or row.get("工资类型")
            cleaned_rows.append({
                "name": row.get("name") or row.get("姓名"),
                "employee_code": row.get("employee_code") or row.get("员工ID") or row.get("工号"),
                "morning_check_in": self._attendance_time_value(row.get("morning_check_in") or row.get("早班签到"), work_date),
                "morning_check_out": self._attendance_time_value(row.get("morning_check_out") or row.get("早班签离"), work_date),
                "evening_check_in": self._attendance_time_value(row.get("evening_check_in") or row.get("晚班签到"), work_date),
                "evening_check_out": self._attendance_time_value(row.get("evening_check_out") or row.get("晚班签离"), work_date),
                "pay_type": self._parse_pay_type(pay_type_value) if pay_type_value else None,
                "hourly_rate": self._parse_number(row.get("hourly_rate") or row.get("时薪") or row.get("工资") or 0),
                "piece_rate": self._parse_number(row.get("piece_rate") or row.get("件薪") or 0),
                "piece_quantity": self._parse_number(row.get("piece_quantity") or row.get("计件数量") or 0),
                "rounding": self._parse_rounding(row.get("rounding") or row.get("取整规则")),
            })
        imported_count = 0
        pending_exception_count = 0
        for row in cleaned_rows:
            try:
                self._upsert_imported_raw(row)
                imported_count += 1
            except Exception:
                self._create_raw_attendance_from_dirty_row(row)
                pending_exception_count += 1
        return {"已导入": imported_count + pending_exception_count, "待检查异常": pending_exception_count, "下一步": "检查异常并计算工资"}

    @http.route("/garment/app/attendance/exceptions/export", type="jsonrpc", auth="user", methods=["POST"])
    def export_attendance_exceptions(self):
        exceptions = request.env["garment.attendance.exception"].sudo().search([("状态", "=", "待处理")], limit=1000)
        headers = ["日期", "员工ID", "姓名", "原始早班签到", "原始早班签离", "原始晚班签到", "原始晚班签离", "工资类型", "时薪", "异常原因"]
        lines = [",".join(headers)]
        for exception in exceptions:
            raw = exception.raw_id
            values = [
                exception.work_date.isoformat() if exception.work_date else "",
                exception.employee_code or "",
                exception.employee_name or "",
                self._display_attendance_time(raw.morning_check_in_raw) if raw else "",
                self._display_attendance_time(raw.morning_check_out_raw) if raw else "",
                self._display_attendance_time(raw.evening_check_in_raw) if raw else "",
                self._display_attendance_time(raw.evening_check_out_raw) if raw else "",
                PAY_TYPE_LABELS.get(raw.pay_type, raw.pay_type) if raw else "",
                raw.hourly_rate if raw else "",
                "%s：%s" % (exception.exception_type, exception.message),
            ]
            lines.append(",".join('"%s"' % str(value).replace('"', '""') for value in values))
        return {"文件名": "考勤异常.csv", "文件内容": "\n".join(lines)}

    @http.route("/garment/app/attendance/exception/update", type="jsonrpc", auth="user", methods=["POST"])
    def update_attendance_exception(self, exception_id=None, values=None):
        denied = self._deny_unless("attendance", "考勤")
        if denied:
            return denied
        exception = request.env["garment.attendance.exception"].sudo().browse(exception_id)
        if not exception.exists() or not exception.raw_id:
            return {"错误": "异常记录不存在"}
        raw = exception.raw_id
        values = values or {}
        employee_code = values.get("employee_code") or raw.employee_code
        employee_name = values.get("employee_name") or raw.employee_name
        employee = raw.employee_id
        if employee_code:
            employee = request.env["hr.employee"].sudo().search([("barcode", "=", employee_code)], limit=1)
            if not employee:
                employee = request.env["hr.employee"].sudo().create({"name": employee_name or employee_code, "barcode": employee_code})
            elif employee_name and employee.name != employee_name:
                employee.write({"name": employee_name})
        raw.write({
            "employee_id": employee.id,
            "employee_code": employee_code,
            "employee_name": employee_name,
            "morning_check_in_raw": self._attendance_time_value(values.get("morning_check_in_raw"), raw.work_date) or raw.morning_check_in_raw,
            "morning_check_out_raw": self._attendance_time_value(values.get("morning_check_out_raw"), raw.work_date) or raw.morning_check_out_raw,
            "evening_check_in_raw": self._attendance_time_value(values.get("evening_check_in_raw"), raw.work_date) or raw.evening_check_in_raw,
            "evening_check_out_raw": self._attendance_time_value(values.get("evening_check_out_raw"), raw.work_date) or raw.evening_check_out_raw,
        })
        remaining = self._attendance_exception_messages(raw, set())
        if remaining:
            return {"状态": "仍有异常", "异常数量": len(remaining), "说明": "请继续修正字段"}
        request.env["garment.attendance.exception"].sudo().search([("raw_id", "=", raw.id), ("状态", "=", "待处理")]).write({"状态": "已处理"})
        return {"状态": "已处理", "下一步": "勾选考勤记录计算工资"}

    @http.route("/garment/app/attendance/delete", type="jsonrpc", auth="user", methods=["POST"])
    def delete_attendance(self, raw_ids=None):
        denied = self._deny_unless("attendance", "考勤")
        if denied:
            return denied
        raw_records = request.env["garment.attendance.raw"].sudo().browse(raw_ids or []).exists()
        if not raw_records:
            return {"已删除": 0}
        domains = []
        for raw in raw_records:
            domains.append((raw.employee_code, raw.work_date))
        for employee_code, work_date in domains:
            request.env["garment.daily.wage"].sudo().search([
                ("employee_code", "=", employee_code),
                ("work_date", "=", work_date),
            ]).unlink()
            request.env["garment.attendance.exception"].sudo().search([
                ("employee_code", "=", employee_code),
                ("work_date", "=", work_date),
            ]).unlink()
        count = len(raw_records)
        raw_records.unlink()
        return {"已删除": count, "下一步": "重新导入修正后的考勤表"}

    @http.route("/garment/app/attendance/validate", type="jsonrpc", auth="user", methods=["POST"])
    def validate_attendance(self):
        denied = self._deny_unless("attendance", "考勤")
        if denied:
            return denied
        Exception = request.env["garment.attendance.exception"].sudo()
        Exception.search([("状态", "=", "待处理")]).unlink()
        raw_records = request.env["garment.attendance.raw"].sudo().search([])
        seen = set()
        count = 0
        for raw in raw_records:
            for exception_type, message in self._attendance_exception_messages(raw, seen):
                Exception.create({
                    "raw_id": raw.id,
                    "employee_code": raw.employee_code,
                    "employee_name": raw.employee_name,
                    "work_date": raw.work_date,
                    "exception_type": exception_type,
                    "message": message,
                })
                count += 1
        return {"异常数量": count}

    @http.route("/garment/app/wages/calculate", type="jsonrpc", auth="user", methods=["POST"])
    def calculate_wages(self, raw_ids=None):
        denied = self._deny_unless("attendance", "考勤")
        if denied:
            return denied
        Raw = request.env["garment.attendance.raw"].sudo()
        raw_records = Raw.browse(raw_ids or []) if raw_ids else Raw.search([])
        valid_records = raw_records.filtered(lambda raw: not self._attendance_exception_messages(raw, set()))
        if not valid_records:
            return {"已计算": 0, "下一步": "请先处理异常数据"}
        result = valid_records.action_compute_wage()
        message = result.get("params", {}).get("message", "")
        return {"已计算": len(valid_records), "跳过异常": len(raw_records - valid_records), "下一步": "到工资复核确认并导出", "消息": message}

    @http.route("/garment/app/wages/confirm", type="jsonrpc", auth="user", methods=["POST"])
    def confirm_wages(self, wage_ids=None):
        denied = self._deny_unless("payroll", "工资")
        if denied:
            return denied
        wages = request.env["garment.daily.wage"].sudo().browse(wage_ids or [])
        wages.action_confirm_wage()
        return {"复核完成": len(wages)}

    @http.route("/garment/app/wages/reject", type="jsonrpc", auth="user", methods=["POST"])
    def reject_wages(self, wage_ids=None, reason=None):
        denied = self._deny_unless("payroll", "工资")
        if denied:
            return denied
        wages = request.env["garment.daily.wage"].sudo().browse(wage_ids or []).exists()
        Exception = request.env["garment.attendance.exception"].sudo()
        Raw = request.env["garment.attendance.raw"].sudo()
        count = 0
        for wage in wages:
            raw = Raw.search([
                ("employee_code", "=", wage.employee_code),
                ("work_date", "=", wage.work_date),
            ], limit=1)
            Exception.create({
                "raw_id": raw.id if raw else False,
                "employee_code": wage.employee_code,
                "employee_name": wage.employee_id.name,
                "work_date": wage.work_date,
                "exception_type": "复核失败",
                "message": reason or "工资复核错误，请回到考勤计算修正后重新计算",
            })
            count += 1
        wages.unlink()
        return {"已打回": count, "下一步": "回到考勤计算处理异常并重新计算"}

    @http.route("/garment/app/attendance/rule/save", type="jsonrpc", auth="user", methods=["POST"])
    def save_attendance_rule(self, values=None):
        denied = self._deny_unless("attendance", "考勤")
        if denied:
            return denied
        values = values or {}
        rule = self._get_default_attendance_rule()
        rule.write({
            "morning_start": values.get("morning_start") or rule.morning_start,
            "morning_end": values.get("morning_end") or rule.morning_end,
            "evening_start": values.get("evening_start") or rule.evening_start,
            "evening_end": values.get("evening_end") or rule.evening_end,
            "default_rounding": self._parse_rounding(values.get("default_rounding") or values.get("rounding") or rule.default_rounding),
            "deduction_per_late": self._parse_number(values.get("deduction_per_late") if values.get("deduction_per_late") is not None else rule.deduction_per_late),
            "deduction_per_early_leave": self._parse_number(values.get("deduction_per_early_leave") if values.get("deduction_per_early_leave") is not None else rule.deduction_per_early_leave),
        })
        return self._attendance_rule_payload(rule)

    @http.route("/garment/app/wages/export", type="jsonrpc", auth="user", methods=["POST"])
    def export_wages(self, wage_ids=None, start_date=None, end_date=None, selected_dates=None, wage_state="all"):
        denied = self._deny_unless("payroll", "工资")
        if denied:
            return denied
        wages = request.env["garment.daily.wage"].sudo().browse(wage_ids or [])
        if not wages:
            wages = request.env["garment.daily.wage"].sudo().search(self._wage_domain(start_date, end_date, wage_state, selected_dates), limit=1000, order="work_date desc, id desc")
        lines = ["员工ID,姓名,日期,工资类型,原始/取整工时,迟到,早退,扣款,工资,复核状态,计算明细"]
        for wage in wages:
            detail = wage.get_readable_detail().replace("\n", "；")
            values = [
                wage.employee_code,
                wage.employee_id.name,
                wage.work_date.isoformat() if wage.work_date else "",
                PAY_TYPE_LABELS.get(wage.pay_type, wage.pay_type),
                "%.2f" % wage.worked_hours,
                str(wage.late_count),
                str(wage.early_leave_count),
                "%.2f" % wage.deduction_amount,
                "%.2f" % wage.total_wage,
                "复核完成" if wage.review_state == "confirmed" else "待复核",
                detail,
            ]
            lines.append(",".join('"%s"' % str(value).replace('"', '""') for value in values))
        return {"文件名": "工资表.csv", "文件内容": "\n".join(lines)}

    @http.route("/garment/app/inventory/move", type="jsonrpc", auth="user", methods=["POST"])
    def inventory_move(self, item_id=None, move_type=None, quantity=0, reference=None):
        denied = self._deny_unless("warehouse", "仓库")
        if denied:
            return denied
        if not item_id:
            return {"错误": "请先选择物料"}
        item = request.env["garment.inventory.item"].sudo().browse(item_id)
        if not item.exists():
            return {"错误": "物料不存在"}
        quantity = float(quantity or 0.0)
        if quantity <= 0 and move_type != "adjust":
            return {"错误": "数量必须大于 0"}
        sign = -1 if move_type in ["out", "production_issue", "scrap"] else 1
        if sign < 0 and item.quantity < quantity:
            return {"错误": "库存不足"}
        if move_type == "adjust":
            item.quantity = quantity
        else:
            item.quantity += sign * quantity
        request.env["garment.inventory.move"].sudo().create({
            "item_id": item.id,
            "move_type": move_type,
            "quantity": quantity,
            "reference": reference,
        })
        item._refresh_stock_status()
        return {"SKU": item.sku, "库存": item.quantity, "库存状态": INVENTORY_STATUS_LABELS.get(item.status, item.status)}

    @http.route("/garment/app/inventory/item/create", type="jsonrpc", auth="user", methods=["POST"])
    def inventory_item_create(self, sku=None, name=None, category=None, warehouse=None, quantity=0, unit_cost=0, low_threshold=None):
        denied = self._deny_unless("warehouse", "仓库")
        if denied:
            return denied
        sku = str(sku or "").strip()
        name = str(name or "").strip()
        if not sku or not name:
            return {"错误": "SKU 和名称不能为空"}
        category = self._clean_inventory_category(category)
        warehouse = self._clean_inventory_warehouse(warehouse, "product")
        if not category:
            return {"错误": "请选择有效分类"}
        if not warehouse:
            return {"错误": "请选择有效仓库"}
        Item = request.env["garment.inventory.item"].sudo()
        if Item.search([("sku", "=", sku)], limit=1):
            return {"错误": "SKU 已存在"}
        item = Item.create({
            "sku": sku,
            "name": name,
            "category": category,
            "warehouse": warehouse,
            "quantity": float(quantity or 0.0),
            "unit_cost": float(unit_cost or 0.0),
            "low_threshold": float(low_threshold or 10.0),
        })
        item._refresh_stock_status()
        return self._inventory_payload(item)

    @http.route("/garment/app/inventory/item/update", type="jsonrpc", auth="user", methods=["POST"])
    def inventory_item_update(self, item_id=None, values=None):
        denied = self._deny_unless("warehouse", "仓库")
        if denied:
            return denied
        item = request.env["garment.inventory.item"].sudo().browse(item_id)
        if not item.exists():
            return {"错误": "物料不存在"}
        values = values or {}
        sku = str(values.get("sku") or item.sku).strip()
        name = str(values.get("name") or item.name).strip()
        if not sku or not name:
            return {"错误": "SKU 和名称不能为空"}
        category = self._clean_inventory_category(values.get("category") or item.category)
        warehouse = self._clean_inventory_warehouse(values.get("warehouse") or item.warehouse, "product")
        if not category:
            return {"错误": "请选择有效分类"}
        if not warehouse:
            return {"错误": "请选择有效仓库"}
        duplicate = request.env["garment.inventory.item"].sudo().search([("sku", "=", sku), ("id", "!=", item.id)], limit=1)
        if duplicate:
            return {"错误": "SKU 已存在"}
        item.write({
            "sku": sku,
            "name": name,
            "category": category,
            "warehouse": warehouse,
            "quantity": float(values.get("quantity") if values.get("quantity") is not None else item.quantity),
            "unit_cost": float(values.get("unit_cost") if values.get("unit_cost") is not None else item.unit_cost),
            "low_threshold": float(values.get("low_threshold") if values.get("low_threshold") is not None else item.low_threshold),
        })
        item._refresh_stock_status()
        return self._inventory_payload(item)

    @http.route("/garment/app/inventory/item/delete", type="jsonrpc", auth="user", methods=["POST"])
    def inventory_item_delete(self, item_id=None):
        denied = self._deny_unless("warehouse", "仓库")
        if denied:
            return denied
        item = request.env["garment.inventory.item"].sudo().browse(item_id)
        if not item.exists():
            return {"错误": "物料不存在"}
        sku = item.sku
        item.active = False
        return {"已删除": sku}

    @http.route("/garment/app/warehouse/save", type="jsonrpc", auth="user", methods=["POST"])
    def warehouse_save(self, warehouse_id=None, values=None):
        denied = self._deny_unless("warehouse", "仓库")
        if denied:
            return denied
        values = values or {}
        code = str(values.get("code") or values.get("编号") or "").strip()
        name = str(values.get("name") or values.get("名称") or "").strip()
        if not code or not name:
            return {"错误": "仓库编号和名称不能为空"}
        Warehouse = request.env["garment.warehouse.location"].sudo()
        warehouse = Warehouse.browse(warehouse_id).exists() if warehouse_id else Warehouse
        duplicate = Warehouse.search([("code", "=", code), ("id", "!=", warehouse.id if warehouse_id and warehouse else 0)], limit=1)
        if duplicate:
            return {"错误": "仓库编号已存在"}
        payload = {
            "code": code,
            "name": name,
            "contact_name": values.get("contact_name") or values.get("联系人") or "",
            "contact_phone": values.get("contact_phone") or values.get("联系电话") or "",
            "address": values.get("address") or values.get("联系地址") or "",
            "email": values.get("email") or values.get("邮箱") or "",
            "zip_code": values.get("zip_code") or values.get("邮编") or "",
            "note": values.get("note") or values.get("备注") or "",
            "is_default": bool(values.get("is_default") or values.get("默认仓库")),
            "usage": values.get("usage") if values.get("usage") in ("both", "product", "purchase") else "both",
            "active": self._parse_active(values),
        }
        if payload["is_default"]:
            Warehouse.search([("is_default", "=", True)]).write({"is_default": False})
        if warehouse_id:
            if not warehouse:
                return {"错误": "仓库不存在"}
            warehouse.write(payload)
        else:
            warehouse = Warehouse.create(payload)
        return self._warehouse_payload(warehouse)

    @http.route("/garment/app/warehouse/delete", type="jsonrpc", auth="user", methods=["POST"])
    def warehouse_delete(self, warehouse_id=None):
        denied = self._deny_unless("warehouse", "仓库")
        if denied:
            return denied
        warehouse = request.env["garment.warehouse.location"].sudo().browse(warehouse_id)
        if not warehouse.exists():
            return {"错误": "仓库不存在"}
        if warehouse.is_default:
            return {"错误": "默认仓库不能删除"}
        name = warehouse.name
        warehouse.active = False
        return {"已删除": name}

    @http.route("/garment/app/config/save", type="jsonrpc", auth="user", methods=["POST"])
    def config_save(self, config_id=None, values=None):
        denied = self._deny_unless("settings", "系统设置")
        if denied:
            return denied
        values = values or {}
        config_type = values.get("config_type")
        if config_type not in ("department", "job_type", "product_category", "purchase_category"):
            return {"错误": "配置类型错误"}
        name = str(values.get("name") or values.get("名称") or "").strip()
        if not name:
            return {"错误": "名称不能为空"}
        Config = request.env["garment.config.option"].sudo().with_context(active_test=False)
        option = Config.browse(config_id).exists() if config_id else Config
        duplicate = Config.search([
            ("config_type", "=", config_type),
            ("name", "=", name),
            ("id", "!=", option.id if config_id and option else 0),
        ], limit=1)
        if duplicate:
            return {"错误": "配置名称已存在"}
        payload = {
            "config_type": config_type,
            "name": name,
            "sequence": int(values.get("sequence") or values.get("排序") or 10),
            "active": self._parse_active(values),
        }
        if config_id:
            if not option:
                return {"错误": "配置不存在"}
            option.write(payload)
        else:
            option = Config.create(payload)
        return self._config_payload(option)

    @http.route("/garment/app/config/delete", type="jsonrpc", auth="user", methods=["POST"])
    def config_delete(self, config_id=None):
        denied = self._deny_unless("settings", "系统设置")
        if denied:
            return denied
        option = request.env["garment.config.option"].sudo().browse(config_id)
        if not option.exists():
            return {"错误": "配置不存在"}
        name = option.name
        option.active = False
        return {"已删除": name}

    @http.route("/garment/app/account/save", type="jsonrpc", auth="user", methods=["POST"])
    def account_save(self, account_id=None, values=None):
        denied = self._deny_unless("settings", "账号")
        if denied:
            return denied
        values = values or {}
        role = values.get("role")
        if role not in BUSINESS_ACCOUNT_ROLES:
            return {"错误": "请选择账号角色"}
        login = (values.get("login") or "").strip()
        name = (values.get("name") or "").strip()
        password = values.get("password") or ""
        if not login or not name:
            return {"错误": "账号名称和登录名必填"}

        Users = request.env["res.users"].sudo().with_context(active_test=False)
        user = Users.browse(account_id).exists() if account_id else Users.browse()
        if account_id and not user:
            return {"错误": "账号不存在"}
        existing = Users.search([("login", "=", login)], limit=1)
        if existing and (not user or existing.id != user.id):
            user = existing
        group_ids = self._business_account_group_ids(role)
        if not user:
            user = Users.create({
                "name": name,
                "login": login,
                "password": password or login,
                "group_ids": [(6, 0, group_ids)],
            })
        write_values = {
            "name": name,
            "login": login,
            "active": self._parse_active(values),
            "group_ids": [(6, 0, group_ids)],
        }
        if password:
            write_values["password"] = password
        user.write(write_values)
        return self._business_account_payload(user)

    @http.route("/garment/app/stock/document/save", type="jsonrpc", auth="user", methods=["POST"])
    def stock_document_save(self, document_id=None, values=None):
        denied = self._deny_unless("warehouse", "仓库")
        if denied:
            return denied
        values = values or {}
        item_id = int(values.get("item_id") or 0)
        item = request.env["garment.inventory.item"].sudo().browse(item_id)
        if not item.exists():
            return {"错误": "请选择商品"}
        document_type = values.get("document_type") or "sale_out"
        if document_type not in STOCK_DOCUMENT_TYPE_LABELS:
            return {"错误": "单据类型错误"}
        quantity = self._parse_number(values.get("quantity"))
        unit_price = self._parse_number(values.get("unit_price"))
        discount_amount = self._parse_number(values.get("discount_amount"))
        paid_amount = self._parse_number(values.get("paid_amount"))
        if quantity <= 0:
            return {"错误": "数量必须大于 0"}
        Document = request.env["garment.stock.document"].sudo()
        document = Document.browse(document_id).exists() if document_id else Document
        if document_id and not document:
            return {"错误": "单据不存在"}
        if document_id:
            self._reverse_stock_document(document)
        if document_type == "sale_out" and item.quantity < quantity:
            if document_id:
                self._apply_stock_document(document)
            return {"错误": "库存不足，不能出货"}
        warehouse = request.env["garment.warehouse.location"].sudo().browse(int(values.get("warehouse_id") or 0))
        payable_amount = max(quantity * unit_price - discount_amount, 0.0)
        accumulated_debt = max(payable_amount - paid_amount, 0.0)
        payload = {
            "document_type": document_type,
            "business_date": values.get("business_date") or request.env["garment.stock.document"]._fields["business_date"].today(),
            "document_no": values.get("document_no") or self._next_stock_document_no(document_type),
            "related_order_no": values.get("related_order_no") or "",
            "supplier_name": values.get("customer_name") or values.get("supplier_name") or "未填写客户",
            "item_id": item.id,
            "warehouse_id": warehouse.id if warehouse.exists() else False,
            "product_kind": "order",
            "quantity": quantity,
            "unit_price": unit_price,
            "discount_amount": discount_amount,
            "paid_amount": paid_amount,
            "payable_amount": payable_amount,
            "accumulated_debt": accumulated_debt,
            "payment_method": values.get("payment_method") or "cash",
            "need_invoice": bool(values.get("need_invoice")),
            "note": values.get("note") or "",
        }
        if document_id:
            document.write(payload)
        else:
            document = Document.create(payload)
        self._apply_stock_document(document)
        if warehouse.exists():
            item.warehouse = warehouse.name
        request.env["garment.inventory.move"].sudo().create({
            "item_id": item.id,
            "move_type": "in" if document_type == "sale_return" else "out",
            "quantity": quantity,
            "reference": document.document_no,
            "move_date": document.business_date,
            "note": document.note,
        })
        return self._stock_document_payload(document)

    @http.route("/garment/app/stock/document/delete", type="jsonrpc", auth="user", methods=["POST"])
    def stock_document_delete(self, document_id=None):
        denied = self._deny_unless("warehouse", "仓库")
        if denied:
            return denied
        document = request.env["garment.stock.document"].sudo().browse(document_id)
        if not document.exists():
            return {"错误": "单据不存在"}
        document_no = document.document_no
        self._reverse_stock_document(document)
        document.unlink()
        return {"已删除": document_no}

    @http.route("/garment/app/purchase/item/create", type="jsonrpc", auth="user", methods=["POST"])
    def purchase_item_create(self, sku=None, name=None, category=None, warehouse=None, quantity=0, unit_cost=0, low_threshold=None):
        denied = self._deny_unless("warehouse", "仓库")
        if denied:
            return denied
        sku = str(sku or "").strip()
        name = str(name or "").strip()
        if not sku or not name:
            return {"错误": "SKU 和名称不能为空"}
        category = self._clean_purchase_category(category)
        warehouse = self._clean_inventory_warehouse(warehouse, "purchase")
        if not category:
            return {"错误": "请选择有效分类"}
        if not warehouse:
            return {"错误": "请选择有效仓库"}
        Item = request.env["garment.purchase.item"].sudo()
        if Item.search([("sku", "=", sku)], limit=1):
            return {"错误": "SKU 已存在"}
        item = Item.create({
            "sku": sku,
            "name": name,
            "category": category,
            "warehouse": warehouse,
            "quantity": float(quantity or 0.0),
            "unit_cost": float(unit_cost or 0.0),
            "low_threshold": float(low_threshold or 10.0),
        })
        item._refresh_stock_status()
        return self._purchase_item_payload(item)

    @http.route("/garment/app/purchase/move", type="jsonrpc", auth="user", methods=["POST"])
    def purchase_move(self, item_id=None, move_type=None, quantity=0, reference=None):
        denied = self._deny_unless("warehouse", "仓库")
        if denied:
            return denied
        if not item_id:
            return {"错误": "请先选择商品"}
        item = request.env["garment.purchase.item"].sudo().browse(item_id)
        if not item.exists():
            return {"错误": "商品不存在"}
        quantity = float(quantity or 0.0)
        if quantity <= 0 and move_type != "adjust":
            return {"错误": "数量必须大于 0"}
        sign = -1 if move_type in ["out", "production_issue", "scrap"] else 1
        if sign < 0 and item.quantity < quantity:
            return {"错误": "库存不足"}
        if move_type == "adjust":
            item.quantity = quantity
        else:
            item.quantity += sign * quantity
        request.env["garment.purchase.move"].sudo().create({
            "item_id": item.id,
            "move_type": move_type,
            "quantity": quantity,
            "reference": reference,
        })
        item._refresh_stock_status()
        return {"SKU": item.sku, "库存": item.quantity, "库存状态": INVENTORY_STATUS_LABELS.get(item.status, item.status)}

    @http.route("/garment/app/purchase/document/save", type="jsonrpc", auth="user", methods=["POST"])
    def purchase_document_save(self, document_id=None, values=None):
        denied = self._deny_unless("warehouse", "仓库")
        if denied:
            return denied
        values = values or {}
        item_id = int(values.get("item_id") or 0)
        item = request.env["garment.purchase.item"].sudo().browse(item_id)
        if not item.exists():
            return {"错误": "请选择商品"}
        document_type = values.get("document_type") or "purchase_in"
        if document_type not in PURCHASE_DOCUMENT_TYPE_LABELS:
            return {"错误": "单据类型错误"}
        quantity = self._parse_number(values.get("quantity"))
        unit_price = self._parse_number(values.get("unit_price"))
        discount_amount = self._parse_number(values.get("discount_amount"))
        paid_amount = self._parse_number(values.get("paid_amount"))
        if quantity <= 0:
            return {"错误": "数量必须大于 0"}
        Document = request.env["garment.purchase.document"].sudo()
        document = Document.browse(document_id).exists() if document_id else Document
        if document_id and not document:
            return {"错误": "单据不存在"}
        if document_id:
            self._reverse_purchase_document(document)
        if document_type == "purchase_return" and item.quantity < quantity:
            if document_id:
                self._apply_purchase_document(document)
            return {"错误": "库存不足，不能退货"}
        warehouse = request.env["garment.warehouse.location"].sudo().browse(int(values.get("warehouse_id") or 0))
        payable_amount = max(quantity * unit_price - discount_amount, 0.0)
        accumulated_debt = max(payable_amount - paid_amount, 0.0)
        payload = {
            "document_type": document_type,
            "business_date": values.get("business_date") or request.env["garment.purchase.document"]._fields["business_date"].today(),
            "document_no": values.get("document_no") or self._next_purchase_document_no(document_type),
            "related_order_no": values.get("related_order_no") or "",
            "supplier_name": values.get("supplier_name") or "未填写供应商",
            "item_id": item.id,
            "warehouse_id": warehouse.id if warehouse.exists() else False,
            "product_kind": values.get("product_kind") or "purchase",
            "quantity": quantity,
            "unit_price": unit_price,
            "discount_amount": discount_amount,
            "paid_amount": paid_amount,
            "payable_amount": payable_amount,
            "accumulated_debt": accumulated_debt,
            "payment_method": values.get("payment_method") or "cash",
            "need_invoice": bool(values.get("need_invoice")),
            "note": values.get("note") or "",
        }
        if document_id:
            document.write(payload)
        else:
            document = Document.create(payload)
        self._apply_purchase_document(document)
        if warehouse.exists():
            item.warehouse = warehouse.name
        request.env["garment.purchase.move"].sudo().create({
            "item_id": item.id,
            "move_type": "in" if document_type == "purchase_in" else "out",
            "quantity": quantity,
            "reference": document.document_no,
            "move_date": document.business_date,
            "note": document.note,
        })
        return self._purchase_document_payload(document)

    @http.route("/garment/app/purchase/document/delete", type="jsonrpc", auth="user", methods=["POST"])
    def purchase_document_delete(self, document_id=None):
        denied = self._deny_unless("warehouse", "仓库")
        if denied:
            return denied
        document = request.env["garment.purchase.document"].sudo().browse(document_id)
        if not document.exists():
            return {"错误": "单据不存在"}
        document_no = document.document_no
        self._reverse_purchase_document(document)
        document.unlink()
        return {"已删除": document_no}

    @http.route("/garment/app/employee/update", type="jsonrpc", auth="user", methods=["POST"])
    def employee_update(self, employee_id=None, values=None):
        return self.employee_save(employee_id=employee_id, values=values)

    @http.route("/garment/app/employee/save", type="jsonrpc", auth="user", methods=["POST"])
    def employee_save(self, employee_id=None, values=None):
        denied = self._deny_unless("employees", "员工档案")
        if denied:
            return denied
        employee = request.env["hr.employee"].sudo().with_context(active_test=False).browse(employee_id)
        if employee_id and not employee.exists():
            return {"错误": "员工不存在"}
        values = values or {}
        employee_code = str(values.get("employee_code") or (employee.barcode if employee else "") or "").strip()
        employee_name = str(values.get("name") or (employee.name if employee else "") or "").strip()
        department_name = str(values.get("department") or (employee.department_id.name if employee else "") or "").strip()
        status = str(values.get("status") or ("在职" if not employee or employee.active else "停用") or "").strip()
        if not employee_code or not employee_name or not department_name or not status:
            return {"错误": "员工ID、姓名、部门、状态不能为空"}
        Department = request.env["hr.department"].sudo()
        department = Department.search([("name", "=", department_name)], limit=1)
        if not department:
            department = Department.create({"name": department_name})
        employee_values = {
            "barcode": employee_code,
            "name": employee_name,
            "job_title": values.get("job_title") or values.get("工种") or values.get("position") or employee.job_title,
            "active": status != "停用",
            "department_id": department.id,
            "mobile_phone": values.get("mobile_phone") or values.get("手机") or employee.mobile_phone,
            "work_phone": values.get("work_phone") or values.get("工作电话") or employee.work_phone,
            "work_email": values.get("work_email") or values.get("邮箱") or employee.work_email,
            "garment_entry_date": values.get("entry_date") or values.get("入职时间") or employee.garment_entry_date,
            "garment_grade": values.get("grade") or values.get("等级") or employee.garment_grade,
            "garment_address_text": values.get("private_address") or values.get("地址") or employee.garment_address_text,
            "garment_work_location_text": values.get("work_location") or values.get("工作地点") or employee.garment_work_location_text,
            "garment_work_schedule_text": values.get("work_schedule") or values.get("工作时间") or employee.garment_work_schedule_text,
        }
        manager_name = str(values.get("manager") or values.get("直属领导") or "").strip()
        if manager_name:
            manager = request.env["hr.employee"].sudo().with_context(active_test=False).search([("name", "=", manager_name)], limit=1)
            if manager:
                employee_values["parent_id"] = manager.id
        coach_name = str(values.get("coach") or values.get("导师") or "").strip()
        if coach_name:
            coach = request.env["hr.employee"].sudo().with_context(active_test=False).search([("name", "=", coach_name)], limit=1)
            if coach:
                employee_values["coach_id"] = coach.id
        Employee = request.env["hr.employee"].sudo().with_context(active_test=False)
        if employee_id:
            duplicate = Employee.search([("barcode", "=", employee_code), ("id", "!=", employee.id)], limit=1)
            if duplicate:
                return {"错误": "员工ID已存在"}
            employee.write(employee_values)
        else:
            if Employee.search([("barcode", "=", employee_code)], limit=1):
                return {"错误": "员工ID已存在"}
            employee = Employee.create(employee_values)

        pay_type = self._parse_pay_type(values.get("pay_type"))
        PayRule = request.env["garment.pay.rule"].sudo()
        pay_rule = PayRule.search([("employee_id", "=", employee.id), ("active", "=", True)], limit=1)
        pay_values = {
            "employee_id": employee.id,
            "employee_code": employee_code,
            "pay_type": pay_type,
            "hourly_rate": self._parse_number(values.get("hourly_rate")),
            "piece_rate": self._parse_number(values.get("piece_rate")),
            "fixed_salary": self._parse_number(values.get("fixed_salary")),
            "fixed_salary_period": values.get("fixed_salary_period") or (pay_rule.fixed_salary_period if pay_rule else "daily"),
        }
        if values.get("wage_amount") is not None:
            amount = self._parse_number(values.get("wage_amount"))
            if pay_type == "hourly":
                pay_values["hourly_rate"] = amount
            elif pay_type == "piece":
                pay_values["piece_rate"] = amount
            else:
                pay_values["fixed_salary"] = amount
        if pay_rule:
            pay_rule.write(pay_values)
        else:
            pay_values["default_rounding"] = "floor"
            PayRule.create(pay_values)
        return self._employee_payload(employee)

    @http.route("/garment/app/employee/create", type="jsonrpc", auth="user", methods=["POST"])
    def employee_create(self, values=None):
        return self.employee_save(values=values)

    @http.route("/garment/app/employee/delete", type="jsonrpc", auth="user", methods=["POST"])
    def employee_delete(self, employee_id=None):
        denied = self._deny_unless("employees", "员工档案")
        if denied:
            return denied
        employee = request.env["hr.employee"].sudo().with_context(active_test=False).browse(employee_id)
        if not employee.exists():
            return {"错误": "员工不存在"}
        code = employee.barcode or employee.name
        employee.active = False
        return {"已删除": code}

    @http.route("/garment/app/employee/summary", type="jsonrpc", auth="user", methods=["POST"])
    def employee_summary(self, employee_code=None, start_date=None, end_date=None, selected_dates=None):
        employee_code = str(employee_code or "").strip()
        if not employee_code:
            return {"错误": "员工ID不能为空"}
        employee = request.env["hr.employee"].sudo().with_context(active_test=False).search([("barcode", "=", employee_code)], limit=1)
        if not employee:
            return {"错误": "员工不存在"}
        wage_domain = [("employee_code", "=", employee_code)]
        wage_domain += self._date_domain("work_date", start_date, end_date, selected_dates)
        wages = request.env["garment.daily.wage"].sudo().search(wage_domain, order="work_date")
        exception_domain = [("employee_code", "=", employee_code), ("状态", "=", "待处理")]
        exception_domain += self._date_domain("work_date", start_date, end_date, selected_dates)
        exceptions = request.env["garment.attendance.exception"].sudo().search(exception_domain, order="work_date")
        hourly_rates = sorted(set(wages.mapped("hourly_rate")))
        piece_rates = sorted(set(wages.mapped("piece_rate")))
        return {
            "员工": self._employee_payload(employee),
            "汇总": {
                "日期": self._date_selection_label(wages or exceptions, start_date, end_date, selected_dates),
                "总工时": round(sum(wages.mapped("worked_hours")), 2),
                "时薪": " / ".join(str(rate) for rate in hourly_rates if rate) or "0",
                "总件数": round(sum(wages.mapped("piece_quantity")), 2),
                "件薪": " / ".join(str(rate) for rate in piece_rates if rate) or "0",
                "出勤天数": len(set(wages.mapped("work_date"))),
                "异常考勤次数": len(exceptions),
                "总工资": self._format_money(sum(wages.mapped("total_wage"))),
            },
            "异常考勤": [self._exception_payload(exception) for exception in exceptions],
            "工资明细": [self._wage_payload(wage) for wage in wages],
        }

    def _employee_payload(self, employee):
        pay_rule = request.env["garment.pay.rule"].sudo().search([("employee_id", "=", employee.id), ("active", "=", True)], limit=1)
        private_address = employee.garment_address_text or " ".join(filter(None, [
            employee.private_street or "",
            employee.private_street2 or "",
            employee.private_city or "",
            employee.private_state_id.name or "",
            employee.private_country_id.name or "",
        ]))
        return {
            "id": employee.id,
            "员工ID": employee.barcode or "",
            "姓名": employee.name,
            "部门": employee.department_id.name or "",
            "工种": employee.job_title or "",
            "状态": "在职" if employee.active else "停用",
            "头像": "/web/image/hr.employee/%s/avatar_128" % employee.id,
            "手机": employee.mobile_phone or "",
            "工作电话": employee.work_phone or "",
            "邮箱": employee.work_email or "",
            "地址": private_address,
            "入职时间": employee.garment_entry_date.isoformat() if employee.garment_entry_date else "",
            "等级": employee.garment_grade or "",
            "职位": employee.job_id.name if employee.job_id else employee.job_title or "",
            "直属领导": employee.parent_id.name or "",
            "导师": employee.coach_id.name or "",
            "工作地点": employee.garment_work_location_text or (employee.work_location_id.name if employee.work_location_id else ""),
            "工作时间": employee.garment_work_schedule_text or (employee.resource_calendar_id.name if employee.resource_calendar_id else ""),
            "工资类型": PAY_TYPE_LABELS.get(pay_rule.pay_type, "计时") if pay_rule else "计时",
            "pay_type": pay_rule.pay_type if pay_rule else "hourly",
            "时薪": pay_rule.hourly_rate if pay_rule else 0.0,
            "hourly_rate": pay_rule.hourly_rate if pay_rule else 0.0,
            "件薪": pay_rule.piece_rate if pay_rule else 0.0,
            "piece_rate": pay_rule.piece_rate if pay_rule else 0.0,
            "固定工资": pay_rule.fixed_salary if pay_rule else 0.0,
            "fixed_salary": pay_rule.fixed_salary if pay_rule else 0.0,
            "固定工资周期": "月" if pay_rule and pay_rule.fixed_salary_period == "monthly" else "天",
            "fixed_salary_period": pay_rule.fixed_salary_period if pay_rule else "daily",
        }

    def _get_default_attendance_rule(self):
        Rule = request.env["garment.attendance.rule"].sudo()
        rule = Rule.search([("name", "=", "Default Attendance Rule")], limit=1)
        if rule:
            return rule
        return Rule.create({
            "name": "Default Attendance Rule",
            "morning_start": "08:30",
            "morning_end": "12:30",
            "evening_start": "13:30",
            "evening_end": "21:30",
            "default_rounding": "floor",
        })

    def _attendance_rule_payload(self, rule):
        return {
            "id": rule.id,
            "morning_start": rule.morning_start,
            "morning_end": rule.morning_end,
            "evening_start": rule.evening_start,
            "evening_end": rule.evening_end,
            "default_rounding": rule.default_rounding,
            "取整规则": ROUNDING_LABELS.get(rule.default_rounding, rule.default_rounding),
            "deduction_per_late": rule.deduction_per_late,
            "deduction_per_early_leave": rule.deduction_per_early_leave,
        }

    def _date_range(self, work_date=None, start_date=None, end_date=None):
        if start_date or end_date:
            return start_date or end_date, end_date or start_date
        if work_date:
            return work_date, work_date
        return None, None

    def _date_domain(self, field_name, start_date=None, end_date=None, selected_dates=None):
        selected_dates = selected_dates or []
        if selected_dates:
            return [(field_name, "in", selected_dates)]
        if start_date and end_date:
            return [(field_name, ">=", start_date), (field_name, "<=", end_date)]
        return []

    def _wage_domain(self, start_date=None, end_date=None, wage_state="draft", selected_dates=None):
        domain = self._date_domain("work_date", start_date, end_date, selected_dates)
        if wage_state in ["draft", "待复核"]:
            domain.append(("review_state", "=", "draft"))
        elif wage_state in ["confirmed", "复核完成", "已复核"]:
            domain.append(("review_state", "=", "confirmed"))
        return domain

    def _attendance_payload(self, raw, wages=None, exceptions=None):
        exceptions = exceptions or request.env["garment.attendance.exception"].sudo()
        has_pending_exception = bool(exceptions.filtered(lambda exception: exception.raw_id.id == raw.id))
        has_wage = bool(request.env["garment.daily.wage"].sudo().search_count([
            ("employee_code", "=", raw.employee_code),
            ("work_date", "=", raw.work_date),
        ]))
        status = "异常" if has_pending_exception else ("已计算" if has_wage else "未处理")
        return {
            "id": raw.id,
            "日期": raw.work_date.isoformat() if raw.work_date else "",
            "员工ID": raw.employee_code,
            "姓名": raw.employee_name,
            "早班签到": self._display_attendance_time(raw.morning_check_in_raw),
            "早班签离": self._display_attendance_time(raw.morning_check_out_raw),
            "晚班签到": self._display_attendance_time(raw.evening_check_in_raw),
            "晚班签离": self._display_attendance_time(raw.evening_check_out_raw),
            "工资类型": PAY_TYPE_LABELS.get(raw.pay_type, raw.pay_type),
            "取整规则": ROUNDING_LABELS.get(raw.rounding, raw.rounding),
            "状态": status,
        }

    def _wage_group_payloads(self, wages, start_date=None, end_date=None, selected_dates=None):
        grouped = {}
        for wage in wages:
            grouped.setdefault(wage.employee_code, request.env["garment.daily.wage"].sudo())
            grouped[wage.employee_code] |= wage
        rows = []
        for employee_code, employee_wages in grouped.items():
            rows.append(self._wage_group_payload(employee_wages, start_date, end_date, selected_dates))
        return sorted(rows, key=lambda row: (row["员工ID"], row["日期"]), reverse=True)

    def _wage_group_payload(self, wages, start_date=None, end_date=None, selected_dates=None):
        first = wages[:1]
        details = [wage._get_detail_dict() for wage in wages]
        review_states = set(wages.mapped("review_state"))
        if review_states == {"confirmed"}:
            review_state = "复核完成"
        elif review_states == {"draft"}:
            review_state = "待复核"
        else:
            review_state = "部分复核"
        pay_types = sorted(set(PAY_TYPE_LABELS.get(wage.pay_type, wage.pay_type) for wage in wages))
        return {
            "id": "employee-%s" % (first.employee_code or first.employee_id.id),
            "wage_ids": wages.ids,
            "日期": self._date_selection_label(wages, start_date, end_date, selected_dates),
            "员工ID": first.employee_code,
            "姓名": first.employee_id.name,
            "工资类型": " / ".join(pay_types),
            "原始工时": round(sum(float(detail.get("原始工时") or wage.worked_hours or 0.0) for wage, detail in zip(wages, details)), 2),
            "出勤时长": round(sum(wage.worked_hours for wage in wages), 2),
            "计件数量": round(sum(wage.piece_quantity for wage in wages), 2),
            "迟到": sum(wage.late_count for wage in wages),
            "早退": sum(wage.early_leave_count for wage in wages),
            "扣款": self._format_money(sum(wage.deduction_amount for wage in wages)),
            "工资": self._format_money(sum(wage.total_wage for wage in wages)),
            "复核状态": review_state,
            "记录数": len(wages),
        }

    def _wage_payload(self, wage):
        detail = wage._get_detail_dict()
        return {
            "id": wage.id,
            "日期": wage.work_date.isoformat() if wage.work_date else "",
            "员工ID": wage.employee_code,
            "姓名": wage.employee_id.name,
            "工资类型": PAY_TYPE_LABELS.get(wage.pay_type, wage.pay_type),
            "原始工时": detail.get("原始工时", wage.worked_hours),
            "出勤时长": wage.worked_hours,
            "时薪": wage.hourly_rate,
            "件薪": wage.piece_rate,
            "计件数量": wage.piece_quantity,
            "迟到": wage.late_count,
            "早退": wage.early_leave_count,
            "扣款": self._format_money(wage.deduction_amount),
            "工资": self._format_money(wage.total_wage),
            "复核状态": "复核完成" if wage.review_state == "confirmed" else "待复核",
            "计算明细": wage.get_readable_detail(),
        }

    def _date_selection_label(self, records, start_date=None, end_date=None, selected_dates=None):
        selected_dates = selected_dates or []
        if selected_dates:
            dates = sorted(selected_dates)
            if len(dates) == 1:
                return dates[0]
            return "%s 至 %s" % (dates[0], dates[-1])
        if start_date and end_date:
            return "%s 至 %s" % (start_date, end_date)
        dates = sorted(record.work_date.isoformat() for record in records if record.work_date)
        if not dates:
            return ""
        if len(dates) == 1:
            return dates[0]
        return "%s 至 %s" % (dates[0], dates[-1])

    def _inventory_payload(self, item):
        category = self._clean_inventory_category(item.category) or item.category
        return {
            "id": item.id,
            "SKU": item.sku,
            "名称": item.name,
            "分类": category,
            "仓库": item.warehouse,
            "库存": item.quantity,
            "单价": self._format_money(item.unit_cost),
            "库存总值": self._format_money(item.quantity * item.unit_cost),
            "库存状态": INVENTORY_STATUS_LABELS.get(item.status, item.status),
            "低库存阈值": item.low_threshold,
            "供应商": item.supplier or "",
            "批次": item.batch_no or "",
            "工单": item.work_order or "",
        }

    def _warehouse_payload(self, warehouse):
        return {
            "id": warehouse.id,
            "编号": warehouse.code,
            "名称": warehouse.name,
            "联系人": warehouse.contact_name or "",
            "联系电话": warehouse.contact_phone or "",
            "联系地址": warehouse.address or "",
            "邮箱": warehouse.email or "",
            "邮编": warehouse.zip_code or "",
            "备注": warehouse.note or "",
            "默认仓库": bool(warehouse.is_default),
            "状态": "启用" if warehouse.active else "停用",
            "用途": {"both": "产品+进货", "product": "产品库存", "purchase": "进货库存"}.get(warehouse.usage, "产品+进货"),
            "usage": warehouse.usage,
            "active": bool(warehouse.active),
        }

    def _config_payload(self, option):
        return {
            "id": option.id,
            "类型": option.config_type,
            "名称": option.name,
            "排序": option.sequence,
            "状态": "启用" if option.active else "停用",
            "active": bool(option.active),
        }

    def _business_account_group_ids(self, role):
        group_xmlids = [
            "base.group_user",
            BUSINESS_ACCOUNT_ROLES[role][1],
        ]
        return [request.env.ref(xmlid).id for xmlid in group_xmlids]

    def _business_account_role(self, user):
        for role, (_label, xmlid) in BUSINESS_ACCOUNT_ROLES.items():
            if user.has_group(xmlid):
                return role
        return ""

    def _business_account_payload(self, user):
        role = self._business_account_role(user)
        return {
            "id": user.id,
            "名称": user.name,
            "登录名": user.login,
            "角色": BUSINESS_ACCOUNT_ROLES.get(role, ("", ""))[0],
            "role": role,
            "状态": "启用" if user.active else "停用",
            "active": bool(user.active),
        }

    def _business_account_payloads(self):
        Users = request.env["res.users"].sudo().with_context(active_test=False)
        role_groups = [request.env.ref(xmlid).id for _label, xmlid in BUSINESS_ACCOUNT_ROLES.values()]
        users = Users.search([("group_ids", "in", role_groups)], order="name")
        manager_group = request.env.ref("garment_attendance_pay.group_garment_manager")
        system_group = request.env.ref("base.group_system")
        business_users = users.filtered(lambda user: manager_group not in user.group_ids and system_group not in user.group_ids)
        return [self._business_account_payload(user) for user in business_users]

    def _permission_payloads(self):
        current = self._current_permission_flags()
        groups = [
            ("权限管理", "老板/管理员", "可维护系统设置、权限和全部业务数据"),
            ("员工考勤", "行政", "可维护员工管理、导入考勤、处理异常和发起工资计算"),
            ("工资复核", "财务", "可复核工资、导出工资表和查看员工薪资配置"),
            ("仓库管理", "仓管", "可维护产品库存、进货库存、出退货和库位"),
            ("只读查看", "主管/老板", "可查看经营首页和业务列表"),
        ]
        current["roles"] = [{"id": index + 1, "名称": name, "角色": role, "说明": note} for index, (name, role, note) in enumerate(groups)]
        return current

    def _current_permission_flags(self):
        user = request.env.user
        is_admin = user._is_admin() or user.has_group("base.group_system")
        manager = is_admin or user.has_group("garment_attendance_pay.group_garment_manager")
        attendance = manager or user.has_group("garment_attendance_pay.group_garment_attendance")
        payroll = manager or user.has_group("garment_attendance_pay.group_garment_payroll")
        warehouse = manager or user.has_group("garment_attendance_pay.group_garment_warehouse")
        readonly = manager or attendance or payroll or warehouse or user.has_group("garment_attendance_pay.group_garment_readonly")
        return {
            "can_read": bool(readonly),
            "can_manage_settings": bool(manager),
            "can_manage_employees": bool(manager or attendance),
            "can_manage_attendance": bool(attendance),
            "can_manage_payroll": bool(payroll),
            "can_manage_warehouse": bool(warehouse),
        }

    def _session_payload(self):
        return {
            "已登录": bool(request.env.user and request.env.user.id),
            "用户": request.env.user.name,
            "登录方式": "Odoo 账号登录",
            "校验方式": "每次页面和 API 请求都由 Odoo auth=user 校验 session",
            "过期处理": "session 过期后接口会返回 Odoo Session Expired，需要重新登录",
        }

    def _navigation_payload(self, permissions):
        navigation = ["首页"]
        if permissions.get("can_manage_employees"):
            navigation.append("员工管理")
        if permissions.get("can_manage_attendance"):
            navigation.append("考勤计算")
        if permissions.get("can_manage_payroll"):
            navigation.append("工资")
        if permissions.get("can_manage_warehouse"):
            navigation += ["产品库存", "进货库存", "库位管理"]
        if permissions.get("can_manage_settings"):
            navigation.append("系统设置")
        return navigation

    def _deny_unless(self, permission, label):
        permissions = self._current_permission_flags()
        key = {
            "settings": "can_manage_settings",
            "employees": "can_manage_employees",
            "attendance": "can_manage_attendance",
            "payroll": "can_manage_payroll",
            "warehouse": "can_manage_warehouse",
        }[permission]
        if permissions.get(key):
            return None
        return {"错误": "没有权限操作%s" % label}

    def _ensure_config_options(self):
        defaults = {
            "department": DEPARTMENT_OPTIONS,
            "job_type": JOB_TYPE_OPTIONS,
            "product_category": INVENTORY_CATEGORY_OPTIONS,
            "purchase_category": PURCHASE_CATEGORY_OPTIONS,
        }
        Config = request.env["garment.config.option"].sudo().with_context(active_test=False)
        for config_type, names in defaults.items():
            existing_names = set(Config.search([("config_type", "=", config_type)]).mapped("name"))
            for index, name in enumerate(names, start=1):
                if name not in existing_names:
                    Config.create({
                        "config_type": config_type,
                        "name": name,
                        "sequence": index * 10,
                        "active": True,
                    })

    def _config_options(self, config_type):
        return request.env["garment.config.option"].sudo().search([
            ("config_type", "=", config_type),
            ("active", "=", True),
        ], order="sequence, id")

    def _config_option_names(self, config_type):
        options = self._config_options(config_type)
        if not options:
            self._ensure_config_options()
            options = self._config_options(config_type)
        return options.mapped("name")

    def _apply_stock_document(self, document):
        item = document.item_id
        item.quantity += document.quantity if document.document_type == "sale_return" else -document.quantity
        item._refresh_stock_status()

    def _reverse_stock_document(self, document):
        item = document.item_id
        item.quantity += document.quantity if document.document_type == "sale_out" else -document.quantity
        item._refresh_stock_status()

    def _apply_purchase_document(self, document):
        item = document.item_id
        item.quantity += document.quantity if document.document_type == "purchase_in" else -document.quantity
        item._refresh_stock_status()

    def _reverse_purchase_document(self, document):
        item = document.item_id
        item.quantity += document.quantity if document.document_type == "purchase_return" else -document.quantity
        item._refresh_stock_status()

    def _stock_document_payload(self, document):
        return {
            "id": document.id,
            "业务日期": document.business_date.isoformat() if document.business_date else "",
            "单据类型": STOCK_DOCUMENT_TYPE_LABELS.get(document.document_type, document.document_type),
            "document_type": document.document_type,
            "单据编号": document.document_no,
            "关联订单号": document.related_order_no or "",
            "往来单位": document.supplier_name,
            "商品类型": PRODUCT_KIND_LABELS.get(document.product_kind, document.product_kind),
            "出退货商品": document.item_id.name,
            "进退货商品": document.item_id.name,
            "SKU": document.item_id.sku,
            "仓库": document.warehouse_id.name or document.item_id.warehouse,
            "数量": document.quantity,
            "单价": self._format_money(document.unit_price),
            "折扣金额": self._format_money(document.discount_amount),
            "应付金额": self._format_money(document.payable_amount),
            "实付金额": self._format_money(document.paid_amount),
            "本单欠款": self._format_money(document.accumulated_debt),
            "结算方式": PAYMENT_METHOD_LABELS.get(document.payment_method, document.payment_method),
            "需要发票": "是" if document.need_invoice else "否",
            "备注": document.note or "",
        }

    def _purchase_item_payload(self, item):
        return {
            "id": item.id,
            "SKU": item.sku,
            "名称": item.name,
            "分类": item.category,
            "仓库": item.warehouse,
            "库存": item.quantity,
            "单价": self._format_money(item.unit_cost),
            "库存总值": self._format_money(item.quantity * item.unit_cost),
            "库存状态": INVENTORY_STATUS_LABELS.get(item.status, item.status),
            "低库存阈值": item.low_threshold,
            "供应商": item.supplier or "",
        }

    def _purchase_document_payload(self, document):
        return {
            "id": document.id,
            "业务日期": document.business_date.isoformat() if document.business_date else "",
            "单据类型": PURCHASE_DOCUMENT_TYPE_LABELS.get(document.document_type, document.document_type),
            "document_type": document.document_type,
            "单据编号": document.document_no,
            "关联订单号": document.related_order_no or "",
            "供应商名称": document.supplier_name,
            "商品类型": PRODUCT_KIND_LABELS.get(document.product_kind, document.product_kind),
            "进退货商品": document.item_id.name,
            "SKU": document.item_id.sku,
            "仓库": document.warehouse_id.name or document.item_id.warehouse,
            "数量": document.quantity,
            "单价": self._format_money(document.unit_price),
            "折扣金额": self._format_money(document.discount_amount),
            "应付金额": self._format_money(document.payable_amount),
            "实付金额": self._format_money(document.paid_amount),
            "本单欠款": self._format_money(document.accumulated_debt),
            "结算方式": PAYMENT_METHOD_LABELS.get(document.payment_method, document.payment_method),
            "需要发票": "是" if document.need_invoice else "否",
            "备注": document.note or "",
        }

    def _exception_payload(self, exception):
        raw = exception.raw_id
        return {
            "id": exception.id,
            "raw_id": raw.id if raw else False,
            "日期": exception.work_date.isoformat() if exception.work_date else "",
            "员工ID": exception.employee_code or "",
            "姓名": exception.employee_name or "",
            "早班签到": self._display_attendance_time(raw.morning_check_in_raw) if raw else "",
            "早班签离": self._display_attendance_time(raw.morning_check_out_raw) if raw else "",
            "晚班签到": self._display_attendance_time(raw.evening_check_in_raw) if raw else "",
            "晚班签离": self._display_attendance_time(raw.evening_check_out_raw) if raw else "",
            "异常类型": exception.exception_type,
            "说明": exception.message,
            "状态": exception.状态,
        }

    def _inventory_move_payload(self, move):
        labels = {
            "in": "入库",
            "out": "出库",
            "adjust": "盘点调整",
            "production_issue": "工单领料",
            "scrap": "报废",
            "finished_in": "成品入库",
        }
        return {
            "id": move.id,
            "日期": move.move_date.isoformat() if move.move_date else "",
            "SKU": move.item_id.sku,
            "名称": move.item_id.name,
            "类型": labels.get(move.move_type, move.move_type),
            "数量": move.quantity,
            "单号": move.reference or "",
        }

    def _purchase_move_payload(self, move):
        payload = self._inventory_move_payload(move)
        return payload

    def _next_stock_document_no(self, document_type):
        prefix = "CK" if document_type == "sale_out" else "XT"
        today = datetime.now().strftime("%Y%m%d")
        count = request.env["garment.stock.document"].sudo().search_count([
            ("document_no", "like", "%s%s" % (prefix, today)),
        ])
        return "%s%s%04d" % (prefix, today, count + 1)

    def _next_purchase_document_no(self, document_type):
        prefix = "JH" if document_type == "purchase_in" else "TH"
        today = datetime.now().strftime("%Y%m%d")
        count = request.env["garment.purchase.document"].sudo().search_count([
            ("document_no", "like", "%s%s" % (prefix, today)),
        ])
        return "%s%s%04d" % (prefix, today, count + 1)

    def _finance_summary_payload(self, inventory_items):
        inventory_total = sum(item.quantity * item.unit_cost for item in inventory_items)
        account_balance = 0.0
        receivable_amount = 0.0
        payable_amount = 0.0
        total_assets = account_balance + inventory_total + receivable_amount - payable_amount
        return {
            "总资产": self._format_money(total_assets),
            "账户余额": self._format_money(account_balance),
            "库存总额": self._format_money(inventory_total),
            "应收欠款": self._format_money(receivable_amount),
            "应付欠款": self._format_money(payable_amount),
        }

    def _inventory_analysis_payload(self, inventory_items, today):
        month_start = today.replace(day=1)
        month_moves = request.env["garment.inventory.move"].sudo().search([
            ("move_date", ">=", month_start),
            ("move_date", "<=", today),
        ])
        outbound_moves = month_moves.filtered(lambda move: move.move_type in ["out", "production_issue", "scrap"])
        outbound_quantity = sum(move.quantity for move in outbound_moves)
        outbound_amount = sum(move.quantity * move.item_id.unit_cost for move in outbound_moves)
        overstock_items = inventory_items.filtered(
            lambda item: item.quantity > max((item.low_threshold or 10.0) * 3, 100)
        )
        overstock_quantity = sum(item.quantity for item in overstock_items)
        overstock_amount = sum(item.quantity * item.unit_cost for item in overstock_items)
        return {
            "本期出库数量": self._format_quantity(outbound_quantity),
            "本期出库金额": self._format_money(outbound_amount),
            "积压数量": self._format_quantity(overstock_quantity),
            "资金占用": self._format_money(overstock_amount),
            "周转较上期": "持平",
            "积压较上期": "持平",
            "收支趋势状态": "暂无数据",
        }

    def _format_money(self, amount):
        return "¥{:,.2f}".format(amount or 0.0)

    def _format_quantity(self, quantity):
        quantity = quantity or 0.0
        if float(quantity).is_integer():
            return str(int(quantity))
        return "{:,.2f}".format(quantity)

    def _parse_number(self, value):
        text = str(value or "0")
        number = "".join(char for char in text if char.isdigit() or char == ".")
        return float(number or 0.0)

    def _parse_active(self, values):
        if "active" in values:
            active = values.get("active")
            if isinstance(active, str):
                return active.lower() not in ("false", "0", "停用", "disabled")
            return bool(active)
        status = values.get("状态")
        if status:
            return status != "停用"
        return not bool(values.get("disabled") or values.get("停用"))

    def _parse_pay_type(self, value):
        if value in ["piece", "计件", "是"]:
            return "piece"
        if value in ["fixed", "固定工资", "固定"]:
            return "fixed"
        return "hourly"

    def _parse_rounding(self, value):
        if value in ["ceil", "向上取整", "上取整"]:
            return "ceil"
        if value in ["none", "不取整"]:
            return "none"
        return "floor"

    def _clean_inventory_category(self, value):
        category = str(value or "").strip()
        category = INVENTORY_CATEGORY_ALIASES.get(category, category)
        return category if category in self._config_option_names("product_category") else ""

    def _clean_purchase_category(self, value):
        category = str(value or "").strip()
        return category if category in self._config_option_names("purchase_category") else ""

    def _clean_inventory_warehouse(self, value, usage="both"):
        warehouse_name = str(value or "").strip()
        Warehouse = request.env["garment.warehouse.location"].sudo()
        usage_domain = [("usage", "in", ["both", usage])] if usage in ("product", "purchase") else []
        if not warehouse_name:
            warehouse = Warehouse.search([("is_default", "=", True), ("active", "=", True)] + usage_domain, limit=1)
            return warehouse.name if warehouse else ""
        warehouse = Warehouse.search([
            ("active", "=", True),
            *usage_domain,
            "|",
            ("name", "=", warehouse_name),
            ("code", "=", warehouse_name),
        ], limit=1)
        return warehouse.name if warehouse else ""

    def _attendance_time_value(self, value, work_date):
        if not value:
            return value
        text = str(value).strip()
        if "-" in text:
            return text
        date_text = self._normalize_date_text(work_date)
        if not date_text:
            return text
        return "%s-%s" % (date_text, text.replace(":", "."))

    def _create_raw_attendance_from_dirty_row(self, row):
        employee_code = str(row.get("employee_code") or "").strip() or "UNKNOWN"
        employee_name = str(row.get("name") or "").strip() or "未知员工"
        employee = request.env["hr.employee"].sudo().search([("barcode", "=", employee_code)], limit=1)
        if not employee:
            employee = request.env["hr.employee"].sudo().create({"name": employee_name, "barcode": employee_code})
        work_date = self._work_date_from_attendance_row(row)
        self._clear_attendance_result(employee_code, work_date)
        raw = request.env["garment.attendance.raw"].sudo().search([
            ("employee_code", "=", employee_code),
            ("work_date", "=", work_date),
        ], limit=1)
        values = {
            "employee_id": employee.id,
            "employee_name": employee_name,
            "employee_code": employee_code,
            "work_date": work_date,
            "morning_check_in_raw": row.get("morning_check_in"),
            "morning_check_out_raw": row.get("morning_check_out"),
            "evening_check_in_raw": row.get("evening_check_in"),
            "evening_check_out_raw": row.get("evening_check_out"),
            "pay_type": row.get("pay_type") or "hourly",
            "hourly_rate": row.get("hourly_rate") or 0,
            "piece_rate": row.get("piece_rate") or 0,
            "piece_quantity": row.get("piece_quantity") or 0,
            "rounding": row.get("rounding") or "floor",
        }
        if raw:
            raw.write(values)
        else:
            request.env["garment.attendance.raw"].sudo().create(values)

    def _upsert_imported_raw(self, row):
        employee_code = str(row.get("employee_code") or "").strip()
        employee_name = str(row.get("name") or "").strip()
        if not employee_code:
            raise ValueError("employee_code is required")
        if not employee_name:
            raise ValueError("name is required")
        work_date = self._work_date_from_attendance_row(row)
        employee = request.env["hr.employee"].sudo().search([("barcode", "=", employee_code)], limit=1)
        if not employee:
            employee = request.env["hr.employee"].sudo().create({"name": employee_name, "barcode": employee_code})
        elif employee.name != employee_name:
            employee.write({"name": employee_name})
        self._clear_attendance_result(employee_code, work_date)
        pay_rule = request.env["garment.pay.rule"].sudo().search([("employee_code", "=", employee_code), ("active", "=", True)], limit=1)
        values = {
            "employee_id": employee.id,
            "employee_name": employee_name,
            "employee_code": employee_code,
            "work_date": work_date,
            "morning_check_in_raw": row.get("morning_check_in"),
            "morning_check_out_raw": row.get("morning_check_out"),
            "evening_check_in_raw": row.get("evening_check_in"),
            "evening_check_out_raw": row.get("evening_check_out"),
            "pay_type": row.get("pay_type") or (pay_rule.pay_type if pay_rule else "hourly"),
            "hourly_rate": row.get("hourly_rate") or (pay_rule.hourly_rate if pay_rule else 0),
            "piece_rate": row.get("piece_rate") or (pay_rule.piece_rate if pay_rule else 0),
            "piece_quantity": row.get("piece_quantity") or 0,
            "rounding": row.get("rounding") or (pay_rule.default_rounding if pay_rule else "floor"),
        }
        Raw = request.env["garment.attendance.raw"].sudo()
        raw = Raw.search([("employee_code", "=", employee_code), ("work_date", "=", work_date)], limit=1)
        if raw:
            raw.write(values)
            return raw
        return Raw.create(values)

    def _clear_attendance_result(self, employee_code, work_date):
        request.env["garment.daily.wage"].sudo().search([
            ("employee_code", "=", employee_code),
            ("work_date", "=", work_date),
        ]).unlink()
        request.env["garment.attendance.exception"].sudo().search([
            ("employee_code", "=", employee_code),
            ("work_date", "=", work_date),
            ("状态", "=", "待处理"),
        ]).unlink()

    def _work_date_from_attendance_row(self, row):
        date_text = self._normalize_date_text(row.get("work_date") or row.get("日期") or row.get("date"))
        if date_text:
            return datetime.strptime(date_text, "%Y%m%d").date()
        for value in [row.get("morning_check_in"), row.get("morning_check_out"), row.get("evening_check_in"), row.get("evening_check_out")]:
            text = str(value or "")
            if "-" in text:
                date_text = text.split("-", 1)[0]
                if re.match(r"^\d{8}$", date_text):
                    return datetime.strptime(date_text, "%Y%m%d").date()
        return datetime.today().date()

    def _normalize_date_text(self, value):
        if not value:
            return ""
        text = str(value).strip()
        if re.match(r"^\d{8}$", text):
            return text
        if re.match(r"^\d{4}-\d{2}-\d{2}$", text):
            return text.replace("-", "")
        return ""

    def _display_attendance_time(self, value):
        if not value:
            return ""
        text = str(value).strip()
        match = LEGACY_TIME_RE.match(text)
        if match:
            return "%02d:%02d" % (int(match.group(1)), int(match.group(2)))
        if "." in text and "-" not in text:
            hour, minute = text.split(".", 1)
            return "%02d:%02d" % (int(hour), int(minute)) if hour.isdigit() and minute.isdigit() else text
        return text

    def _is_clean_business_text(self, value):
        return bool(value) and not any("A" <= char <= "Z" or "a" <= char <= "z" for char in value)

    def _attendance_exception_messages(self, raw, seen):
        messages = []
        key = (raw.employee_code, raw.work_date)
        if key in seen:
            messages.append(("重复记录", "同一员工同一天存在多条考勤记录"))
        seen.add(key)
        if not raw.employee_code:
            messages.append(("缺员工编号", "员工ID为空，无法匹配工资规则"))
        if not self._is_clean_business_text(raw.employee_name):
            messages.append(("姓名异常", "姓名为空或包含非中文业务字符"))
        required_fields = [
            raw.morning_check_in_raw,
            raw.morning_check_out_raw,
            raw.evening_check_in_raw,
            raw.evening_check_out_raw,
        ]
        if any(not value for value in required_fields):
            messages.append(("缺打卡", "存在未填写的签到或签离时间"))
        if any(value and not self._is_valid_attendance_time(raw.work_date, value) for value in required_fields):
            messages.append(("时间格式错误", "打卡时间需要使用 HH:MM，且小时 0-23、分钟 0-59"))
        pay_rule = request.env["garment.pay.rule"].sudo().search([("employee_code", "=", raw.employee_code), ("active", "=", True)], limit=1)
        if raw.employee_code and not pay_rule and not raw.hourly_rate and not raw.piece_rate:
            messages.append(("缺工资规则", "未找到该员工有效工资规则"))
        return messages

    def _is_valid_attendance_time(self, work_date, value):
        text = str(value or "").strip()
        if LEGACY_TIME_RE.match(text):
            hour, minute = LEGACY_TIME_RE.match(text).groups()
        elif TIME_ONLY_RE.match(text):
            hour, minute = text.split(":", 1)
        elif "." in text and "-" not in text:
            parts = text.split(".", 1)
            if len(parts) != 2:
                return False
            hour, minute = parts
        else:
            return False
        if not str(hour).isdigit() or not str(minute).isdigit():
            return False
        return 0 <= int(hour) <= 23 and 0 <= int(minute) <= 59
