using System.Globalization;
using Microsoft.Data.Sqlite;
using TodoWidget.Models;

namespace TodoWidget.Services;

/// <summary>SQLite 本地存储。数据目录：%LOCALAPPDATA%\TodoWidget\todo.db</summary>
public sealed class Database
{
    private readonly string _connectionString;

    public Database()
    {
        var dir = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "TodoWidget");
        Directory.CreateDirectory(dir);
        _connectionString = new SqliteConnectionStringBuilder
        {
            DataSource = Path.Combine(dir, "todo.db"),
        }.ToString();
        Initialize();
    }

    private void Initialize()
    {
        using var conn = Open();
        using var cmd = conn.CreateCommand();
        cmd.CommandText = """
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                due_at TEXT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                snooze_until TEXT NULL,
                last_notified_at TEXT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """;
        cmd.ExecuteNonQuery();
    }

    private SqliteConnection Open()
    {
        var conn = new SqliteConnection(_connectionString);
        conn.Open();
        return conn;
    }

    private static string Fmt(DateTimeOffset dt) => dt.ToString("o", CultureInfo.InvariantCulture);

    private static DateTimeOffset Parse(string s) =>
        DateTimeOffset.Parse(s, CultureInfo.InvariantCulture, DateTimeStyles.RoundtripKind);

    private const string SelectColumns =
        "id, title, due_at, status, snooze_until, last_notified_at, created_at, updated_at";

    public List<TodoTask> GetAll()
    {
        var result = new List<TodoTask>();
        using var conn = Open();
        using var cmd = conn.CreateCommand();
        cmd.CommandText =
            $"SELECT {SelectColumns} FROM tasks " +
            "ORDER BY (status = 'done'), COALESCE(due_at, '9999-12-31T00:00:00.0000000+00:00') ASC, created_at DESC";
        using var reader = cmd.ExecuteReader();
        while (reader.Read()) result.Add(ReadTask(reader));
        return result;
    }

    public TodoTask? Get(long id)
    {
        using var conn = Open();
        using var cmd = conn.CreateCommand();
        cmd.CommandText = $"SELECT {SelectColumns} FROM tasks WHERE id = $id";
        cmd.Parameters.AddWithValue("$id", id);
        using var reader = cmd.ExecuteReader();
        return reader.Read() ? ReadTask(reader) : null;
    }

    public TodoTask Insert(string title, DateTimeOffset? dueAt)
    {
        var now = DateTimeOffset.Now;
        using var conn = Open();
        using var cmd = conn.CreateCommand();
        cmd.CommandText = """
            INSERT INTO tasks (title, due_at, status, created_at, updated_at)
            VALUES ($title, $due, 'pending', $now, $now);
            SELECT last_insert_rowid();
            """;
        cmd.Parameters.AddWithValue("$title", title);
        cmd.Parameters.AddWithValue("$due", dueAt is { } d ? Fmt(d) : DBNull.Value);
        cmd.Parameters.AddWithValue("$now", Fmt(now));
        var id = (long)cmd.ExecuteScalar()!;
        return new TodoTask { Id = id, Title = title, DueAt = dueAt, CreatedAt = now, UpdatedAt = now };
    }

    public void Update(TodoTask task)
    {
        using var conn = Open();
        using var cmd = conn.CreateCommand();
        cmd.CommandText = "UPDATE tasks SET title = $title, due_at = $due, updated_at = $now WHERE id = $id";
        cmd.Parameters.AddWithValue("$title", task.Title);
        cmd.Parameters.AddWithValue("$due", task.DueAt is { } d ? Fmt(d) : DBNull.Value);
        cmd.Parameters.AddWithValue("$now", Fmt(DateTimeOffset.Now));
        cmd.Parameters.AddWithValue("$id", task.Id);
        cmd.ExecuteNonQuery();
    }

    public void SetDone(long id, bool done)
    {
        using var conn = Open();
        using var cmd = conn.CreateCommand();
        cmd.CommandText = "UPDATE tasks SET status = $s, updated_at = $now WHERE id = $id";
        cmd.Parameters.AddWithValue("$s", done ? "done" : "pending");
        cmd.Parameters.AddWithValue("$now", Fmt(DateTimeOffset.Now));
        cmd.Parameters.AddWithValue("$id", id);
        cmd.ExecuteNonQuery();
    }

    public void Delete(long id)
    {
        using var conn = Open();
        using var cmd = conn.CreateCommand();
        cmd.CommandText = "DELETE FROM tasks WHERE id = $id";
        cmd.Parameters.AddWithValue("$id", id);
        cmd.ExecuteNonQuery();
    }

    /// <summary>通知后调用：记录已提醒时间并清掉贪睡状态。</summary>
    public void MarkNotified(long id, DateTimeOffset at)
    {
        using var conn = Open();
        using var cmd = conn.CreateCommand();
        cmd.CommandText =
            "UPDATE tasks SET last_notified_at = $at, snooze_until = NULL, updated_at = $now WHERE id = $id";
        cmd.Parameters.AddWithValue("$at", Fmt(at));
        cmd.Parameters.AddWithValue("$now", Fmt(DateTimeOffset.Now));
        cmd.Parameters.AddWithValue("$id", id);
        cmd.ExecuteNonQuery();
    }

    /// <summary>贪睡：推迟提醒，且贪睡结束前不再提醒。</summary>
    public void Snooze(long id, DateTimeOffset until)
    {
        var now = DateTimeOffset.Now;
        using var conn = Open();
        using var cmd = conn.CreateCommand();
        cmd.CommandText =
            "UPDATE tasks SET snooze_until = $until, last_notified_at = $now, updated_at = $now WHERE id = $id";
        cmd.Parameters.AddWithValue("$until", Fmt(until));
        cmd.Parameters.AddWithValue("$now", Fmt(now));
        cmd.Parameters.AddWithValue("$id", id);
        cmd.ExecuteNonQuery();
    }

    /// <summary>到期且需要提醒的任务：未提醒过，或贪睡时间已到。</summary>
    public List<TodoTask> GetDueForNotification(DateTimeOffset now)
    {
        var result = new List<TodoTask>();
        using var conn = Open();
        using var cmd = conn.CreateCommand();
        cmd.CommandText = $"""
            SELECT {SelectColumns} FROM tasks
            WHERE status = 'pending'
              AND due_at IS NOT NULL
              AND due_at <= $now
              AND (last_notified_at IS NULL
                   OR (snooze_until IS NOT NULL AND snooze_until <= $now))
            """;
        cmd.Parameters.AddWithValue("$now", Fmt(now));
        using var reader = cmd.ExecuteReader();
        while (reader.Read()) result.Add(ReadTask(reader));
        return result;
    }

    private static TodoTask ReadTask(SqliteDataReader reader) => new()
    {
        Id = reader.GetInt64(0),
        Title = reader.GetString(1),
        DueAt = reader.IsDBNull(2) ? null : Parse(reader.GetString(2)),
        IsDone = reader.GetString(3) == "done",
        SnoozeUntil = reader.IsDBNull(4) ? null : Parse(reader.GetString(4)),
        LastNotifiedAt = reader.IsDBNull(5) ? null : Parse(reader.GetString(5)),
        CreatedAt = Parse(reader.GetString(6)),
        UpdatedAt = Parse(reader.GetString(7)),
    };
}
