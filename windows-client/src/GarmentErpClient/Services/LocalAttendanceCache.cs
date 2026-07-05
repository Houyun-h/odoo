using System.IO;
using GarmentErpClient.Models;
using Microsoft.Data.Sqlite;

namespace GarmentErpClient.Services;

public sealed class LocalAttendanceCache
{
    private readonly string _databasePath;

    public LocalAttendanceCache()
    {
        var appData = Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData);
        var directory = Path.Combine(appData, "GarmentErpClient");
        Directory.CreateDirectory(directory);
        _databasePath = Path.Combine(directory, "attendance-cache.db");
    }

    public async Task InitializeAsync(CancellationToken cancellationToken = default)
    {
        await using var connection = CreateConnection();
        await connection.OpenAsync(cancellationToken);

        var command = connection.CreateCommand();
        command.CommandText = """
            CREATE TABLE IF NOT EXISTS attendance_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                work_date TEXT NOT NULL,
                employee_code TEXT NOT NULL,
                employee_name TEXT NOT NULL,
                morning_check_in TEXT NOT NULL,
                morning_check_out TEXT NOT NULL,
                evening_check_in TEXT NOT NULL,
                evening_check_out TEXT NOT NULL,
                hourly_rate REAL NOT NULL DEFAULT 0,
                piece_quantity REAL NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                synced_at TEXT NULL
            );
            """;
        await command.ExecuteNonQueryAsync(cancellationToken);
    }

    public async Task<long> EnqueueAsync(AttendancePunchRecord record, CancellationToken cancellationToken = default)
    {
        await InitializeAsync(cancellationToken);
        await using var connection = CreateConnection();
        await connection.OpenAsync(cancellationToken);

        var command = connection.CreateCommand();
        command.CommandText = """
            INSERT INTO attendance_queue (
                work_date, employee_code, employee_name,
                morning_check_in, morning_check_out, evening_check_in, evening_check_out,
                hourly_rate, piece_quantity, created_at
            ) VALUES (
                $workDate, $employeeCode, $employeeName,
                $morningCheckIn, $morningCheckOut, $eveningCheckIn, $eveningCheckOut,
                $hourlyRate, $pieceQuantity, $createdAt
            );
            SELECT last_insert_rowid();
            """;
        command.Parameters.AddWithValue("$workDate", record.WorkDate.ToString("yyyy-MM-dd"));
        command.Parameters.AddWithValue("$employeeCode", record.EmployeeCode);
        command.Parameters.AddWithValue("$employeeName", record.EmployeeName);
        command.Parameters.AddWithValue("$morningCheckIn", record.MorningCheckIn);
        command.Parameters.AddWithValue("$morningCheckOut", record.MorningCheckOut);
        command.Parameters.AddWithValue("$eveningCheckIn", record.EveningCheckIn);
        command.Parameters.AddWithValue("$eveningCheckOut", record.EveningCheckOut);
        command.Parameters.AddWithValue("$hourlyRate", record.HourlyRate);
        command.Parameters.AddWithValue("$pieceQuantity", record.PieceQuantity);
        command.Parameters.AddWithValue("$createdAt", record.CreatedAt.ToString("O"));

        var id = (long)(await command.ExecuteScalarAsync(cancellationToken) ?? 0L);
        record.Id = id;
        return id;
    }

    public async Task<IReadOnlyList<AttendancePunchRecord>> GetPendingAsync(int limit, CancellationToken cancellationToken = default)
    {
        await InitializeAsync(cancellationToken);
        await using var connection = CreateConnection();
        await connection.OpenAsync(cancellationToken);

        var command = connection.CreateCommand();
        command.CommandText = """
            SELECT id, work_date, employee_code, employee_name,
                   morning_check_in, morning_check_out, evening_check_in, evening_check_out,
                   hourly_rate, piece_quantity, created_at
            FROM attendance_queue
            WHERE synced_at IS NULL
            ORDER BY id
            LIMIT $limit;
            """;
        command.Parameters.AddWithValue("$limit", Math.Max(1, limit));

        var records = new List<AttendancePunchRecord>();
        await using var reader = await command.ExecuteReaderAsync(cancellationToken);
        while (await reader.ReadAsync(cancellationToken))
        {
            records.Add(new AttendancePunchRecord
            {
                Id = reader.GetInt64(0),
                WorkDate = DateOnly.Parse(reader.GetString(1)),
                EmployeeCode = reader.GetString(2),
                EmployeeName = reader.GetString(3),
                MorningCheckIn = reader.GetString(4),
                MorningCheckOut = reader.GetString(5),
                EveningCheckIn = reader.GetString(6),
                EveningCheckOut = reader.GetString(7),
                HourlyRate = reader.GetDecimal(8),
                PieceQuantity = reader.GetDecimal(9),
                CreatedAt = DateTime.Parse(reader.GetString(10))
            });
        }

        return records;
    }

    public async Task MarkSyncedAsync(IEnumerable<long> ids, CancellationToken cancellationToken = default)
    {
        var idList = ids.Where(id => id > 0).Distinct().ToArray();
        if (idList.Length == 0)
        {
            return;
        }

        await using var connection = CreateConnection();
        await connection.OpenAsync(cancellationToken);
        await using var transaction = await connection.BeginTransactionAsync(cancellationToken);

        foreach (var id in idList)
        {
            var command = connection.CreateCommand();
            command.Transaction = (SqliteTransaction)transaction;
            command.CommandText = "UPDATE attendance_queue SET synced_at = $syncedAt WHERE id = $id";
            command.Parameters.AddWithValue("$syncedAt", DateTime.Now.ToString("O"));
            command.Parameters.AddWithValue("$id", id);
            await command.ExecuteNonQueryAsync(cancellationToken);
        }

        await transaction.CommitAsync(cancellationToken);
    }

    private SqliteConnection CreateConnection()
    {
        return new SqliteConnection($"Data Source={_databasePath}");
    }
}
