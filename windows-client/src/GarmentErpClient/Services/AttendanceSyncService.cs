using System.Net;
using GarmentErpClient.Models;

namespace GarmentErpClient.Services;

public sealed class AttendanceSyncService
{
    private readonly LocalAttendanceCache _cache;
    private readonly OdooJsonRpcClient _odooClient;

    public AttendanceSyncService(LocalAttendanceCache cache, OdooJsonRpcClient odooClient)
    {
        _cache = cache;
        _odooClient = odooClient;
    }

    public async Task<int> SyncPendingAsync(AppSettings settings, IEnumerable<Cookie> sessionCookies, CancellationToken cancellationToken = default)
    {
        var baseUri = new Uri(AppSettings.NormalizeBaseUrl(settings.ServerBaseUrl));
        _odooClient.ReplaceCookies(baseUri, sessionCookies);

        var pending = await _cache.GetPendingAsync(settings.SyncBatchSize, cancellationToken);
        if (pending.Count == 0)
        {
            return 0;
        }

        var rows = pending.Select(record => record.ToOdooRow()).ToArray();
        var endpoint = new Uri(baseUri, "/garment/app/attendance/import");
        await _odooClient.PostAsync(endpoint, new { rows }, cancellationToken);
        await _cache.MarkSyncedAsync(pending.Select(record => record.Id), cancellationToken);
        return pending.Count;
    }
}
