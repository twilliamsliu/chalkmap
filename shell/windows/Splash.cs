namespace Chalkmap;

/// <summary>What fills the window from the moment the program starts until the editor is ready, as shell/mac/Splash.swift:
/// the icon, the name, the tagline, a progress bar and a line saying which step of starting is under way. It stays up for
/// a shortest time, so that it is an opening that is seen, not a flicker.</summary>
sealed class Splash : UserControl
{
    public static readonly TimeSpan Shortest = TimeSpan.FromSeconds(1.1);
    // A pale tint of the icon's green on a light window, a dark slate on a dark one (Splash.background on the Mac).
    static readonly Color Light = Color.FromArgb(244, 247, 245), Dark = Color.FromArgb(27, 29, 32);
    static readonly Color LightText = Color.FromArgb(28, 30, 33), DarkText = Color.FromArgb(236, 238, 240);
    static readonly Color LightSoft = Color.FromArgb(104, 110, 118), DarkSoft = Color.FromArgb(160, 166, 174);
    const int IconSize = 132, BarWidth = 220;                           // in pixels at 100 %, as on the Mac
    const string FontName = "Microsoft JhengHei UI";
    const string IconResource = "Chalkmap.ico";

    readonly Label status;
    readonly DateTime shownAt = DateTime.UtcNow;

    public Splash(string name, string tagline, Image? icon, bool dark)
    {
        Dock = DockStyle.Fill;
        BackColor = dark ? Dark : Light;
        var text = dark ? DarkText : LightText;
        var soft = dark ? DarkSoft : LightSoft;
        var picture = new PictureBox
        {
            Image = icon, SizeMode = PictureBoxSizeMode.Zoom, Size = new Size(IconSize, IconSize),
            Anchor = AnchorStyles.None, Margin = new Padding(0, 0, 0, 18),
        };
        var title = Line(name, new Font(FontName, 25f, FontStyle.Bold), text, 0);
        var line = Line(tagline, new Font(FontName, 10.5f), soft, 30);
        var bar = new ProgressBar { Style = ProgressBarStyle.Marquee, MarqueeAnimationSpeed = 30, Size = new Size(BarWidth, 6), Anchor = AnchorStyles.None, Margin = new Padding(0, 0, 0, 10) };
        status = Line("", new Font(FontName, 9f), soft, 0);
        var column = new TableLayoutPanel { AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, ColumnCount = 1, BackColor = BackColor, Anchor = AnchorStyles.None };
        foreach (Control item in new Control[] { picture, title, line, bar, status }) column.Controls.Add(item);
        var middle = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 1, BackColor = BackColor };
        middle.Controls.Add(column);
        Controls.Add(middle);
    }

    static Label Line(string words, Font font, Color colour, int below) => new()
    {
        Text = words, Font = font, ForeColor = colour, AutoSize = true, Anchor = AnchorStyles.None, Margin = new Padding(0, 0, 0, below + 4),
    };

    /// <summary>Names the step of starting that is under way.</summary>
    public void Say(string step) => status.Text = step;

    /// <summary>How long it must stay up yet, to have been up its shortest time.</summary>
    public TimeSpan Remaining => Shortest - (DateTime.UtcNow - shownAt) is var left && left > TimeSpan.Zero ? left : TimeSpan.Zero;

    /// <summary>The program's own icon, at its largest, for the splash and the question about changes.</summary>
    public static Image? ProgramIcon()
    {
        // The .ico inside the program (Chalkmap.csproj): an .exe gives only its small sizes.
        using var stream = typeof(Splash).Assembly.GetManifestResourceStream(IconResource);
        if (stream is null) return Icon.ExtractAssociatedIcon(Application.ExecutablePath)?.ToBitmap();
        using var big = new Icon(stream, new Size(256, 256));
        return big.ToBitmap();
    }
}
