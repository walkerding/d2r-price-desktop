using System.Diagnostics;
using System.Windows.Forms;

namespace D2RPriceLauncher;

internal static class Program
{
    [STAThread]
    private static void Main()
    {
        var root = Path.GetFullPath(
            Path.Combine(AppContext.BaseDirectory));
        var python = Path.GetFullPath(
            Path.Combine(root, "..", ".venv-d2rprice", "Scripts", "pythonw.exe"));
        var app = Path.Combine(root, "launcher.pyw");

        if (!File.Exists(python))
        {
            ShowError($"缺少桌面运行环境：\n{python}");
            return;
        }
        if (!File.Exists(app))
        {
            ShowError($"缺少启动文件：\n{app}");
            return;
        }

        try
        {
            Process.Start(new ProcessStartInfo
            {
                FileName = python,
                Arguments = "launcher.pyw",
                WorkingDirectory = root,
                UseShellExecute = false,
            });
        }
        catch (Exception exception)
        {
            ShowError($"无法启动查价器：\n{exception.Message}");
        }
    }

    private static void ShowError(string message)
    {
        MessageBox.Show(
            message,
            "D2R 暗金查价器",
            MessageBoxButtons.OK,
            MessageBoxIcon.Error
        );
    }
}
