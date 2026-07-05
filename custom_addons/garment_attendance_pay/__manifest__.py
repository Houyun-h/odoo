{
    "name": "Garment Attendance Pay",
    "version": "1.0",
    "summary": "Attendance upload and wage calculation for garment factories",
    "category": "Human Resources/Attendances",
    "author": "Garment ERP",
    "depends": ["hr_attendance"],
    "data": [
        "security/garment_security.xml",
        "security/ir.model.access.csv",
        "views/garment_app_templates.xml",
        "views/garment_attendance_views.xml",
        "data/garment_inventory_seed.xml",
    ],
    "assets": {
        "garment_attendance_pay.assets_app": [
            "web/static/src/module_loader.js",
            "web/static/lib/owl/owl.js",
            "web/static/lib/owl/odoo_module.js",
            "web/static/src/core/template_inheritance.js",
            "web/static/src/core/templates.js",
            "garment_attendance_pay/static/src/app/**/*.xml",
            "garment_attendance_pay/static/src/app/**/*.js",
            "garment_attendance_pay/static/src/app/**/*.scss",
        ],
    },
    "installable": True,
    "license": "LGPL-3",
}
