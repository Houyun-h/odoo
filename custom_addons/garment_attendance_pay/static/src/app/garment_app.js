import { App, Component, onWillStart, useState, whenReady } from "@odoo/owl";
import { getTemplate } from "@web/core/templates";

function localISO(date) {
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, "0");
    const day = String(date.getDate()).padStart(2, "0");
    return `${year}-${month}-${day}`;
}

function parseISODate(value) {
    const [year, month, day] = String(value).split("-").map((part) => Number(part));
    return new Date(year, month - 1, day);
}

function addDays(value, days) {
    const date = parseISODate(value);
    date.setDate(date.getDate() + days);
    return localISO(date);
}

function monthStart(value) {
    const date = parseISODate(value);
    return localISO(new Date(date.getFullYear(), date.getMonth(), 1));
}

async function jsonRpc(route, params = {}) {
    const response = await fetch(route, {
        method: "POST",
        headers: {
            "Content-Type": "application/json",
        },
        body: JSON.stringify({
            jsonrpc: "2.0",
            method: "call",
            params,
        }),
    });
    const payload = await response.json();
    if (payload.error) {
        throw new Error(payload.error.message || "请求失败");
    }
    return payload.result;
}

function normalizeData(data = {}) {
    const inventory = data.inventory || {};
    const purchaseInventory = data.purchase_inventory || {};
    return {
        title: data.title || "服装生产管理",
        navigation: data.navigation || [],
        session: data.session || {},
        permissions: data.permissions || {
            can_read: true,
            can_manage_settings: true,
            can_manage_employees: true,
            can_manage_attendance: true,
            can_manage_payroll: true,
            can_manage_warehouse: true,
        },
        cards: data.cards || {},
        employees: data.employees || [],
        attendance: data.attendance || [],
        dashboard_wages: data.dashboard_wages || [],
        finance_summary: data.finance_summary || {},
        inventory_analysis: data.inventory_analysis || {},
        wages: data.wages || [],
        exceptions: data.exceptions || [],
        attendance_rule: data.attendance_rule || {},
        inventory: {
            items: inventory.items || [],
            moves: inventory.moves || [],
            warehouses: inventory.warehouses || [],
            all_warehouses: inventory.all_warehouses || inventory.warehouses || [],
            documents: inventory.documents || [],
            categories: inventory.categories || ["成品", "半成品", "残次品"],
        },
        purchase_inventory: {
            items: purchaseInventory.items || [],
            moves: purchaseInventory.moves || [],
            warehouses: purchaseInventory.warehouses || [],
            documents: purchaseInventory.documents || [],
            categories: purchaseInventory.categories || ["主料", "辅料", "面料", "采购"],
        },
        settings: data.settings || {
            permissions: [],
            accounts: [],
            departments: [],
            job_types: [],
            product_categories: [],
            purchase_categories: [],
        },
    };
}

class GarmentApp extends Component {
    static template = "garment_attendance_pay.GarmentApp";

    setup() {
        this.noticeTimer = null;
        const today = localISO(new Date());
        this.state = useState({
            activeView: "dashboard",
            loading: true,
            error: "",
            keyword: "",
            statusFilter: "",
            dateFilters: {},
            workDate: today,
            dateRangeStart: "",
            dateRangeEnd: "",
            extraDates: [],
            calendarMonth: monthStart(today),
            calendarOpen: false,
            wageState: "draft",
            page: 1,
            pageSize: 10,
            exceptionPage: 1,
            movePage: 1,
            notice: "",
            selectedRawIds: {},
            selectedWageIds: {},
            editingEmployeeId: null,
            employeeEdit: {},
            employeeForm: {
                employee_code: "",
                name: "",
                department: "",
                job_title: "",
                status: "在职",
                mobile_phone: "",
                work_phone: "",
                work_email: "",
                private_address: "",
                entry_date: "",
                grade: "",
                position: "",
                manager: "",
                coach: "",
                work_location: "",
                work_schedule: "",
                pay_type: "hourly",
                hourly_rate: 0,
                piece_rate: 0,
                fixed_salary: 0,
                fixed_salary_period: "daily",
            },
            selectedEmployee: null,
            attendanceRuleForm: {
                morning_start: "08:30",
                morning_end: "12:30",
                evening_start: "13:30",
                evening_end: "21:30",
                default_rounding: "floor",
                deduction_per_late: 0,
                deduction_per_early_leave: 0,
            },
            exceptionEdits: {},
            attendanceForm: {
                work_date: today,
                name: "",
                employee_code: "",
                morning_check_in: "",
                morning_check_out: "",
                evening_check_in: "",
                evening_check_out: "",
                piece_quantity: 0,
            },
            attendanceImportText: "",
            selectedInventoryId: null,
            selectedPurchaseInventoryId: null,
            warehouseTab: "products",
            editingInventoryId: null,
            inventoryEdit: {},
            inventoryKeyword: "",
            moveKeyword: "",
            stockDocumentKeyword: "",
            warehouseKeyword: "",
            editingWarehouseId: null,
            editingStockDocumentId: null,
            editingPurchaseDocumentId: null,
            inventoryForm: {
                sku: "",
                name: "",
                category: "成品",
                warehouse: "",
                quantity: 0,
                unit_cost: 0,
                low_threshold: 10,
            },
            stockDocumentForm: {
                document_type: "sale_out",
                business_date: today,
                document_no: "",
                related_order_no: "",
                customer_name: "",
                item_id: null,
                warehouse_id: null,
                product_kind: "order",
                quantity: 1,
                unit_price: 0,
                discount_amount: 0,
                paid_amount: 0,
                payment_method: "cash",
                need_invoice: false,
                note: "",
            },
            purchaseInventoryForm: {
                sku: "",
                name: "",
                category: "主料",
                warehouse: "",
                quantity: 0,
                unit_cost: 0,
                low_threshold: 10,
            },
            purchaseDocumentForm: {
                document_type: "purchase_in",
                business_date: today,
                document_no: "",
                related_order_no: "",
                supplier_name: "",
                item_id: null,
                warehouse_id: null,
                product_kind: "purchase",
                quantity: 1,
                unit_price: 0,
                discount_amount: 0,
                paid_amount: 0,
                payment_method: "cash",
                need_invoice: false,
                note: "",
            },
            warehouseForm: {
                code: "",
                name: "",
                contact_name: "",
                contact_phone: "",
                address: "",
                email: "",
                zip_code: "",
                note: "",
                is_default: false,
                usage: "both",
                active: true,
            },
            configForm: {
                config_type: "department",
                name: "",
                sequence: 10,
                active: true,
            },
            accountForm: {
                account_id: null,
                name: "",
                login: "",
                password: "",
                role: "attendance",
                active: true,
            },
            inventoryQuantity: 1,
            purchaseInventoryQuantity: 1,
            inventoryReference: "",
            purchaseInventoryReference: "",
            data: normalizeData(),
        });
        onWillStart(async () => {
            await this.loadData();
        });
    }

    async loadData() {
        try {
            this.state.loading = true;
            this.state.error = "";
            this.state.data = normalizeData(await jsonRpc("/garment/app/data", this.dataParams()));
        } catch (error) {
            this.state.error = error.message || "数据加载失败";
        } finally {
            this.state.loading = false;
        }
    }

    dataParams() {
        const params = {};
        if (this.state.activeView === "attendance" || this.state.activeView === "wages") {
            params.selected_dates = this.queryDates;
        }
        if (this.state.activeView === "wages") {
            params.wage_state = this.state.wageState;
        }
        return params;
    }

    async setView(view) {
        if (!this.canAccessView(view)) {
            this.state.error = "当前账号没有权限打开该页面";
            return;
        }
        this.state.activeView = view;
        this.state.page = 1;
        this.state.exceptionPage = 1;
        this.state.movePage = 1;
        this.state.keyword = "";
        this.state.statusFilter = "";
        if (view === "attendance") {
            this.state.attendanceForm.work_date = this.state.workDate;
        }
        await this.loadData();
    }

    logout() {
        window.location.href = "/web/session/logout?redirect=/web/login";
    }

    async changeWorkDate() {
        this.state.attendanceForm.work_date = this.state.workDate;
        this.state.page = 1;
        this.state.dateFilters = {};
        await this.loadData();
    }

    get rangeDates() {
        const start = this.state.dateRangeStart;
        if (!start) {
            return [];
        }
        const end = this.state.dateRangeEnd || start;
        const first = start <= end ? start : end;
        const last = start <= end ? end : start;
        const dates = [];
        let cursor = first;
        while (cursor <= last && dates.length < 370) {
            dates.push(cursor);
            cursor = addDays(cursor, 1);
        }
        return dates;
    }

    get queryDates() {
        return [...new Set([...this.rangeDates, ...this.state.extraDates])].sort();
    }

    get dateSelectionLabel() {
        const start = this.state.dateRangeStart;
        const end = this.state.dateRangeEnd;
        const extraCount = this.state.extraDates.length;
        if (!start) {
            return "请选择开始日期";
        }
        if (!end || start === end) {
            return `${start}${extraCount ? ` + ${extraCount} 天` : ""}`;
        }
        return `${start} 至 ${end}${extraCount ? ` + ${extraCount} 天` : ""}`;
    }

    get calendarMonthLabel() {
        const date = parseISODate(this.state.calendarMonth);
        return `${date.getFullYear()}年${String(date.getMonth() + 1).padStart(2, "0")}月`;
    }

    get calendarDays() {
        const current = parseISODate(this.state.calendarMonth);
        const first = new Date(current.getFullYear(), current.getMonth(), 1);
        const start = new Date(first);
        start.setDate(first.getDate() - first.getDay());
        return Array.from({ length: 42 }, (_, index) => {
            const date = new Date(start);
            date.setDate(start.getDate() + index);
            const iso = localISO(date);
            return {
                iso,
                day: date.getDate(),
                muted: date.getMonth() !== current.getMonth(),
            };
        });
    }

    toggleCalendar() {
        this.state.calendarOpen = !this.state.calendarOpen;
    }

    selectCalendarDate(date) {
        this.state.workDate = date;
        this.state.attendanceForm.work_date = date;
        if (!this.state.dateRangeStart) {
            this.state.dateRangeStart = date;
            this.state.dateRangeEnd = "";
            this.state.extraDates = [];
        } else if (this.state.dateRangeEnd) {
            if (this.rangeDates.includes(date)) {
                return;
            }
            if (this.state.extraDates.includes(date)) {
                this.state.extraDates = this.state.extraDates.filter((item) => item !== date);
            } else {
                this.state.extraDates.push(date);
                this.state.extraDates.sort();
            }
        } else {
            if (date < this.state.dateRangeStart) {
                this.state.dateRangeEnd = this.state.dateRangeStart;
                this.state.dateRangeStart = date;
            } else {
                this.state.dateRangeEnd = date;
            }
        }
    }

    resetDateSelection() {
        const today = localISO(new Date());
        this.state.workDate = today;
        this.state.dateRangeStart = today;
        this.state.dateRangeEnd = "";
        this.state.extraDates = [];
        this.state.calendarMonth = monthStart(today);
    }

    startNewDateRange() {
        this.state.dateRangeStart = "";
        this.state.dateRangeEnd = "";
        this.state.extraDates = [];
        this.state.workDate = localISO(new Date());
    }

    async applyCalendarSelection() {
        this.state.calendarOpen = false;
        await this.changeWorkDate();
    }

    previousCalendarMonth() {
        const date = parseISODate(this.state.calendarMonth);
        this.state.calendarMonth = localISO(new Date(date.getFullYear(), date.getMonth() - 1, 1));
    }

    nextCalendarMonth() {
        const date = parseISODate(this.state.calendarMonth);
        this.state.calendarMonth = localISO(new Date(date.getFullYear(), date.getMonth() + 1, 1));
    }

    calendarDayClass(day) {
        const classes = ["g-calendar-day"];
        if (day.muted) {
            classes.push("muted");
        }
        if (this.rangeDates.includes(day.iso)) {
            classes.push("in-range");
        }
        if (this.state.dateRangeStart === day.iso || this.state.dateRangeEnd === day.iso) {
            classes.push("range-edge");
        }
        if (this.state.extraDates.includes(day.iso)) {
            classes.push("extra");
        }
        return classes.join(" ");
    }

    selectedIds(bucket) {
        return Object.entries(bucket)
            .filter((entry) => entry[1])
            .map((entry) => Number(entry[0]));
    }

    get selectedRawIds() {
        return this.selectedIds(this.state.selectedRawIds);
    }

    get selectedWageIds() {
        const rows = this.activeRows.filter((row) => this.state.selectedWageIds[row.id]);
        const ids = rows.flatMap((row) => row.wage_ids || [row.id]).map((id) => Number(id)).filter(Boolean);
        return [...new Set(ids)];
    }

    toggleRaw(id) {
        this.state.selectedRawIds[id] = !this.state.selectedRawIds[id];
    }

    toggleWage(id) {
        this.state.selectedWageIds[id] = !this.state.selectedWageIds[id];
    }

    toggleAllAttendance() {
        const checked = !this.isAllAttendanceSelected;
        for (const row of this.activeRows) {
            this.state.selectedRawIds[row.id] = checked;
        }
    }

    togglePagedAttendance(checked) {
        for (const row of this.pagedRows) {
            this.state.selectedRawIds[row.id] = checked;
        }
    }

    get isPagedAttendanceSelected() {
        return this.pagedRows.length > 0 && this.pagedRows.every((row) => this.state.selectedRawIds[row.id]);
    }

    get isAllAttendanceSelected() {
        return this.activeRows.length > 0 && this.activeRows.every((row) => this.state.selectedRawIds[row.id]);
    }

    toggleAllWages() {
        const checked = !this.isAllWagesSelected;
        for (const row of this.activeRows) {
            this.state.selectedWageIds[row.id] = checked;
        }
    }

    togglePagedWages(checked) {
        for (const row of this.pagedRows) {
            this.state.selectedWageIds[row.id] = checked;
        }
    }

    get isPagedWagesSelected() {
        return this.pagedRows.length > 0 && this.pagedRows.every((row) => this.state.selectedWageIds[row.id]);
    }

    get isAllWagesSelected() {
        return this.activeRows.length > 0 && this.activeRows.every((row) => this.state.selectedWageIds[row.id]);
    }

    get dateOptions() {
        return [...new Set(this.activeRows.map((row) => row["日期"]).filter(Boolean))];
    }

    toggleDate(date) {
        this.state.dateFilters[date] = !this.state.dateFilters[date];
        this.state.page = 1;
    }

    get cardEntries() {
        return Object.entries(this.state.data.cards || {});
    }

    get pageTitle() {
        const titles = {
            dashboard: "经营首页",
            people: "员工管理",
            employee_detail: "员工详情",
            attendance: "考勤计算",
            attendance_rule: "考勤规则",
            wages: "工资",
            product_inventory: "产品库存",
            product_documents: "出退货管理",
            purchase_inventory: "进货库存",
            purchase_documents: "进退货管理",
            warehouse_locations: "库位管理",
            warehouse: "产品库存",
            settings: "系统设置",
        };
        return titles[this.state.activeView] || "经营首页";
    }

    get pageCrumb() {
        if (this.state.activeView === "employee_detail") {
            return "服装管理 / 员工管理 / 详情";
        }
        if (this.state.activeView === "attendance_rule") {
            return "服装管理 / 考勤计算 / 考勤规则";
        }
        return `服装管理 / ${this.pageTitle}`;
    }

    get permissions() {
        return this.state.data.permissions || {};
    }

    canAccessView(view) {
        const permissions = this.permissions;
        if (view === "dashboard") {
            return true;
        }
        if (["people", "employee_detail"].includes(view)) {
            return permissions.can_manage_employees || permissions.can_manage_settings;
        }
        if (["attendance", "attendance_rule"].includes(view)) {
            return permissions.can_manage_attendance;
        }
        if (view === "wages") {
            return permissions.can_manage_payroll;
        }
        if (["product_inventory", "product_documents", "purchase_inventory", "purchase_documents", "warehouse_locations", "warehouse"].includes(view)) {
            return permissions.can_manage_warehouse;
        }
        if (view === "settings") {
            return permissions.can_manage_settings;
        }
        return true;
    }

    get statusOptions() {
        const options = {
            people: ["在职", "停用"],
            attendance: ["未处理", "已计算", "异常"],
            product_inventory: ["正常", "库存偏低", "锁定"],
            purchase_inventory: ["正常", "库存偏低", "锁定"],
        };
        return options[this.state.activeView] || [];
    }

    get activeRows() {
        const inventory = this.state.data.inventory || {};
        const purchaseInventory = this.state.data.purchase_inventory || {};
        const map = {
            people: this.state.data.employees || [],
            employee_detail: [],
            attendance_rule: [],
            attendance: this.state.data.attendance || [],
            wages: this.state.data.wages || [],
            product_inventory: inventory.items || [],
            purchase_inventory: purchaseInventory.items || [],
            warehouse_locations: (inventory.all_warehouses || inventory.warehouses || []),
            warehouse: inventory.items || [],
            product_documents: inventory.documents || [],
            purchase_documents: purchaseInventory.documents || [],
        };
        let rows = map[this.state.activeView] || [];
        const keyword = this.state.keyword.trim();
        if (keyword) {
            rows = rows.filter((row) => Object.values(row).join(" ").includes(keyword));
        }
        const selectedDates = Object.entries(this.state.dateFilters)
            .filter((entry) => entry[1])
            .map((entry) => entry[0]);
        if (selectedDates.length) {
            rows = rows.filter((row) => selectedDates.includes(row["日期"]));
        }
        if (this.state.statusFilter) {
            rows = rows.filter((row) => row["状态"] === this.state.statusFilter || row["复核状态"] === this.state.statusFilter || row["库存状态"] === this.state.statusFilter);
        }
        return rows;
    }

    get exceptionRows() {
        const keyword = this.state.keyword.trim();
        let rows = this.state.data.exceptions || [];
        if (keyword) {
            rows = rows.filter((row) => Object.values(row).join(" ").includes(keyword));
        }
        return rows;
    }

    get pagedExceptions() {
        const start = (this.state.exceptionPage - 1) * this.state.pageSize;
        return this.exceptionRows.slice(start, start + this.state.pageSize);
    }

    get exceptionTotalPages() {
        return Math.max(1, Math.ceil(this.exceptionRows.length / this.state.pageSize));
    }

    get inventoryRows() {
        const keyword = this.state.inventoryKeyword.trim();
        const rows = (this.state.data.inventory || {}).items || [];
        if (!keyword) {
            return rows;
        }
        return rows.filter((row) => Object.values(row).join(" ").includes(keyword));
    }

    get pagedInventoryRows() {
        const start = (this.state.page - 1) * this.state.pageSize;
        return this.inventoryRows.slice(start, start + this.state.pageSize);
    }

    get inventoryTotalPages() {
        return Math.max(1, Math.ceil(this.inventoryRows.length / this.state.pageSize));
    }

    get inventoryCategories() {
        return (this.state.data.inventory || {}).categories || [];
    }

    get purchaseCategories() {
        return (this.state.data.purchase_inventory || {}).categories || [];
    }

    get warehouseOptions() {
        return (this.state.data.inventory || {}).all_warehouses || (this.state.data.inventory || {}).warehouses || [];
    }

    get productWarehouseOptions() {
        return (this.state.data.inventory || {}).warehouses || [];
    }

    get purchaseWarehouseOptions() {
        return (this.state.data.purchase_inventory || {}).warehouses || [];
    }

    get settingsData() {
        return this.state.data.settings || {};
    }

    get settingsSections() {
        return [
            { key: "departments", title: "部门管理", type: "department", rows: this.settingsData.departments || [] },
            { key: "job_types", title: "工种管理", type: "job_type", rows: this.settingsData.job_types || [] },
            { key: "product_categories", title: "产品库存分类", type: "product_category", rows: this.settingsData.product_categories || [] },
            { key: "purchase_categories", title: "进货库存分类", type: "purchase_category", rows: this.settingsData.purchase_categories || [] },
        ];
    }

    get stockDocumentRows() {
        const keyword = this.state.stockDocumentKeyword.trim();
        const rows = (this.state.data.inventory || {}).documents || [];
        if (!keyword) {
            return rows;
        }
        return rows.filter((row) => Object.values(row).join(" ").includes(keyword));
    }

    get purchaseInventoryRows() {
        const keyword = this.state.inventoryKeyword.trim();
        const rows = (this.state.data.purchase_inventory || {}).items || [];
        if (!keyword) {
            return rows;
        }
        return rows.filter((row) => Object.values(row).join(" ").includes(keyword));
    }

    get pagedPurchaseInventoryRows() {
        const start = (this.state.page - 1) * this.state.pageSize;
        return this.purchaseInventoryRows.slice(start, start + this.state.pageSize);
    }

    get purchaseInventoryTotalPages() {
        return Math.max(1, Math.ceil(this.purchaseInventoryRows.length / this.state.pageSize));
    }

    get purchaseDocumentRows() {
        const keyword = this.state.stockDocumentKeyword.trim();
        const rows = (this.state.data.purchase_inventory || {}).documents || [];
        if (!keyword) {
            return rows;
        }
        return rows.filter((row) => Object.values(row).join(" ").includes(keyword));
    }

    get purchaseMoveRows() {
        const keyword = this.state.moveKeyword.trim();
        const rows = (this.state.data.purchase_inventory || {}).moves || [];
        if (!keyword) {
            return rows;
        }
        return rows.filter((row) => Object.values(row).join(" ").includes(keyword));
    }

    get warehouseRows() {
        const keyword = this.state.warehouseKeyword.trim();
        const rows = this.warehouseOptions;
        if (!keyword) {
            return rows;
        }
        return rows.filter((row) => Object.values(row).join(" ").includes(keyword));
    }

    get editingInventoryRow() {
        return this.inventoryRows.find((row) => row.id === this.state.editingInventoryId) || null;
    }

    get editingEmployeeRow() {
        return this.activeRows.find((row) => row.id === this.state.editingEmployeeId) || null;
    }

    get inventoryMoveRows() {
        const keyword = this.state.moveKeyword.trim();
        const rows = (this.state.data.inventory || {}).moves || [];
        if (!keyword) {
            return rows;
        }
        return rows.filter((row) => Object.values(row).join(" ").includes(keyword));
    }

    get pagedInventoryMoves() {
        const start = (this.state.movePage - 1) * this.state.pageSize;
        return this.inventoryMoveRows.slice(start, start + this.state.pageSize);
    }

    get moveTotalPages() {
        return Math.max(1, Math.ceil(this.inventoryMoveRows.length / this.state.pageSize));
    }

    get pagedRows() {
        const start = (this.state.page - 1) * this.state.pageSize;
        return this.activeRows.slice(start, start + this.state.pageSize);
    }

    get totalPages() {
        return Math.max(1, Math.ceil(this.activeRows.length / this.state.pageSize));
    }

    get selectedWageCount() {
        return this.activeRows.filter((row) => this.state.selectedWageIds[row.id]).length;
    }

    get wageSummary() {
        return this.state.data.wage_summary || {};
    }

    async runAction(route, params = {}) {
        try {
            this.clearNoticeTimer();
            this.state.error = "";
            const result = await jsonRpc(route, params);
            if (result && result["错误"]) {
                this.state.error = result["错误"];
                return;
            }
            this.showNotice(Object.entries(result).map(([key, value]) => `${key}：${value}`).join("，"));
            await this.loadData();
        } catch (error) {
            this.state.error = error.message || "操作失败";
        }
    }

    clearNoticeTimer() {
        if (this.noticeTimer) {
            clearTimeout(this.noticeTimer);
            this.noticeTimer = null;
        }
        this.state.notice = "";
    }

    showNotice(message, timeout = 3000) {
        this.clearNoticeTimer();
        this.state.notice = message;
        this.noticeTimer = setTimeout(() => {
            this.state.notice = "";
            this.noticeTimer = null;
        }, timeout);
    }

    async exportPayroll() {
        const result = await jsonRpc("/garment/app/wages/export", {
            wage_ids: this.selectedWageIds,
            ...this.dataParams(),
            wage_state: this.state.wageState || "all",
        });
        const blob = new Blob([result["文件内容"]], { type: "text/csv;charset=utf-8" });
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = result["文件名"] || "工资表.csv";
        link.click();
        URL.revokeObjectURL(url);
    }

    async importAttendance() {
        await this.runAction("/garment/app/attendance/import_sample");
    }

    async createManualAttendance() {
        await this.runAction("/garment/app/attendance/import", { rows: [this.state.attendanceForm] });
    }

    parseImportText() {
        const lines = this.state.attendanceImportText.split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
        if (lines.length < 2) {
            return [];
        }
        const delimiter = lines[0].includes("\t") ? "\t" : ",";
        const headers = lines[0].split(delimiter).map((header) => header.trim());
        return lines.slice(1).map((line) => {
            const values = line.split(delimiter).map((value) => value.trim());
            return Object.fromEntries(headers.map((header, index) => [header, values[index] || ""]));
        });
    }

    async importAttendanceTable() {
        const rows = this.parseImportText();
        if (!rows.length) {
            this.state.error = "请粘贴包含表头的考勤表格";
            return;
        }
        await this.runAction("/garment/app/attendance/import", { rows });
    }

    async exportAttendanceExceptions() {
        const result = await jsonRpc("/garment/app/attendance/exceptions/export");
        const blob = new Blob([result["文件内容"]], { type: "text/csv;charset=utf-8" });
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = result["文件名"] || "考勤异常.csv";
        link.click();
        URL.revokeObjectURL(url);
    }

    async validateAttendance() {
        await this.runAction("/garment/app/attendance/validate");
    }

    async calculateSelectedWages() {
        if (!this.selectedRawIds.length) {
            this.state.error = "请先勾选需要计算工资的考勤记录";
            return;
        }
        try {
            this.clearNoticeTimer();
            this.state.error = "";
            const result = await jsonRpc("/garment/app/wages/calculate", { raw_ids: this.selectedRawIds });
            if (result && result["错误"]) {
                this.state.error = result["错误"];
                return;
            }
            const computedCount = Number((result && result["已计算"]) || 0);
            this.showNotice(Object.entries(result || {}).map(([key, value]) => `${key}：${value}`).join("，"));
            this.state.selectedRawIds = {};
            this.state.selectedWageIds = {};
            if (computedCount > 0) {
                this.state.activeView = "wages";
                this.state.page = 1;
                this.state.statusFilter = "";
                this.state.wageState = "draft";
            }
            await this.loadData();
        } catch (error) {
            this.state.error = error.message || "工资计算失败";
        }
    }

    async deleteSelectedAttendance() {
        if (!this.selectedRawIds.length) {
            this.state.error = "请先勾选需要删除的考勤记录";
            return;
        }
        if (!window.confirm(`确认删除选中的 ${this.selectedRawIds.length} 条考勤记录吗？关联工资和异常也会一起删除。`)) {
            return;
        }
        await this.runAction("/garment/app/attendance/delete", { raw_ids: this.selectedRawIds });
        this.state.selectedRawIds = {};
    }

    async confirmSelectedWages() {
        if (!this.selectedWageIds.length) {
            this.state.error = "请先勾选需要复核确认的工资记录";
            return;
        }
        await this.runAction("/garment/app/wages/confirm", { wage_ids: this.selectedWageIds });
        this.state.selectedWageIds = {};
    }

    async rejectSelectedWages() {
        if (!this.selectedWageIds.length) {
            this.state.error = "请先勾选需要打回的工资记录";
            return;
        }
        if (!window.confirm(`确认将选中的 ${this.selectedWageIds.length} 条工资打回考勤异常吗？`)) {
            return;
        }
        await this.runAction("/garment/app/wages/reject", {
            wage_ids: this.selectedWageIds,
            reason: "工资复核错误",
        });
        this.state.selectedWageIds = {};
        this.state.activeView = "attendance";
        this.state.page = 1;
        this.state.statusFilter = "异常";
        await this.loadData();
    }

    async moveInventory(moveType) {
        await this.runAction("/garment/app/inventory/move", {
            item_id: this.state.selectedInventoryId,
            move_type: moveType,
            quantity: this.state.inventoryQuantity,
            reference: this.state.inventoryReference || "界面操作",
        });
    }

    async createInventoryItem() {
        if (!this.state.inventoryForm.warehouse && this.productWarehouseOptions.length) {
            const defaultWarehouse = this.productWarehouseOptions.find((row) => row["默认仓库"]) || this.productWarehouseOptions[0];
            this.state.inventoryForm.warehouse = defaultWarehouse["名称"];
        }
        await this.runAction("/garment/app/inventory/item/create", this.state.inventoryForm);
    }

    async saveStockDocument(type = null) {
        if (type) {
            this.state.stockDocumentForm.document_type = type;
        }
        await this.runAction("/garment/app/stock/document/save", {
            document_id: this.state.editingStockDocumentId,
            values: this.state.stockDocumentForm,
        });
        this.state.editingStockDocumentId = null;
        this.state.stockDocumentForm.document_no = "";
        this.state.stockDocumentForm.related_order_no = "";
        this.state.stockDocumentForm.customer_name = "";
        this.state.stockDocumentForm.quantity = 1;
        this.state.stockDocumentForm.discount_amount = 0;
        this.state.stockDocumentForm.paid_amount = 0;
        this.state.stockDocumentForm.note = "";
    }

    startEditStockDocument(row) {
        const item = this.inventoryRows.find((candidate) => candidate["SKU"] === row["SKU"]);
        const warehouse = this.productWarehouseOptions.find((candidate) => candidate["名称"] === row["仓库"]);
        this.state.editingStockDocumentId = row.id;
        this.state.stockDocumentForm = {
            document_type: row.document_type || "sale_out",
            business_date: row["业务日期"] || localISO(new Date()),
            document_no: row["单据编号"] || "",
            related_order_no: row["关联订单号"] || "",
            customer_name: row["往来单位"] || "",
            item_id: item ? item.id : null,
            warehouse_id: warehouse ? warehouse.id : null,
            product_kind: "order",
            quantity: row["数量"] || 1,
            unit_price: Number(String(row["单价"]).replace(/[^\d.]/g, "")) || 0,
            discount_amount: Number(String(row["折扣金额"]).replace(/[^\d.]/g, "")) || 0,
            paid_amount: Number(String(row["实付金额"]).replace(/[^\d.]/g, "")) || 0,
            payment_method: this.paymentMethodFromLabel(row["结算方式"]),
            need_invoice: row["需要发票"] === "是",
            note: row["备注"] || "",
        };
    }

    cancelEditStockDocument() {
        this.state.editingStockDocumentId = null;
        this.state.stockDocumentForm = {
            document_type: "sale_out",
            business_date: localISO(new Date()),
            document_no: "",
            related_order_no: "",
            customer_name: "",
            item_id: null,
            warehouse_id: null,
            product_kind: "order",
            quantity: 1,
            unit_price: 0,
            discount_amount: 0,
            paid_amount: 0,
            payment_method: "cash",
            need_invoice: false,
            note: "",
        };
    }

    async deleteStockDocument(row) {
        if (!window.confirm(`确认删除单据 ${row["单据编号"]} 吗？库存会自动回滚。`)) {
            return;
        }
        await this.runAction("/garment/app/stock/document/delete", { document_id: row.id });
        if (this.state.editingStockDocumentId === row.id) {
            this.cancelEditStockDocument();
        }
    }

    handleStockDocumentAction(row, action) {
        if (action === "edit") {
            this.startEditStockDocument(row);
        } else if (action === "delete") {
            this.deleteStockDocument(row);
        }
    }

    async movePurchaseInventory(moveType) {
        await this.runAction("/garment/app/purchase/move", {
            item_id: this.state.selectedPurchaseInventoryId,
            move_type: moveType,
            quantity: this.state.purchaseInventoryQuantity,
            reference: this.state.purchaseInventoryReference || "界面操作",
        });
    }

    async createPurchaseInventoryItem() {
        if (!this.state.purchaseInventoryForm.warehouse && this.purchaseWarehouseOptions.length) {
            const defaultWarehouse = this.purchaseWarehouseOptions.find((row) => row["默认仓库"]) || this.purchaseWarehouseOptions[0];
            this.state.purchaseInventoryForm.warehouse = defaultWarehouse["名称"];
        }
        await this.runAction("/garment/app/purchase/item/create", this.state.purchaseInventoryForm);
    }

    async savePurchaseDocument(type = null) {
        if (type) {
            this.state.purchaseDocumentForm.document_type = type;
        }
        await this.runAction("/garment/app/purchase/document/save", {
            document_id: this.state.editingPurchaseDocumentId,
            values: this.state.purchaseDocumentForm,
        });
        this.state.editingPurchaseDocumentId = null;
        this.state.purchaseDocumentForm.document_no = "";
        this.state.purchaseDocumentForm.related_order_no = "";
        this.state.purchaseDocumentForm.supplier_name = "";
        this.state.purchaseDocumentForm.quantity = 1;
        this.state.purchaseDocumentForm.discount_amount = 0;
        this.state.purchaseDocumentForm.paid_amount = 0;
        this.state.purchaseDocumentForm.note = "";
    }

    startEditPurchaseDocument(row) {
        const item = this.purchaseInventoryRows.find((candidate) => candidate["SKU"] === row["SKU"]);
        const warehouse = this.purchaseWarehouseOptions.find((candidate) => candidate["名称"] === row["仓库"]);
        this.state.editingPurchaseDocumentId = row.id;
        this.state.purchaseDocumentForm = {
            document_type: row.document_type || "purchase_in",
            business_date: row["业务日期"] || localISO(new Date()),
            document_no: row["单据编号"] || "",
            related_order_no: row["关联订单号"] || "",
            supplier_name: row["供应商名称"] || "",
            item_id: item ? item.id : null,
            warehouse_id: warehouse ? warehouse.id : null,
            product_kind: this.productKindFromLabel(row["商品类型"]),
            quantity: row["数量"] || 1,
            unit_price: Number(String(row["单价"]).replace(/[^\d.]/g, "")) || 0,
            discount_amount: Number(String(row["折扣金额"]).replace(/[^\d.]/g, "")) || 0,
            paid_amount: Number(String(row["实付金额"]).replace(/[^\d.]/g, "")) || 0,
            payment_method: this.paymentMethodFromLabel(row["结算方式"]),
            need_invoice: row["需要发票"] === "是",
            note: row["备注"] || "",
        };
    }

    cancelEditPurchaseDocument() {
        this.state.editingPurchaseDocumentId = null;
        this.state.purchaseDocumentForm = {
            document_type: "purchase_in",
            business_date: localISO(new Date()),
            document_no: "",
            related_order_no: "",
            supplier_name: "",
            item_id: null,
            warehouse_id: null,
            product_kind: "purchase",
            quantity: 1,
            unit_price: 0,
            discount_amount: 0,
            paid_amount: 0,
            payment_method: "cash",
            need_invoice: false,
            note: "",
        };
    }

    async deletePurchaseDocument(row) {
        if (!window.confirm(`确认删除单据 ${row["单据编号"]} 吗？库存会自动回滚。`)) {
            return;
        }
        await this.runAction("/garment/app/purchase/document/delete", { document_id: row.id });
        if (this.state.editingPurchaseDocumentId === row.id) {
            this.cancelEditPurchaseDocument();
        }
    }

    handlePurchaseDocumentAction(row, action) {
        if (action === "edit") {
            this.startEditPurchaseDocument(row);
        } else if (action === "delete") {
            this.deletePurchaseDocument(row);
        }
    }

    paymentMethodFromLabel(label) {
        return {
            现金: "cash",
            银行转账: "bank",
            微信: "wechat",
            支付宝: "alipay",
            欠款: "credit",
        }[label] || "cash";
    }

    productKindFromLabel(label) {
        return {
            主料: "main_material",
            辅料: "accessory",
            面料: "fabric",
            采购: "purchase",
            订单: "order",
        }[label] || "purchase";
    }

    employeeFormFromRow(row = {}) {
        return {
            employee_code: row["员工ID"],
            name: row["姓名"],
            department: row["部门"],
            job_title: row["工种"],
            status: row["状态"] || "在职",
            mobile_phone: row["手机"] || "",
            work_phone: row["工作电话"] || "",
            work_email: row["邮箱"] || "",
            private_address: row["地址"] || "",
            entry_date: row["入职时间"] || "",
            grade: row["等级"] || "",
            position: row["职位"] || "",
            manager: row["直属领导"] || "",
            coach: row["导师"] || "",
            work_location: row["工作地点"] || "",
            work_schedule: row["工作时间"] || "",
            pay_type: row.pay_type || "hourly",
            hourly_rate: row.hourly_rate || 0,
            piece_rate: row.piece_rate || 0,
            fixed_salary: row.fixed_salary || 0,
            fixed_salary_period: row.fixed_salary_period || "daily",
        };
    }

    openEmployeeDetail(row = null) {
        this.state.selectedEmployee = row || null;
        this.state.employeeForm = this.employeeFormFromRow(row || {
            "员工ID": "",
            "姓名": "",
            "部门": "",
            "工种": "",
            "状态": "在职",
        });
        this.state.activeView = "employee_detail";
        this.state.error = "";
    }

    backToEmployees() {
        this.state.activeView = "people";
        this.state.selectedEmployee = null;
        this.state.error = "";
    }

    async saveEmployeeDetail() {
        const form = this.state.employeeForm;
        if (!form.employee_code || !form.name || !form.department || !form.status) {
            this.state.error = "员工ID、姓名、部门、状态不能为空";
            return;
        }
        await this.runAction("/garment/app/employee/save", {
            employee_id: this.state.selectedEmployee?.id,
            values: form,
        });
        this.state.activeView = "people";
        this.state.selectedEmployee = null;
    }

    openAttendanceRule() {
        const rule = this.state.data.attendance_rule || {};
        this.state.attendanceRuleForm = {
            morning_start: rule.morning_start || "08:30",
            morning_end: rule.morning_end || "12:30",
            evening_start: rule.evening_start || "13:30",
            evening_end: rule.evening_end || "21:30",
            default_rounding: rule.default_rounding || "floor",
            deduction_per_late: rule.deduction_per_late || 0,
            deduction_per_early_leave: rule.deduction_per_early_leave || 0,
        };
        this.state.activeView = "attendance_rule";
        this.state.error = "";
    }

    backToAttendance() {
        this.state.activeView = "attendance";
        this.state.error = "";
    }

    async saveAttendanceRule() {
        await this.runAction("/garment/app/attendance/rule/save", { values: this.state.attendanceRuleForm });
        this.state.activeView = "attendance";
    }

    async deleteEmployee(row) {
        if (!window.confirm(`确认删除员工 ${row["员工ID"]} / ${row["姓名"]} 吗？`)) {
            return;
        }
        await this.runAction("/garment/app/employee/delete", { employee_id: row.id });
    }

    handleEmployeeAction(row, action) {
        if (action === "edit" || action === "detail") {
            this.openEmployeeDetail(row);
        } else if (action === "delete") {
            this.deleteEmployee(row);
        }
    }

    setInventoryItem(id) {
        this.state.selectedInventoryId = Number(id) || null;
    }

    setStockDocumentItem(id) {
        const itemId = Number(id) || null;
        this.state.stockDocumentForm.item_id = itemId;
        const item = this.inventoryRows.find((row) => row.id === itemId);
        if (item) {
            this.state.stockDocumentForm.unit_price = Number(String(item["单价"]).replace(/[^\d.]/g, "")) || 0;
            const warehouse = this.productWarehouseOptions.find((row) => row["名称"] === item["仓库"]);
            if (warehouse) {
                this.state.stockDocumentForm.warehouse_id = warehouse.id;
            }
        }
    }

    setPurchaseInventoryItem(id) {
        this.state.selectedPurchaseInventoryId = Number(id) || null;
    }

    setPurchaseDocumentItem(id) {
        const itemId = Number(id) || null;
        this.state.purchaseDocumentForm.item_id = itemId;
        const item = this.purchaseInventoryRows.find((row) => row.id === itemId);
        if (item) {
            this.state.purchaseDocumentForm.unit_price = Number(String(item["单价"]).replace(/[^\d.]/g, "")) || 0;
            const warehouse = this.purchaseWarehouseOptions.find((row) => row["名称"] === item["仓库"]);
            if (warehouse) {
                this.state.purchaseDocumentForm.warehouse_id = warehouse.id;
            }
        }
    }

    startEditInventory(row) {
        this.state.editingInventoryId = row.id;
        this.state.inventoryEdit = {
            sku: row["SKU"],
            name: row["名称"],
            category: row["分类"],
            warehouse: row["仓库"],
            quantity: row["库存"],
            unit_cost: Number(String(row["单价"]).replace(/[^\d.]/g, "")) || 0,
            low_threshold: row["低库存阈值"],
        };
    }

    cancelEditInventory() {
        this.state.editingInventoryId = null;
        this.state.inventoryEdit = {};
    }

    async saveInventoryItem(row) {
        await this.runAction("/garment/app/inventory/item/update", {
            item_id: row.id,
            values: this.state.inventoryEdit,
        });
        this.cancelEditInventory();
    }

    async deleteInventoryItem(row) {
        if (!window.confirm(`确认删除物料 ${row["SKU"]} / ${row["名称"]} 吗？`)) {
            return;
        }
        await this.runAction("/garment/app/inventory/item/delete", { item_id: row.id });
        if (this.state.selectedInventoryId === row.id) {
            this.state.selectedInventoryId = null;
        }
    }

    handleInventoryAction(row, action) {
        if (action === "edit") {
            this.startEditInventory(row);
        } else if (action === "delete") {
            this.deleteInventoryItem(row);
        }
    }

    async saveWarehouse() {
        await this.runAction("/garment/app/warehouse/save", {
            warehouse_id: this.state.editingWarehouseId,
            values: this.state.warehouseForm,
        });
        this.state.editingWarehouseId = null;
        this.state.warehouseForm = {
            code: "",
            name: "",
            contact_name: "",
            contact_phone: "",
            address: "",
            email: "",
            zip_code: "",
            note: "",
            is_default: false,
            usage: "both",
            active: true,
        };
    }

    startEditWarehouse(row) {
        this.state.editingWarehouseId = row.id;
        this.state.warehouseForm = {
            code: row["编号"] || "",
            name: row["名称"] || "",
            contact_name: row["联系人"] || "",
            contact_phone: row["联系电话"] || "",
            address: row["联系地址"] || "",
            email: row["邮箱"] || "",
            zip_code: row["邮编"] || "",
            note: row["备注"] || "",
            is_default: Boolean(row["默认仓库"]),
            usage: row.usage || "both",
            active: row["状态"] !== "停用",
        };
    }

    cancelEditWarehouse() {
        this.state.editingWarehouseId = null;
        this.state.warehouseForm = {
            code: "",
            name: "",
            contact_name: "",
            contact_phone: "",
            address: "",
            email: "",
            zip_code: "",
            note: "",
            is_default: false,
            usage: "both",
            active: true,
        };
    }

    async deleteWarehouse(row) {
        if (!window.confirm(`确认删除仓库 ${row["编号"]} / ${row["名称"]} 吗？`)) {
            return;
        }
        await this.runAction("/garment/app/warehouse/delete", { warehouse_id: row.id });
    }

    handleWarehouseAction(row, action) {
        if (action === "edit") {
            this.startEditWarehouse(row);
        } else if (action === "delete") {
            this.deleteWarehouse(row);
        }
    }

    async saveConfigOption(type = null) {
        if (type) {
            this.state.configForm.config_type = type;
        }
        await this.runAction("/garment/app/config/save", { values: this.state.configForm });
        this.state.configForm = {
            config_type: this.state.configForm.config_type,
            name: "",
            sequence: 10,
            active: true,
        };
    }

    editConfigOption(row, type) {
        this.state.configForm = {
            config_id: row.id,
            config_type: type,
            name: row["名称"] || "",
            sequence: row["排序"] || 10,
            active: row["状态"] !== "停用",
        };
    }

    async deleteConfigOption(row) {
        if (!window.confirm(`确认删除配置 ${row["名称"]} 吗？`)) {
            return;
        }
        await this.runAction("/garment/app/config/delete", { config_id: row.id });
    }

    async saveEditedConfigOption() {
        await this.runAction("/garment/app/config/save", {
            config_id: this.state.configForm.config_id,
            values: this.state.configForm,
        });
        this.state.configForm = {
            config_type: this.state.configForm.config_type,
            name: "",
            sequence: 10,
            active: true,
        };
    }

    editAccount(row) {
        this.state.accountForm = {
            account_id: row.id,
            name: row["名称"] || "",
            login: row["登录名"] || "",
            password: "",
            role: row.role || "attendance",
            active: row["状态"] !== "停用",
        };
    }

    resetAccountForm() {
        this.state.accountForm = {
            account_id: null,
            name: "",
            login: "",
            password: "",
            role: "attendance",
            active: true,
        };
    }

    async saveAccount() {
        const accountId = this.state.accountForm.account_id;
        await this.runAction("/garment/app/account/save", {
            account_id: accountId,
            values: this.state.accountForm,
        });
        this.resetAccountForm();
    }

    getExceptionEdit(row, field) {
        const edits = this.state.exceptionEdits[row.id] || {};
        return edits[field] ?? row[field] ?? "";
    }

    setExceptionEdit(row, field, value) {
        if (!this.state.exceptionEdits[row.id]) {
            this.state.exceptionEdits[row.id] = {};
        }
        this.state.exceptionEdits[row.id][field] = value;
    }

    async repairException(row) {
        await this.runAction("/garment/app/attendance/exception/update", {
            exception_id: row.id,
            values: {
                employee_code: this.getExceptionEdit(row, "员工ID"),
                employee_name: this.getExceptionEdit(row, "姓名"),
                morning_check_in_raw: this.getExceptionEdit(row, "早班签到"),
                morning_check_out_raw: this.getExceptionEdit(row, "早班签离"),
                evening_check_in_raw: this.getExceptionEdit(row, "晚班签到"),
                evening_check_out_raw: this.getExceptionEdit(row, "晚班签离"),
            },
        });
    }

    exportInventoryMoves() {
        const rows = this.inventoryMoveRows;
        if (!rows.length) {
            return;
        }
        const headers = ["日期", "SKU", "名称", "类型", "数量", "单号"];
        this.downloadCsv("库存流水.csv", headers, rows);
    }

    exportStockDocuments() {
        const rows = this.stockDocumentRows;
        const headers = ["业务日期", "单据类型", "单据编号", "关联订单号", "往来单位", "商品类型", "出退货商品", "数量", "折扣金额", "应付金额", "实付金额", "本单欠款", "结算方式", "需要发票", "备注"];
        this.downloadCsv("出退货单据.csv", headers, rows);
    }

    exportPurchaseDocuments() {
        const rows = this.purchaseDocumentRows;
        const headers = ["业务日期", "单据类型", "单据编号", "关联订单号", "供应商名称", "商品类型", "进退货商品", "数量", "折扣金额", "应付金额", "实付金额", "本单欠款", "结算方式", "需要发票", "备注"];
        this.downloadCsv("进货库存单据.csv", headers, rows);
    }

    downloadCsv(filename, headers, rows) {
        const csv = [headers.join(",")]
            .concat(rows.map((row) => headers.map((key) => `"${String(row[key] ?? "").replaceAll('"', '""')}"`).join(",")))
            .join("\n");
        const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = filename;
        link.click();
        URL.revokeObjectURL(url);
    }

    exportCurrentTable() {
        const rows = this.activeRows;
        if (!rows.length) {
            return;
        }
        const headers = Object.keys(rows[0]).filter((key) => !["id", "wage_ids", "计算明细"].includes(key));
        const csv = [headers.join(",")]
            .concat(rows.map((row) => headers.map((key) => `"${String(row[key] ?? "").replaceAll('"', '""')}"`).join(",")))
            .join("\n");
        const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = `${this.pageTitle}.csv`;
        link.click();
        URL.revokeObjectURL(url);
    }
}

async function start() {
    await whenReady();
    const target = document.getElementById("garment_app_root") || document.body;
    const app = new App(GarmentApp, { getTemplate });
    app.mount(target);
}

start();
