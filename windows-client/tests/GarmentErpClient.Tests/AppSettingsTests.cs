using GarmentErpClient.Models;
using Xunit;

namespace GarmentErpClient.Tests;

public sealed class AppSettingsTests
{
    [Fact]
    public void ToGarmentAppUri_CombinesServerAndAppPath()
    {
        var settings = new AppSettings
        {
            ServerBaseUrl = "http://192.168.1.23:8069/",
            GarmentAppPath = "garment/app"
        };

        Assert.Equal("http://192.168.1.23:8069/garment/app", settings.ToGarmentAppUri().ToString());
    }

    [Fact]
    public void ToOdooRow_UsesExistingAttendanceImportFieldNames()
    {
        var record = new AttendancePunchRecord
        {
            WorkDate = new DateOnly(2026, 7, 5),
            EmployeeCode = "800901",
            EmployeeName = "张三",
            MorningCheckIn = "08:30",
            MorningCheckOut = "12:30",
            EveningCheckIn = "13:30",
            EveningCheckOut = "21:30",
            HourlyRate = 30
        };

        var row = record.ToOdooRow();

        Assert.Equal("2026-07-05", row["work_date"]);
        Assert.Equal("800901", row["employee_code"]);
        Assert.Equal("张三", row["name"]);
        Assert.Equal("08:30", row["morning_check_in"]);
        Assert.Equal(30m, row["hourly_rate"]);
    }
}
