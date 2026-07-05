# 服装生产管理 Windows 客户端

这个目录是 Windows 桌面客户端。它使用 **WPF + WebView2** 打开现有 Odoo 页面，所以当前网页端支持的员工、考勤、工资、产品库存、进货库存、库位管理和系统设置，在 Windows 软件里都会继续可用。

权限不在 Windows 客户端里重复实现，仍然使用 Odoo 登录和 Odoo 用户组：

- 老板/管理员：系统设置、权限和全部业务数据
- 行政：员工管理、导入考勤、处理异常和发起工资计算
- 财务：工资复核、工资导出和员工薪资配置查看
- 仓管：产品库存、进货库存、出退货和库位
- 只读：查看经营首页和业务列表

## Windows 环境

在 Windows 电脑上安装：

1. Visual Studio 2022
2. Visual Studio 工作负载选择 `.NET desktop development`
3. Microsoft Edge WebView2 Runtime
4. Git，可选；不用 Git 也可以直接复制整个项目目录

## 运行

在 Windows 上打开：

```text
windows-client/GarmentErpClient.sln
```

然后把 `GarmentErpClient` 设置为启动项目，点击运行。

也可以在 Windows PowerShell 里运行：

```powershell
cd windows-client
dotnet restore
dotnet run --project src/GarmentErpClient/GarmentErpClient.csproj
```

## 连接本机或 Mac 上的 Odoo

默认地址是：

```text
http://127.0.0.1:8069
```

如果 Odoo 跑在 Windows 本机，这个地址可以直接用。

如果 Odoo 跑在 Mac 上，Windows 电脑不能用 `127.0.0.1` 访问 Mac，需要在客户端右上角点“设置”，改成 Mac 的局域网 IP，例如：

```text
http://192.168.1.23:8069
```

Mac 上继续用：

```bash
.venv/bin/python odoo-bin -c odoo-dev.conf -d odoo_garment_dev
```

并确保 Windows 和 Mac 在同一个局域网。

## 登录和权限

客户端启动后会打开：

```text
/garment/app
```

如果未登录，会进入 Odoo 登录页。登录成功后，页面会进入服装生产管理。页面能看到什么菜单、能不能操作员工/考勤/工资/仓库，全部由 Odoo session 和后端接口控制。

## 本地考勤缓存

客户端已经预留 SQLite 本地缓存：

```text
%APPDATA%/GarmentErpClient/attendance-cache.db
```

后续接入真实打卡机时，打卡机读取到的数据可以先写入 `attendance_queue`。点击“同步考勤”后，客户端会使用当前 WebView2 里的 Odoo 登录 cookie 调用：

```text
/garment/app/attendance/import
```

同步成功后会把本地记录标记为已同步。

## 测试

Windows 上运行：

```powershell
cd windows-client
dotnet test
```

Mac 上当前没有安装 `dotnet`，可以先运行仓库里的脚手架检查：

```bash
.venv/bin/python tests/test_windows_client_scaffold.py
```

## 打包

Windows 上可以发布单目录程序：

```powershell
cd windows-client
dotnet publish src/GarmentErpClient/GarmentErpClient.csproj -c Release -r win-x64 --self-contained false
```

输出目录在：

```text
src/GarmentErpClient/bin/Release/net8.0-windows/win-x64/publish
```
