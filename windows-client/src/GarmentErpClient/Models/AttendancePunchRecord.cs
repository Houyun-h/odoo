namespace GarmentErpClient.Models;

public sealed class AttendancePunchRecord
{
    public long Id { get; set; }

    public DateOnly WorkDate { get; set; } = DateOnly.FromDateTime(DateTime.Today);

    public string EmployeeCode { get; set; } = "";

    public string EmployeeName { get; set; } = "";

    public string MorningCheckIn { get; set; } = "";

    public string MorningCheckOut { get; set; } = "";

    public string EveningCheckIn { get; set; } = "";

    public string EveningCheckOut { get; set; } = "";

    public decimal HourlyRate { get; set; }

    public decimal PieceQuantity { get; set; }

    public DateTime CreatedAt { get; set; } = DateTime.Now;

    public Dictionary<string, object?> ToOdooRow()
    {
        return new Dictionary<string, object?>
        {
            ["work_date"] = WorkDate.ToString("yyyy-MM-dd"),
            ["employee_code"] = EmployeeCode,
            ["name"] = EmployeeName,
            ["morning_check_in"] = MorningCheckIn,
            ["morning_check_out"] = MorningCheckOut,
            ["evening_check_in"] = EveningCheckIn,
            ["evening_check_out"] = EveningCheckOut,
            ["hourly_rate"] = HourlyRate,
            ["piece_quantity"] = PieceQuantity
        };
    }
}
