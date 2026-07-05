import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLIENT = ROOT / "windows-client"


def read(relative_path):
    return (CLIENT / relative_path).read_text(encoding="utf-8")


class TestWindowsClientScaffold(unittest.TestCase):
    def test_wpf_client_project_declares_webview2_sqlite_and_windows_target(self):
        project = read("src/GarmentErpClient/GarmentErpClient.csproj")

        self.assertIn("<TargetFramework>net8.0-windows</TargetFramework>", project)
        self.assertIn("<UseWPF>true</UseWPF>", project)
        self.assertIn("Microsoft.Web.WebView2", project)
        self.assertIn("Microsoft.Data.Sqlite", project)

    def test_main_window_loads_existing_garment_app_in_webview2(self):
        xaml = read("src/GarmentErpClient/MainWindow.xaml")
        code = read("src/GarmentErpClient/MainWindow.xaml.cs")

        self.assertIn("WebView2", xaml)
        self.assertIn("ErpWebView", xaml)
        self.assertIn("EnsureCoreWebView2Async", code)
        self.assertIn("ToGarmentAppUri", code)
        self.assertIn("/garment/app", read("src/GarmentErpClient/appsettings.json"))

    def test_native_services_cover_config_local_cache_and_attendance_sync(self):
        expected_files = [
            "src/GarmentErpClient/Models/AppSettings.cs",
            "src/GarmentErpClient/Models/AttendancePunchRecord.cs",
            "src/GarmentErpClient/Services/AppSettingsService.cs",
            "src/GarmentErpClient/Services/LocalAttendanceCache.cs",
            "src/GarmentErpClient/Services/OdooJsonRpcClient.cs",
            "src/GarmentErpClient/Services/AttendanceSyncService.cs",
        ]

        for relative_path in expected_files:
            self.assertTrue((CLIENT / relative_path).exists(), relative_path)

        sync_service = read("src/GarmentErpClient/Services/AttendanceSyncService.cs")
        cache = read("src/GarmentErpClient/Services/LocalAttendanceCache.cs")

        self.assertIn("/garment/app/attendance/import", sync_service)
        self.assertIn("CREATE TABLE IF NOT EXISTS attendance_queue", cache)
        self.assertIn("MarkSyncedAsync", cache)

    def test_windows_readme_documents_setup_and_mac_to_windows_debug_flow(self):
        readme = read("README.md")

        self.assertIn("Visual Studio 2022", readme)
        self.assertIn("WebView2 Runtime", readme)
        self.assertIn("http://127.0.0.1:8069", readme)
        self.assertIn("Mac", readme)


if __name__ == "__main__":
    unittest.main()
