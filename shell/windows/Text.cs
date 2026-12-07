namespace Chalkmap;

/// <summary>The words the shell itself shows, as shell/mac/Launch.swift has them. The editor page has its own.</summary>
static class Text
{
    public const string AppName = "地理出圖";
    public const string ProductName = "Chalkmap 地理出圖";
    public const string Tagline = "簡易乾淨的出圖工具";
    public const string CannotStart = "地理出圖沒有辦法啟動";
    public const string StoppedUnexpectedly = "出圖程式意外結束了";
    public const string Reopen = "請重新打開「地理出圖」。還沒儲存的設定不會保留。";
    public const string ReopenAfterSaving = "請重新打開「地理出圖」。有還沒儲存的更動的話，按「確定」之後可以先存起來。";
    public const string CannotSave = "檔案沒有存成功";
    public const string CannotShow = "編輯畫面沒有辦法顯示";
    public const string LeaveFullScreen = "按 F11 離開全螢幕";
    public static string Interrupted(string reason) => reason switch
    {
        "FileNoSpace" => "磁碟空間不夠。",
        "FileAccessDenied" => "沒有權限寫入那個位置。",
        "FileNameTooLong" => "檔案路徑太長。",
        "FileTooLarge" => "檔案太大，那個位置放不下。",
        "FileVirusInfected" or "FileBlocked" or "FileSecurityCheckFailed" => "防毒或安全設定擋下了這個檔案。",
        _ => $"寫入時中斷了（{reason}）。",
    };
    public const string NoWebView = "這台電腦缺少 Microsoft Edge WebView2 執行環境。Windows 11 都已內建；Windows 10 請到 Windows Update 更新，或向微軟下載「WebView2 Runtime」安裝後再打開。";
    public const string NotSaved = "沒有儲存";
    public const string Save = "儲存";
    public const string DontSave = "不儲存";
    public const string BusyNotSaved = "正在出圖，還不能儲存。等這一步完成後再試一次。";
    public const string UnsavedDetail = "不儲存的話，這些更動就沒有了。";
    public const string CannotOpen = "這個檔案打不開";
    public const string TooLarge = "檔案太大，不像是「地理出圖」的地圖檔。";
    public const string FileGone = "這個檔案已經不在原來的位置了。";
    public const string NotText = "檔案的內容不是文字。";
    public const string Untitled = "未命名";
    public const string StartingEngine = "正在啟動出圖程式⋯";
    public const string PreparingWindow = "正在準備畫面⋯";
    public const string Copied = "已複製圖片，可以直接貼進簡報或講義";
    public const string NotCopied = "沒有複製：圖片讀不出來";
    public const string Help = "「地理出圖」使用說明";
    public const string Notices = "資料來源與授權";
    public const string Terms = "使用條款";
    public const string CannotShowText = "這份說明打不開";
    public const string ChooseData = "選擇要安裝的圖資：圖資包，或從機關網站下載的 zip、.tif（可以一次選好幾個）";
    public const string ChooseDataFolder = "或選擇解壓縮後的資料夾";
    public const string ChooseRecipe = "打開地圖檔";
    public const string RecipeFiles = "地理出圖的地圖檔";
    public const string DataFiles = "圖資（圖資包、zip、tif）";
    public const string AllFiles = "所有檔案";
    public const string AlreadyRunning = "「地理出圖」已經打開了";
    public static string Unsaved(string? name) => name is null ? "要儲存這張還沒命名的圖嗎？" : $"要儲存對「{name}」所做的更動嗎？";
    public static string LogHint(string path) => $"詳細的紀錄在：\n{path}";
    public static string Crashed(string what, string log) => $"「地理出圖」發生沒有預料到的錯誤，需要關閉：\n{what}\n\n紀錄在：\n{log}";
    public static string NotStarted(string why) => $"出圖程式無法執行：{why}";
    public const string NoAnswer = "出圖程式啟動後沒有回應。";
    public static string Exited(int code) => $"出圖程式一啟動就結束了（代碼 {code}）。";
}
