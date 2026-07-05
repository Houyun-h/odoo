using System.Windows;
using GarmentErpClient.Models;

namespace GarmentErpClient;

public partial class SettingsWindow : Window
{
    public AppSettings Settings { get; private set; }

    public SettingsWindow(AppSettings settings)
    {
        InitializeComponent();
        Settings = new AppSettings
        {
            ServerBaseUrl = settings.ServerBaseUrl,
            GarmentAppPath = settings.GarmentAppPath,
            SyncBatchSize = settings.SyncBatchSize
        };
        ServerBaseUrlTextBox.Text = Settings.ServerBaseUrl;
    }

    private void SaveButton_Click(object sender, RoutedEventArgs e)
    {
        var value = ServerBaseUrlTextBox.Text.Trim();
        if (!Uri.TryCreate(value, UriKind.Absolute, out var uri) || string.IsNullOrWhiteSpace(uri.Host))
        {
            MessageBox.Show(this, "请输入正确的 ERP 服务地址。", "地址错误", MessageBoxButton.OK, MessageBoxImage.Warning);
            return;
        }

        Settings.ServerBaseUrl = AppSettings.NormalizeBaseUrl(value);
        DialogResult = true;
    }

    private void CancelButton_Click(object sender, RoutedEventArgs e)
    {
        DialogResult = false;
    }
}
