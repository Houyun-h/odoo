using System.Net;
using System.Net.Http;
using System.Text;
using System.Text.Json;

namespace GarmentErpClient.Services;

public sealed class OdooJsonRpcClient
{
    private readonly CookieContainer _cookies = new();
    private readonly HttpClient _httpClient;

    public OdooJsonRpcClient()
    {
        var handler = new HttpClientHandler
        {
            CookieContainer = _cookies,
            UseCookies = true
        };
        _httpClient = new HttpClient(handler);
    }

    public void ReplaceCookies(Uri serverBaseUri, IEnumerable<Cookie> cookies)
    {
        foreach (var cookie in cookies)
        {
            var copy = new Cookie(cookie.Name, cookie.Value, string.IsNullOrWhiteSpace(cookie.Path) ? "/" : cookie.Path, serverBaseUri.Host)
            {
                Secure = cookie.Secure,
                HttpOnly = cookie.HttpOnly
            };
            _cookies.Add(serverBaseUri, copy);
        }
    }

    public async Task<JsonDocument> PostAsync(Uri url, object parameters, CancellationToken cancellationToken = default)
    {
        var payload = new
        {
            jsonrpc = "2.0",
            method = "call",
            @params = parameters,
            id = Guid.NewGuid().ToString("N")
        };
        var json = JsonSerializer.Serialize(payload);
        using var content = new StringContent(json, Encoding.UTF8, "application/json");
        using var response = await _httpClient.PostAsync(url, content, cancellationToken);
        response.EnsureSuccessStatusCode();

        var responseText = await response.Content.ReadAsStringAsync(cancellationToken);
        var document = JsonDocument.Parse(responseText);
        if (document.RootElement.TryGetProperty("error", out var error))
        {
            throw new InvalidOperationException(error.ToString());
        }
        return document;
    }
}
