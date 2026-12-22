using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Windows.Forms;
using Microsoft.Win32;

internal static class Coastal {
    internal const string Product = "Coastal Diagnostics";
    internal const string Version = "4.2.0";
    internal const string Title = Product + " " + Version;
    internal const string Registration = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\CoastalDiagnostics-4.2.0";
    internal static string Local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
    internal static string Menu = Environment.GetFolderPath(Environment.SpecialFolder.Programs);
    internal static string RegistryName = Registration;
    internal static string ProgramBase { get { return Path.Combine(Local,"Programs",Product); } }
    internal static string History { get { return Path.Combine(Local,Product,"Data"); } }
    internal static string Root(string version) {
        string dir = Path.Combine(ProgramBase,version);
        return version=="4.0.0" ? dir : Path.Combine(dir,"Coastal");
    }
    internal static bool Same(string left,string right) {
        return String.Equals(left,right,StringComparison.OrdinalIgnoreCase);
    }
    internal static string Hash(Stream stream) {
        using (var sha = SHA256.Create()) return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-","").ToLowerInvariant();
    }
    internal static string Digest(string f) {
        using (var stream=File.OpenRead(f)) return Hash(stream);
    }
    internal static void Guard(string path) {
        if (String.IsNullOrEmpty(path) || !Path.IsPathRooted(path) || path.StartsWith(@"\\"))
            throw new IOException("Use a local, absolute folder.");
        for (string test=Path.GetFullPath(path); test!=null; test=Path.GetDirectoryName(test)) {
            FileAttributes attr;
            try { attr=File.GetAttributes(test); }
            catch (FileNotFoundException) {continue;}
            catch (DirectoryNotFoundException) {continue;}
            if ((attr & FileAttributes.ReparsePoint)!=0)
                throw new IOException("Linked folders and files are protected. Check " + test);
        }
    }
    internal static string Child(string root,string relative) {
        if (Path.IsPathRooted(relative) || relative.Contains(":") || relative.Split('/','\\').Any(p=>p==""||p=="."||p==".."))
            throw new IOException("Invalid package path.");
        string file = Path.GetFullPath(Path.Combine(root,relative));
        if(!file.StartsWith(root+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase)) throw new IOException("Invalid package.");
        Guard(file);
        return file;
    }
    internal static void Empty(string path) {
        Guard(path);
        if (Directory.Exists(path) && !Directory.EnumerateFileSystemEntries(path).Any())
            Directory.Delete(path,false);
    }
    internal static string Link(string version) {return Path.Combine(Menu,Product+" "+version+".lnk");}
    internal static bool Shortcut(string version, bool remove) {
        string link=Link(version), file=Path.Combine(Root(version),"Coastal.exe");
        Guard(link);
        if (remove && !File.Exists(link)) return true;
        if (!remove) Directory.CreateDirectory(Menu);
        dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        dynamic obj=shell.CreateShortcut(link);
        if (File.Exists(link) && (!Same((string)obj.TargetPath,file) || !String.IsNullOrEmpty((string)obj.Arguments))) return false;
        if (remove) File.Delete(link);
        else {
            obj.TargetPath=file; obj.WorkingDirectory=Path.GetDirectoryName(file);
            obj.Description=Title; obj.IconLocation=file+",0"; obj.Save();
        }
        return true;
    }
    internal static string UninstallCommand {
        get {return "\""+Path.Combine(Root(Version),"Uninstall.exe")+"\"";}
    }
    internal static bool RegistrationMatches(RegistryKey entry){
        return entry!=null && Same(entry.GetValue("InstallLocation") as string,Root(Version))
            && Same(entry.GetValue("UninstallString") as string,UninstallCommand)
            && Same(entry.GetValue("DisplayName") as string,Title);
    }
    internal static void Register(long bytes) {
        using(var existing=Registry.CurrentUser.OpenSubKey(RegistryName)) {
            if (existing!=null && !RegistrationMatches(existing)) throw new IOException("Another application owns this registration.");
        }
        using(var entry=Registry.CurrentUser.CreateSubKey(RegistryName)) {
            string root=Root(Version);
            entry.SetValue("DisplayName", Title);
            entry.SetValue("DisplayVersion", Version);
            entry.SetValue("Publisher","Duncan Berghorn");
            entry.SetValue("InstallLocation", root);
            entry.SetValue("DisplayIcon",Path.Combine(root,"Coastal.exe"));
            entry.SetValue("UninstallString",UninstallCommand);
            entry.SetValue("NoModify",1); entry.SetValue("NoRepair",1);
            entry.SetValue("EstimatedSize",(int)(bytes/1024));
        }
    }
    internal static bool Unregister() {
        using(var entry=Registry.CurrentUser.OpenSubKey(RegistryName)){
            if(entry==null)return true;
            if(!RegistrationMatches(entry) || entry.SubKeyCount!=0) return false;
        }
        Registry.CurrentUser.DeleteSubKey(RegistryName,false);
        return true;
    }
    internal static bool Confirm(string text) {
        return MessageBox.Show(text,Title,MessageBoxButtons.YesNo,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)==DialogResult.Yes;
    }
}
