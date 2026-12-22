using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Linq;
using System.Windows.Forms;
[assembly: AssemblyVersion("4.2.0.0")]
[assembly: AssemblyCompany("Duncan Berghorn")]
[assembly: AssemblyProduct("Coastal Diagnostics")]
[assembly: AssemblyTitle("Coastal Diagnostics Setup")]

internal static class Setup {
    internal static void Install(ZipArchive zip) {
        string root=Coastal.Root(Coastal.Version);
        Coastal.Guard(root);
        foreach(var entry in zip.Entries){
            string file=Coastal.Child(Path.GetDirectoryName(root),entry.FullName);
            if(!entry.FullName.StartsWith("Coastal/",StringComparison.Ordinal))
                throw new IOException("Wrong package.");
            if(File.Exists(file)){
                using(var input=entry.Open())
                    if(Coastal.Hash(input)!=Coastal.Digest(file))throw new IOException("Existing file differs. Move the previous copy first.\n"+file);
            }
        }
        foreach(var entry in zip.Entries){
            string file=Coastal.Child(Path.GetDirectoryName(root),entry.FullName);
            if(File.Exists(file))continue;
            Directory.CreateDirectory(Path.GetDirectoryName(file));
            using(var input=entry.Open())
            using(var output=File.Open(file,FileMode.CreateNew,FileAccess.Write,FileShare.None))
                input.CopyTo(output);
            using(var input=entry.Open())
                if(Coastal.Digest(file)!=Coastal.Hash(input))throw new IOException("File verification failed.");
        }
        if(!Coastal.Shortcut(Coastal.Version,false))throw new IOException("Start menu shortcut name already used.");
        Coastal.Register(zip.Entries.Sum(e=>e.Length));
    }
    [STAThread]
    static int Main(){
        try{
            Application.EnableVisualStyles();
            string root=Coastal.Root(Coastal.Version);
            string exe=Path.Combine(root,"Coastal.exe");
            string remove=Path.Combine(root,"Uninstall.exe");
            using(var payload=Assembly.GetExecutingAssembly().GetManifestResourceStream("payload"))
            using(var zip=new ZipArchive(payload,ZipArchiveMode.Read)) {
                Coastal.Guard(remove);
                if(File.Exists(remove) && File.Exists(exe)){
                    using(var source=zip.GetEntry("Coastal/Uninstall.exe").Open())
                        if(Coastal.Hash(source)!=Coastal.Digest(remove)) throw new IOException("The installed removal tool differs from the package. Check your installation.");
                    if(Coastal.Confirm("This version is already installed. Open the removal options?"))
                        Process.Start(new ProcessStartInfo(remove){WorkingDirectory=Environment.SystemDirectory});
                    return 0;
                }
                if(!Coastal.Confirm("Install for your Windows account?\n\n"+root+"\n\nAdds a Start menu shortcut and a Windows Installed apps entry. You can uninstall from the sidebar. Earlier versions stay in place."))return 0;
                Install(zip);
                if(Coastal.Confirm("Installation verified. Open Coastal Diagnostics now?"))
                    Process.Start(new ProcessStartInfo(exe){WorkingDirectory=root});
            }
            return 0;
        }catch(Exception e){
            MessageBox.Show("Setup did not finish.\n\n"+e.Message,Coastal.Title);
            return 1;
        }
    }
}
