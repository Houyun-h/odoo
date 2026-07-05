using System.IO;
using System.Text.Json;
using GarmentErpClient.Models;

namespace GarmentErpClient.Services;

public sealed class AppSettingsService
{
    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        PropertyNamingPolicy = null,
        WriteIndented = true
    };

    public string SettingsPath { get; }

    public AppSettingsService()
    {
        var appData = Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData);
        var directory = Path.Combine(appData, "GarmentErpClient");
        Directory.CreateDirectory(directory);
        SettingsPath = Path.Combine(directory, "appsettings.json");
    }

    public async Task<AppSettings> LoadAsync(CancellationToken cancellationToken = default)
    {
        if (File.Exists(SettingsPath))
        {
            await using var userStream = File.OpenRead(SettingsPath);
            var userSettings = await JsonSerializer.DeserializeAsync<AppSettings>(userStream, JsonOptions, cancellationToken);
            if (userSettings is not null)
            {
                return Normalize(userSettings);
            }
        }

        var defaultPath = Path.Combine(AppContext.BaseDirectory, "appsettings.json");
        if (File.Exists(defaultPath))
        {
            await using var defaultStream = File.OpenRead(defaultPath);
            var defaultSettings = await JsonSerializer.DeserializeAsync<AppSettings>(defaultStream, JsonOptions, cancellationToken);
            if (defaultSettings is not null)
            {
                await SaveAsync(defaultSettings, cancellationToken);
                return Normalize(defaultSettings);
            }
        }

        var fallback = new AppSettings();
        await SaveAsync(fallback, cancellationToken);
        return fallback;
    }

    public async Task SaveAsync(AppSettings settings, CancellationToken cancellationToken = default)
    {
        var normalized = Normalize(settings);
        await using var stream = File.Create(SettingsPath);
        await JsonSerializer.SerializeAsync(stream, normalized, JsonOptions, cancellationToken);
    }

    private static AppSettings Normalize(AppSettings settings)
    {
        settings.ServerBaseUrl = AppSettings.NormalizeBaseUrl(settings.ServerBaseUrl);
        settings.GarmentAppPath = string.IsNullOrWhiteSpace(settings.GarmentAppPath) ? "/garment/app" : settings.GarmentAppPath.Trim();
        settings.SyncBatchSize = settings.SyncBatchSize <= 0 ? 50 : settings.SyncBatchSize;
        return settings;
    }
}
