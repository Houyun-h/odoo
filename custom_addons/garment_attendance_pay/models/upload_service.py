import json
import math
import re
from calendar import monthrange
from datetime import datetime, time

from odoo import api, models


ATTENDANCE_TIME_RE = re.compile(r"^(?P<date>\d{8})-(?P<hour>\d{1,2})\.(?P<minute>\d{1,2})$")


class GarmentAttendanceUploadService(models.AbstractModel):
    _name = "garment.attendance.upload.service"
    _description = "Garment Attendance Upload Service"

    @api.model
    def upload_records(self, payload):
        payload = payload or {}
        rule = self._get_or_create_rule(payload.get("rule") or {})
        wages = []
        for record in payload.get("records") or []:
            wages.append(self._process_record(record, rule))
        return {
            "count": len(wages),
            "wage_ids": [wage.id for wage in wages],
            "wages": [self._serialize_wage(wage) for wage in wages],
        }

    @api.model
    def compute_wage(self, employee_code, work_date):
        wage = self.env["garment.daily.wage"].search([
            ("employee_code", "=", employee_code),
            ("work_date", "=", work_date),
        ], limit=1)
        if not wage:
            return {"found": False}
        return self._serialize_wage(wage)

    def _process_record(self, record, rule):
        employee_code = str(record.get("employee_code") or "").strip()
        employee_name = str(record.get("name") or record.get("employee_name") or "").strip()
        if not employee_code:
            raise ValueError("employee_code is required")
        if not employee_name:
            raise ValueError("name is required")

        parsed = self._parse_record_times(record)
        work_date = parsed["morning_check_in"].date()
        self._validate_same_day(parsed, work_date)

        employee = self._get_or_create_employee(employee_code, employee_name)
        pay_rule = self._get_or_create_pay_rule(employee, employee_code, record)
        raw = self._upsert_raw(record, employee, employee_name, employee_code, work_date, pay_rule)
        return self._upsert_wage(record, rule, pay_rule, raw, parsed, employee, employee_code, work_date)

    def _get_or_create_rule(self, rule_values):
        rule_values = rule_values or {}
        Rule = self.env["garment.attendance.rule"].sudo()
        name = rule_values.get("name") or "Default Attendance Rule"
        rule = Rule.search([("name", "=", name)], limit=1)
        if rule and not rule_values:
            return rule
        vals = {
            "name": name,
            "morning_start": rule_values.get("morning_start") or "08:30",
            "morning_end": rule_values.get("morning_end") or "12:30",
            "evening_start": rule_values.get("evening_start") or "13:30",
            "evening_end": rule_values.get("evening_end") or "21:30",
            "default_rounding": rule_values.get("rounding") or rule_values.get("default_rounding") or "none",
            "deduction_per_late": float(rule_values.get("deduction_per_late") or 0.0),
            "deduction_per_early_leave": float(rule_values.get("deduction_per_early_leave") or 0.0),
        }
        if rule:
            rule.write(vals)
            return rule
        return Rule.create(vals)

    def _get_or_create_employee(self, employee_code, employee_name):
        Employee = self.env["hr.employee"].sudo().with_context(active_test=False)
        employee = Employee.search([("barcode", "=", employee_code)], limit=1)
        if employee:
            if employee.name != employee_name:
                employee.write({"name": employee_name})
            return employee
        return Employee.create({"name": employee_name, "barcode": employee_code})

    def _get_or_create_pay_rule(self, employee, employee_code, record):
        PayRule = self.env["garment.pay.rule"].sudo()
        pay_rule = PayRule.search([
            ("employee_id", "=", employee.id),
            ("employee_code", "=", employee_code),
            ("active", "=", True),
        ], limit=1)
        if not pay_rule:
            pay_rule = PayRule.search([("employee_code", "=", employee_code), ("active", "=", True)], limit=1)
        if pay_rule and record.get("_from_raw"):
            return pay_rule
        if pay_rule and not self._record_has_pay_values(record):
            return pay_rule
        vals = {
            "employee_id": employee.id,
            "employee_code": employee_code,
            "pay_type": record.get("pay_type") or (pay_rule.pay_type if pay_rule else ("piece" if record.get("piece_rate") else "hourly")),
            "hourly_rate": float(record.get("hourly_rate") if record.get("hourly_rate") is not None else (pay_rule.hourly_rate if pay_rule else 0.0)),
            "piece_rate": float(record.get("piece_rate") if record.get("piece_rate") is not None else (pay_rule.piece_rate if pay_rule else 0.0)),
            "fixed_salary": float(record.get("fixed_salary") if record.get("fixed_salary") is not None else (pay_rule.fixed_salary if pay_rule else 0.0)),
            "fixed_salary_period": record.get("fixed_salary_period") or (pay_rule.fixed_salary_period if pay_rule else "daily"),
            "default_rounding": record.get("rounding") or (pay_rule.default_rounding if pay_rule else "none"),
            "deduction_per_late": float(record.get("deduction_per_late") if record.get("deduction_per_late") is not None else (pay_rule.deduction_per_late if pay_rule else 0.0)),
            "deduction_per_early_leave": float(record.get("deduction_per_early_leave") if record.get("deduction_per_early_leave") is not None else (pay_rule.deduction_per_early_leave if pay_rule else 0.0)),
        }
        if pay_rule:
            pay_rule.write(vals)
            return pay_rule
        return PayRule.create(vals)

    def _record_has_pay_values(self, record):
        return any(record.get(key) is not None for key in [
            "pay_type",
            "hourly_rate",
            "piece_rate",
            "fixed_salary",
            "fixed_salary_period",
            "rounding",
            "deduction_per_late",
            "deduction_per_early_leave",
        ])

    def _upsert_raw(self, record, employee, employee_name, employee_code, work_date, pay_rule):
        Raw = self.env["garment.attendance.raw"].sudo()
        vals = {
            "employee_id": employee.id,
            "employee_name": employee_name,
            "employee_code": employee_code,
            "work_date": work_date,
            "morning_check_in_raw": record.get("morning_check_in"),
            "morning_check_out_raw": record.get("morning_check_out"),
            "evening_check_in_raw": record.get("evening_check_in"),
            "evening_check_out_raw": record.get("evening_check_out"),
            "pay_type": pay_rule.pay_type,
            "hourly_rate": pay_rule.hourly_rate,
            "piece_rate": pay_rule.piece_rate,
            "piece_quantity": float(record.get("piece_quantity") or 0.0),
            "rounding": record.get("rounding") or pay_rule.default_rounding,
            "payload_json": json.dumps(record, ensure_ascii=False, sort_keys=True),
        }
        raw = Raw.search([("employee_code", "=", employee_code), ("work_date", "=", work_date)], limit=1)
        if raw:
            raw.write(vals)
            return raw
        return Raw.create(vals)

    def _upsert_wage(self, record, rule, pay_rule, raw, parsed, employee, employee_code, work_date):
        rounding = record.get("rounding") or pay_rule.default_rounding or rule.default_rounding
        worked_hours_raw = (
            (parsed["morning_check_out"] - parsed["morning_check_in"]).total_seconds()
            + (parsed["evening_check_out"] - parsed["evening_check_in"]).total_seconds()
        ) / 3600.0
        worked_hours = self._apply_rounding(worked_hours_raw, rounding)

        late_count = int(parsed["morning_check_in"].time() > self._parse_clock(rule.morning_start))
        late_count += int(parsed["evening_check_in"].time() > self._parse_clock(rule.evening_start))
        early_leave_count = int(parsed["morning_check_out"].time() < self._parse_clock(rule.morning_end))
        early_leave_count += int(parsed["evening_check_out"].time() < self._parse_clock(rule.evening_end))

        deduction_amount = (
            late_count * (pay_rule.deduction_per_late or rule.deduction_per_late)
            + early_leave_count * (pay_rule.deduction_per_early_leave or rule.deduction_per_early_leave)
        )
        piece_quantity = float(record.get("piece_quantity") or raw.piece_quantity or 0.0)
        piece_wage = piece_quantity * pay_rule.piece_rate
        hourly_wage = worked_hours * pay_rule.hourly_rate
        attendance_days = 1.0
        monthly_workdays = self._working_days_in_month(work_date)
        if pay_rule.fixed_salary_period == "monthly":
            fixed_wage = (pay_rule.fixed_salary / monthly_workdays) * attendance_days if monthly_workdays else 0.0
        else:
            fixed_wage = pay_rule.fixed_salary * attendance_days
        if pay_rule.pay_type == "piece":
            wage_before_deduction = piece_wage
        elif pay_rule.pay_type == "fixed":
            wage_before_deduction = fixed_wage
        else:
            wage_before_deduction = hourly_wage
        total_wage = wage_before_deduction - deduction_amount

        vals = {
            "employee_id": employee.id,
            "employee_code": employee_code,
            "work_date": work_date,
            "pay_type": pay_rule.pay_type,
            "rounding": rounding,
            "worked_hours": worked_hours,
            "hourly_rate": pay_rule.hourly_rate,
            "piece_quantity": piece_quantity,
            "piece_rate": pay_rule.piece_rate,
            "piece_wage": piece_wage,
            "late_count": late_count,
            "early_leave_count": early_leave_count,
            "deduction_amount": deduction_amount,
            "total_wage": total_wage,
            "detail_json": json.dumps({
                "原始工时": round(worked_hours_raw, 2),
                "取整后工时": worked_hours,
                "取整规则": rounding,
                "时薪": pay_rule.hourly_rate,
                "件薪": pay_rule.piece_rate,
                "固定工资": fixed_wage,
                "固定工资周期": "月" if pay_rule.fixed_salary_period == "monthly" else "天",
                "出勤天数": attendance_days,
                "当月工作日天数": monthly_workdays,
                "计件数量": piece_quantity,
                "迟到次数": late_count,
                "早退次数": early_leave_count,
                "扣款金额": deduction_amount,
                "最终工资": total_wage,
                "扣款功能预留": True,
            }, ensure_ascii=False, sort_keys=True),
        }
        Wage = self.env["garment.daily.wage"].sudo()
        wage = Wage.search([("employee_code", "=", employee_code), ("work_date", "=", work_date)], limit=1)
        if wage:
            wage.write(vals)
            return wage
        return Wage.create(vals)

    def _working_days_in_month(self, work_date):
        _, last_day = monthrange(work_date.year, work_date.month)
        return sum(
            1
            for day in range(1, last_day + 1)
            if datetime(work_date.year, work_date.month, day).weekday() < 5
        )

    def _parse_record_times(self, record):
        return {
            "morning_check_in": self._parse_attendance_datetime(record.get("morning_check_in"), "morning_check_in"),
            "morning_check_out": self._parse_attendance_datetime(record.get("morning_check_out"), "morning_check_out"),
            "evening_check_in": self._parse_attendance_datetime(record.get("evening_check_in"), "evening_check_in"),
            "evening_check_out": self._parse_attendance_datetime(record.get("evening_check_out"), "evening_check_out"),
        }

    def _parse_attendance_datetime(self, value, field_name):
        if not value:
            raise ValueError("%s is required" % field_name)
        match = ATTENDANCE_TIME_RE.match(str(value).strip())
        if not match:
            raise ValueError("%s must use YYYYMMDD-H.MM format" % field_name)
        hour = int(match.group("hour"))
        minute = int(match.group("minute"))
        if field_name.startswith("evening_") and hour < 12:
            raise ValueError("Use 24-hour time for evening attendance fields")
        if hour > 23 or minute > 59:
            raise ValueError("%s has invalid hour or minute" % field_name)
        return datetime.strptime(match.group("date"), "%Y%m%d").replace(hour=hour, minute=minute)

    def _validate_same_day(self, parsed, work_date):
        if any(value.date() != work_date for value in parsed.values()):
            raise ValueError("attendance times must be on the same day")
        if parsed["morning_check_out"] < parsed["morning_check_in"]:
            raise ValueError("morning_check_out must be after morning_check_in")
        if parsed["evening_check_out"] < parsed["evening_check_in"]:
            raise ValueError("evening_check_out must be after evening_check_in")

    def _parse_clock(self, value):
        hour, minute = [int(part) for part in str(value).split(":", 1)]
        return time(hour, minute)

    def _apply_rounding(self, value, rounding):
        if rounding == "floor":
            return float(math.floor(value))
        if rounding == "ceil":
            return float(math.ceil(value))
        return round(value, 2)

    def _serialize_wage(self, wage):
        return {
            "found": True,
            "employee_code": wage.employee_code,
            "employee_name": wage.employee_id.name,
            "work_date": wage.work_date.isoformat(),
            "pay_type": wage.pay_type,
            "rounding": wage.rounding,
            "worked_hours": wage.worked_hours,
            "late_count": wage.late_count,
            "early_leave_count": wage.early_leave_count,
            "deduction_amount": wage.deduction_amount,
            "total_wage": wage.total_wage,
        }
