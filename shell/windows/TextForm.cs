namespace Chalkmap;

/// <summary>A window showing one of the program's documents as text: the help, the terms, the notices
/// (shell/mac/TextWindow.swift).</summary>
sealed class TextForm : Form
{
    public TextForm(string title, string text, Icon? icon)
    {
        Text = title;
        Icon = icon;
        Size = new Size(820, 760);
        StartPosition = FormStartPosition.CenterParent;
        Controls.Add(new TextBox
        {
            Dock = DockStyle.Fill, Multiline = true, ReadOnly = true, ScrollBars = ScrollBars.Vertical, WordWrap = true,
            Font = new Font("Microsoft JhengHei UI", 11f), BorderStyle = BorderStyle.None, Padding = new Padding(12),
            Text = text.ReplaceLineEndings("\r\n"),
        });
    }
}
