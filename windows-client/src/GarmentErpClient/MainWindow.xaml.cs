using System.IO;
using System.Net;
using System.Windows;
using GarmentErpClient.Models;
using GarmentErpClient.Services;
using Microsoft.Web.WebView2.Core;

namespace GarmentErpClient;

public partial class MainWindow : Window
{
    private readonly AppSettingsService _settingsService = new();
    private readonly LocalAttendanceCache _attendanceCache = new();
    private readonly OdooJsonRpcClient _odooClient = new();
    private AppSettings _settings = new();

    public MainWindow()
    {
        InitializeComponent();
        Loaded += MainWindow_Loaded;
    }

    private async void MainWindow_Loaded(object sender, RoutedEventArgs e)
    {
        try
        {
            _settings = await _settingsService.LoadAsync();
            await _attendanceCache.InitializeAsync();
            await InitializeWebViewAsync();
            NavigateToErp();
        }
        catch (Exception ex)
        {
            SetStatus("启动失败：" + ex.Message);
            MessageBox.Show(this, ex.Message, "启动失败", MessageBoxButton.OK, MessageBoxImage.Error);
        }
    }

    private async Task InitializeWebViewAsync()
    {
        var userDataFolder = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),
            "GarmentErpClient",
            "WebView2");
        Directory.CreateDirectory(userDataFolder);

        var environment = await CoreWebView2Environment.CreateAsync(userDataFolder: userDataFolder);
        await ErpWebView.EnsureCoreWebView2Async(environment);
        ErpWebView.CoreWebView2.NewWindowRequested += (_, args) =>
        {
            args.Handled = true;
            ErpWebView.CoreWebView2.Navigate(args.Uri);
        };
        ErpWebView.CoreWebView2.NavigationStarting += (_, args) => SetStatus("正在打开：" + args.Uri);
        ErpWebView.CoreWebView2.NavigationCompleted += (_, args) =>
        {
            SetStatus(args.IsSuccess ? "页面已加载" : "页面加载失败");
        };
    }

    private void NavigateToErp()
    {
        var uri = _settings.ToGarmentAppUri();
        AddressText.Text = uri.ToString();
        ErpWebView.Source = uri;
    }

    private void ReloadButton_Click(object sender, RoutedEventArgs e)
    {
        if (ErpWebView.CoreWebView2 is null)
        {
            NavigateToErp();
            return;
        }

        ErpWebView.Reload();
    }

    private async void SyncButton_Click(object sender, RoutedEventArgs e)
    {
        try
        {
            if (ErpWebView.CoreWebView2 is null)
            {
                SetStatus("页面尚未加载，无法同步");
                return;
            }

            var cookies = await GetSessionCookiesAsync();
            var syncService = new AttendanceSyncService(_attendanceCache, _odooClient);
            var count = await syncService.SyncPendingAsync(_settings, cookies);
            SetStatus(count == 0 ? "没有待同步考勤" : $"已同步 {count} 条考勤");
            ErpWebView.Reload();
        }
        catch (Exception ex)
        {
            SetStatus("同步失败：" + ex.Message);
            MessageBox.Show(this, "请确认已登录 ERP，并且当前账号有考勤导入权限。\n\n" + ex.Message, "同步失败", MessageBoxButton.OK, MessageBoxImage.Warning);
        }
    }

    private async Task<IReadOnlyList<Cookie>> GetSessionCookiesAsync()
    {
        var cookies = await ErpWebView.CoreWebView2.CookieManager.GetCookiesAsync(AppSettings.NormalizeBaseUrl(_settings.ServerBaseUrl));
        return cookies.Select(cookie => new Cookie(cookie.Name, cookie.Value, string.IsNullOrWhiteSpace(cookie.Path) ? "/" : cookie.Path, new Uri(_settings.ServerBaseUrl).Host)
        {
            Secure = cookie.IsSecure,
            HttpOnly = cookie.IsHttpOnly
        }).ToArray();
    }

    private async void SettingsButton_Click(object sender, RoutedEventArgs e)
    {
        var dialog = new SettingsWindow(_settings)
        {
            Owner = this
        };
        if (dialog.ShowDialog() != true)
        {
            return;
        }

        _settings = dialog.Settings;
        await _settingsService.SaveAsync(_settings);
        NavigateToErp();
        SetStatus("设置已保存");
    }

    private void SetStatus(string message)
    {
        StatusText.Text = message;
    }
}
