from odoo import http
from odoo.http import request


class GarmentAttendanceApi(http.Controller):
    @http.route("/garment/api/attendance/upload", type="jsonrpc", auth="user", methods=["POST"])
    def upload_attendance(self, **payload):
        return request.env["garment.attendance.upload.service"].sudo().upload_records(payload)

    @http.route("/garment/api/wage/compute", type="jsonrpc", auth="user", methods=["POST"])
    def compute_wage(self, employee_code, work_date):
        return request.env["garment.attendance.upload.service"].sudo().compute_wage(employee_code, work_date)
