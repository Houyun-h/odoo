# 本地 Odoo 开发启动说明

本文档记录当前这台机器上的本地 Odoo 19 开发环境。

## 目录

- 项目目录：`/Users/houyun/Documents/projects/odoo`
- Python 虚拟环境：`.venv`
- PostgreSQL 安装目录：`/Users/houyun/.local/pgsql-16.4`
- PostgreSQL 数据目录：`/Users/houyun/.local/odoo-pgdata`
- Odoo 配置文件：`odoo-dev.conf`
- Odoo 日志文件：`/Users/houyun/.local/odoo-server.log`

## 进入项目和虚拟环境

```bash
cd /Users/houyun/Documents/projects/odoo
source .venv/bin/activate
```

看到命令行前面出现 `(.venv)` 后，表示已经进入虚拟环境。

退出虚拟环境：

```bash
deactivate
```

## 启动 PostgreSQL

```bash
/Users/houyun/.local/pgsql-16.4/bin/pg_ctl \
  -D /Users/houyun/.local/odoo-pgdata \
  -l /Users/houyun/.local/odoo-pgdata/postgres.log \
  start
```

检查 PostgreSQL 是否启动：

```bash
/Users/houyun/.local/pgsql-16.4/bin/pg_isready -h 127.0.0.1 -p 5433 -U odoo
```

正常输出：

```text
127.0.0.1:5433 - accepting connections
```

## 启动 Odoo

先进入项目目录：

```bash
cd /Users/houyun/Documents/projects/odoo
```

启动服务：

```bash
.venv/bin/python odoo-bin -c odoo-dev.conf -d odoo_garment_dev
```

浏览器打开：

```text
http://127.0.0.1:8069
```

登录信息：

```text
数据库：odoo_garment_dev
用户名：admin
密码：admin
```

## 停止服务

停止 Odoo：

在运行 Odoo 的终端按 `Ctrl+C`。

停止 PostgreSQL：

```bash
/Users/houyun/.local/pgsql-16.4/bin/pg_ctl \
  -D /Users/houyun/.local/odoo-pgdata \
  stop
```

## 当前已安装模块

```text
base
web
hr
hr_attendance
stock
```

## 中文化命令

加载简体中文语言包：

```bash
cd /Users/houyun/Documents/projects/odoo
.venv/bin/python odoo-bin i18n loadlang \
  -c odoo-dev.conf \
  -d odoo_garment_dev \
  -l zh_CN
```

把管理员账号语言改为简体中文：

```bash
/Users/houyun/.local/pgsql-16.4/bin/psql \
  -h 127.0.0.1 \
  -p 5433 \
  -U odoo \
  -d odoo_garment_dev \
  -c "update res_partner p set lang = 'zh_CN', tz = 'Asia/Shanghai' from res_users u where u.partner_id = p.id and u.login = 'admin';"
```

## 自定义考勤工资模块

模块目录：

```text
custom_addons/garment_attendance_pay
```

更新模块和运行测试：

```bash
cd /Users/houyun/Documents/projects/odoo
.venv/bin/python odoo-bin \
  -c odoo-dev.conf \
  -d odoo_garment_dev \
  -u garment_attendance_pay \
  --test-enable \
  --test-tags /garment_attendance_pay \
  --stop-after-init
```

当前已实现两个 JSON-RPC API，调用前需要先登录 Odoo，WPF WebView2 可以复用登录后的浏览器会话。

上传打卡数据并计算工资：

```text
POST http://127.0.0.1:8069/garment/api/attendance/upload
```

请求体：

```json
{
  "jsonrpc": "2.0",
  "method": "call",
  "params": {
    "records": [
      {
        "name": "张三",
        "employee_code": "800901",
        "morning_check_in": "20260701-8.29",
        "morning_check_out": "20260701-12.32",
        "evening_check_in": "20260701-13.27",
        "evening_check_out": "20260701-21.08",
        "pay_type": "hourly",
        "hourly_rate": 30,
        "rounding": "floor"
      }
    ],
    "rule": {
      "name": "默认服装厂考勤规则",
      "morning_start": "08:30",
      "morning_end": "12:30",
      "evening_start": "13:30",
      "evening_end": "21:30"
    }
  }
}
```

返回结果里会包含 `wages`，例如张三这条数据会按向下取整得到 `worked_hours = 11.0`，`total_wage = 330.0`，并记录 `early_leave_count = 1`。

查询某天工资结果：

```text
POST http://127.0.0.1:8069/garment/api/wage/compute
```

请求体：

```json
{
  "jsonrpc": "2.0",
  "method": "call",
  "params": {
    "employee_code": "800901",
    "work_date": "2026-07-01"
  }
}
```

注意：晚班时间现在要求使用 24 小时制，比如 `20260701-13.27`。如果传 `20260701-1.27`，服务会拒绝并提示使用 24 小时制。
