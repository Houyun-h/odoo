import json

from odoo import _, api, fields, models


ROUNDING_SELECTION = [
    ("none", "No Rounding"),
    ("floor", "Round Down"),
    ("ceil", "Round Up"),
]

PAY_TYPE_SELECTION = [
    ("hourly", "Hourly"),
    ("piece", "Piece"),
    ("fixed", "Fixed Salary"),
]

FIXED_SALARY_PERIOD_SELECTION = [
    ("daily", "Daily"),
    ("monthly", "Monthly"),
]

INVENTORY_STATUS_SELECTION = [
    ("normal", "Normal"),
    ("low", "Low Stock"),
    ("blocked", "Blocked"),
]

INVENTORY_MOVE_TYPE_SELECTION = [
    ("in", "In"),
    ("out", "Out"),
    ("adjust", "Adjust"),
    ("production_issue", "Production Issue"),
    ("scrap", "Scrap"),
    ("finished_in", "Finished In"),
]

STOCK_DOCUMENT_TYPE_SELECTION = [
    ("sale_out", "Sale Out"),
    ("sale_return", "Sale Return"),
]

PURCHASE_DOCUMENT_TYPE_SELECTION = [
    ("purchase_in", "Purchase In"),
    ("purchase_return", "Purchase Return"),
]

PAYMENT_METHOD_SELECTION = [
    ("cash", "Cash"),
    ("bank", "Bank Transfer"),
    ("wechat", "WeChat Pay"),
    ("alipay", "Alipay"),
    ("credit", "Credit"),
]

CONFIG_TYPE_SELECTION = [
    ("department", "Department"),
    ("job_type", "Job Type"),
    ("product_category", "Product Inventory Category"),
    ("purchase_category", "Purchase Inventory Category"),
]

WAREHOUSE_USAGE_SELECTION = [
    ("both", "Product and Purchase"),
    ("product", "Product Inventory"),
    ("purchase", "Purchase Inventory"),
]


class GarmentConfigOption(models.Model):
    _name = "garment.config.option"
    _description = "Garment ERP Configuration Option"
    _order = "config_type, sequence, id"

    config_type = fields.Selection(CONFIG_TYPE_SELECTION, required=True, index=True)
    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    garment_entry_date = fields.Date(string="Garment Entry Date")
    garment_grade = fields.Char(string="Garment Grade")
    garment_address_text = fields.Char(string="Garment Address")
    garment_work_location_text = fields.Char(string="Garment Work Location")
    garment_work_schedule_text = fields.Char(string="Garment Work Schedule")


class GarmentAttendanceRule(models.Model):
    _name = "garment.attendance.rule"
    _description = "Garment Attendance Rule"

    name = fields.Char(required=True, default="Default Attendance Rule")
    active = fields.Boolean(default=True)
    morning_start = fields.Char(required=True, default="08:30")
    morning_end = fields.Char(required=True, default="12:30")
    evening_start = fields.Char(required=True, default="13:30")
    evening_end = fields.Char(required=True, default="21:30")
    default_rounding = fields.Selection(ROUNDING_SELECTION, default="none", required=True)
    deduction_per_late = fields.Float(default=0.0)
    deduction_per_early_leave = fields.Float(default=0.0)


class GarmentPayRule(models.Model):
    _name = "garment.pay.rule"
    _description = "Garment Pay Rule"

    employee_id = fields.Many2one("hr.employee", required=True, ondelete="cascade")
    employee_code = fields.Char(required=True, index=True)
    pay_type = fields.Selection(PAY_TYPE_SELECTION, default="hourly", required=True)
    hourly_rate = fields.Float(default=0.0)
    piece_rate = fields.Float(default=0.0)
    fixed_salary = fields.Float(default=0.0)
    fixed_salary_period = fields.Selection(FIXED_SALARY_PERIOD_SELECTION, default="daily", required=True)
    default_rounding = fields.Selection(ROUNDING_SELECTION, default="none", required=True)
    deduction_per_late = fields.Float(default=0.0)
    deduction_per_early_leave = fields.Float(default=0.0)
    active = fields.Boolean(default=True)


class GarmentAttendanceRaw(models.Model):
    _name = "garment.attendance.raw"
    _description = "Garment Raw Attendance"

    employee_id = fields.Many2one("hr.employee", required=True, ondelete="cascade")
    employee_name = fields.Char(required=True)
    employee_code = fields.Char(required=True, index=True)
    work_date = fields.Date(required=True, index=True)
    morning_check_in_raw = fields.Char()
    morning_check_out_raw = fields.Char()
    evening_check_in_raw = fields.Char()
    evening_check_out_raw = fields.Char()
    pay_type = fields.Selection(PAY_TYPE_SELECTION, default="hourly", required=True)
    hourly_rate = fields.Float(default=0.0)
    piece_rate = fields.Float(default=0.0)
    piece_quantity = fields.Float(default=0.0)
    rounding = fields.Selection(ROUNDING_SELECTION, default="none", required=True)
    payload_json = fields.Text()

    @api.onchange("employee_id")
    def _onchange_employee_id(self):
        for raw in self:
            if raw.employee_id:
                raw.employee_name = raw.employee_id.name
                raw.employee_code = raw.employee_id.barcode or raw.employee_code

    def action_compute_wage(self):
        result = self.env["garment.attendance.upload.service"].upload_records({
            "records": [raw._prepare_upload_record() for raw in self],
        })
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Wage Calculation"),
                "message": _("Computed wages for %(count)s attendance record(s).", count=result["count"]),
                "type": "success",
                "sticky": False,
            },
        }

    def _prepare_upload_record(self):
        self.ensure_one()
        return {
            "name": self.employee_name or self.employee_id.name,
            "employee_code": self.employee_code or self.employee_id.barcode,
            "_from_raw": True,
            "morning_check_in": self.morning_check_in_raw,
            "morning_check_out": self.morning_check_out_raw,
            "evening_check_in": self.evening_check_in_raw,
            "evening_check_out": self.evening_check_out_raw,
            "pay_type": self.pay_type,
            "hourly_rate": self.hourly_rate,
            "piece_rate": self.piece_rate,
            "piece_quantity": self.piece_quantity,
            "rounding": self.rounding,
        }


class GarmentDailyWage(models.Model):
    _name = "garment.daily.wage"
    _description = "Garment Daily Wage"

    employee_id = fields.Many2one("hr.employee", required=True, ondelete="cascade")
    employee_code = fields.Char(required=True, index=True)
    work_date = fields.Date(required=True, index=True)
    pay_type = fields.Selection(PAY_TYPE_SELECTION, default="hourly", required=True)
    rounding = fields.Selection(ROUNDING_SELECTION, default="none", required=True)
    worked_hours = fields.Float(default=0.0)
    hourly_rate = fields.Float(default=0.0)
    piece_quantity = fields.Float(default=0.0)
    piece_rate = fields.Float(default=0.0)
    piece_wage = fields.Float(default=0.0)
    late_count = fields.Integer(default=0)
    early_leave_count = fields.Integer(default=0)
    deduction_amount = fields.Float(default=0.0)
    total_wage = fields.Float(default=0.0)
    detail_json = fields.Text()
    review_state = fields.Selection([
        ("draft", "Draft"),
        ("confirmed", "Confirmed"),
    ], default="draft", required=True)

    def action_get_wage_payload(self):
        self.ensure_one()
        return {
            "employee_code": self.employee_code,
            "employee_name": self.employee_id.name,
            "work_date": self.work_date.isoformat() if self.work_date else False,
            "pay_type": self.pay_type,
            "rounding": self.rounding,
            "worked_hours": self.worked_hours,
            "hourly_rate": self.hourly_rate,
            "piece_quantity": self.piece_quantity,
            "piece_rate": self.piece_rate,
            "late_count": self.late_count,
            "early_leave_count": self.early_leave_count,
            "deduction_amount": self.deduction_amount,
            "total_wage": self.total_wage,
        }

    def action_show_wage_payload(self):
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Wage Calculation Result"),
                "message": _("Total wage: %(amount).2f", amount=self.total_wage),
                "type": "success",
                "sticky": False,
            },
        }

    def action_confirm_wage(self):
        self.write({"review_state": "confirmed"})

    def _get_detail_dict(self):
        self.ensure_one()
        if not self.detail_json:
            return {}
        return json.loads(self.detail_json)

    def get_readable_detail(self):
        self.ensure_one()
        detail = self._get_detail_dict()
        if not detail:
            return ""
        lines = [
            "原始工时：%s" % detail.get("原始工时", detail.get("worked_hours_raw", "")),
            "取整后工时：%s" % detail.get("取整后工时", self.worked_hours),
            "时薪：%s" % detail.get("时薪", self.hourly_rate),
            "件薪：%s" % detail.get("件薪", self.piece_rate),
            "迟到次数：%s" % detail.get("迟到次数", self.late_count),
            "早退次数：%s" % detail.get("早退次数", self.early_leave_count),
            "扣款金额：%s" % detail.get("扣款金额", self.deduction_amount),
            "最终工资：%s" % detail.get("最终工资", self.total_wage),
        ]
        return "\n".join(lines)


class GarmentInventoryItem(models.Model):
    _name = "garment.inventory.item"
    _description = "Garment Inventory Item"

    sku = fields.Char(required=True, index=True)
    name = fields.Char(required=True)
    category = fields.Char(default="未分类")
    warehouse = fields.Char(default="主仓")
    quantity = fields.Float(default=0.0)
    unit_cost = fields.Float(default=0.0)
    low_threshold = fields.Float(default=10.0)
    supplier = fields.Char()
    batch_no = fields.Char()
    work_order = fields.Char()
    status = fields.Selection(INVENTORY_STATUS_SELECTION, default="normal", required=True)
    active = fields.Boolean(default=True)

    def action_open_inventory_app(self):
        return {
            "type": "ir.actions.act_url",
            "url": "/garment/app#warehouse",
            "target": "self",
        }

    def _refresh_stock_status(self):
        for item in self:
            threshold = item.low_threshold or 10.0
            if item.quantity <= threshold:
                item.status = "low"
            elif item.status == "low" and item.quantity > threshold:
                item.status = "normal"


class GarmentWarehouseLocation(models.Model):
    _name = "garment.warehouse.location"
    _description = "Garment Warehouse Location"
    _order = "is_default desc, code"

    code = fields.Char(required=True, index=True)
    name = fields.Char(required=True)
    contact_name = fields.Char()
    contact_phone = fields.Char()
    address = fields.Text()
    email = fields.Char()
    zip_code = fields.Char()
    note = fields.Text()
    is_default = fields.Boolean(default=False)
    usage = fields.Selection(WAREHOUSE_USAGE_SELECTION, default="both", required=True)
    active = fields.Boolean(default=True)


class GarmentStockDocument(models.Model):
    _name = "garment.stock.document"
    _description = "Garment Product Outbound and Return Document"
    _order = "business_date desc, id desc"

    document_type = fields.Selection(STOCK_DOCUMENT_TYPE_SELECTION, required=True, default="sale_out")
    business_date = fields.Date(default=fields.Date.context_today, required=True)
    document_no = fields.Char(required=True, index=True)
    related_order_no = fields.Char()
    supplier_name = fields.Char(required=True)
    item_id = fields.Many2one("garment.inventory.item", required=True, ondelete="restrict")
    warehouse_id = fields.Many2one("garment.warehouse.location", ondelete="restrict")
    product_kind = fields.Selection([
        ("order", "Order"),
        ("main_material", "Main Material"),
        ("accessory", "Accessory"),
        ("purchase", "Purchase"),
    ], default="purchase", required=True)
    quantity = fields.Float(required=True, default=0.0)
    unit_price = fields.Float(default=0.0)
    discount_amount = fields.Float(default=0.0)
    paid_amount = fields.Float(default=0.0)
    payable_amount = fields.Float(default=0.0)
    accumulated_debt = fields.Float(default=0.0)
    payment_method = fields.Selection(PAYMENT_METHOD_SELECTION, default="cash", required=True)
    need_invoice = fields.Boolean(default=False)
    note = fields.Text()


class GarmentPurchaseItem(models.Model):
    _name = "garment.purchase.item"
    _description = "Garment Purchase Inventory Item"

    sku = fields.Char(required=True, index=True)
    name = fields.Char(required=True)
    category = fields.Char(default="主料")
    warehouse = fields.Char(default="默认仓库")
    quantity = fields.Float(default=0.0)
    unit_cost = fields.Float(default=0.0)
    low_threshold = fields.Float(default=10.0)
    supplier = fields.Char()
    status = fields.Selection(INVENTORY_STATUS_SELECTION, default="normal", required=True)
    active = fields.Boolean(default=True)

    def _refresh_stock_status(self):
        for item in self:
            threshold = item.low_threshold or 10.0
            if item.quantity <= threshold:
                item.status = "low"
            elif item.status == "low" and item.quantity > threshold:
                item.status = "normal"


class GarmentPurchaseDocument(models.Model):
    _name = "garment.purchase.document"
    _description = "Garment Purchase Inventory Inbound and Return Document"
    _order = "business_date desc, id desc"

    document_type = fields.Selection(PURCHASE_DOCUMENT_TYPE_SELECTION, required=True, default="purchase_in")
    business_date = fields.Date(default=fields.Date.context_today, required=True)
    document_no = fields.Char(required=True, index=True)
    related_order_no = fields.Char()
    supplier_name = fields.Char(required=True)
    item_id = fields.Many2one("garment.purchase.item", required=True, ondelete="restrict")
    warehouse_id = fields.Many2one("garment.warehouse.location", ondelete="restrict")
    product_kind = fields.Selection([
        ("main_material", "Main Material"),
        ("accessory", "Accessory"),
        ("fabric", "Fabric"),
        ("purchase", "Purchase"),
    ], default="purchase", required=True)
    quantity = fields.Float(required=True, default=0.0)
    unit_price = fields.Float(default=0.0)
    discount_amount = fields.Float(default=0.0)
    paid_amount = fields.Float(default=0.0)
    payable_amount = fields.Float(default=0.0)
    accumulated_debt = fields.Float(default=0.0)
    payment_method = fields.Selection(PAYMENT_METHOD_SELECTION, default="cash", required=True)
    need_invoice = fields.Boolean(default=False)
    note = fields.Text()


class GarmentPurchaseMove(models.Model):
    _name = "garment.purchase.move"
    _description = "Garment Purchase Inventory Movement"
    _order = "move_date desc, id desc"

    item_id = fields.Many2one("garment.purchase.item", required=True, ondelete="cascade")
    move_type = fields.Selection(INVENTORY_MOVE_TYPE_SELECTION, required=True)
    quantity = fields.Float(required=True)
    reference = fields.Char()
    move_date = fields.Date(default=fields.Date.context_today, required=True)
    note = fields.Text()


class GarmentInventoryMove(models.Model):
    _name = "garment.inventory.move"
    _description = "Garment Inventory Movement"
    _order = "move_date desc, id desc"

    item_id = fields.Many2one("garment.inventory.item", required=True, ondelete="cascade")
    move_type = fields.Selection(INVENTORY_MOVE_TYPE_SELECTION, required=True)
    quantity = fields.Float(required=True)
    reference = fields.Char()
    move_date = fields.Date(default=fields.Date.context_today, required=True)
    note = fields.Text()


class GarmentAttendanceException(models.Model):
    _name = "garment.attendance.exception"
    _description = "Garment Attendance Exception"
    _order = "work_date desc, id desc"

    raw_id = fields.Many2one("garment.attendance.raw", ondelete="cascade")
    employee_code = fields.Char()
    employee_name = fields.Char()
    work_date = fields.Date()
    exception_type = fields.Char(required=True)
    message = fields.Char(required=True)
    状态 = fields.Selection([
        ("待处理", "待处理"),
        ("已处理", "已处理"),
    ], default="待处理", required=True)
