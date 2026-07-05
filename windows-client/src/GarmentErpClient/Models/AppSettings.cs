namespace GarmentErpClient.Models;

public sealed class AppSettings
{
    public string ServerBaseUrl { get; set; } = "http://127.0.0.1:8069";

    public string GarmentAppPath { get; set; } = "/garment/app";

    public int SyncBatchSize { get; set; } = 50;

    public Uri ToGarmentAppUri()
    {
        var baseUrl = NormalizeBaseUrl(ServerBaseUrl);
        var path = string.IsNullOrWhiteSpace(GarmentAppPath) ? "/garment/app" : GarmentAppPath.Trim();
        if (!path.StartsWith("/", StringComparison.Ordinal))
        {
            path = "/" + path;
        }

        return new Uri(baseUrl + path);
    }

    public static string NormalizeBaseUrl(string value)
    {
        var url = string.IsNullOrWhiteSpace(value) ? "http://127.0.0.1:8069" : value.Trim();
        return url.TrimEnd('/');
    }
}
