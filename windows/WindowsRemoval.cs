using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;

internal sealed class Removal {
    static readonly string[] Records = { "history.vault", "previous.vault", "unreadable.vault",
        "desk.sqlite3", "desk.sqlite3-journal", "desk.sqlite3-shm", "desk.sqlite3-wal" };

    readonly List<string> left = new List<string>();
    readonly List<FileStream> files = new List<FileStream>();
    readonly HashSet<string> folders = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
    readonly List<string> installs = new List<string>();

    // The allowlist is compiled into this helper. A file dropped beside the
    // application cannot expand the scope of removal.
    static IEnumerable<string> Entries(string version) {
        using(var data=Assembly.GetExecutingAssembly().GetManifestResourceStream("files-"+version))
        using(var input=new StreamReader(data)){
            string line;
            while((line=input.ReadLine())!=null)yield return line;
        }
    }
    static FileStream Reserve(string file){
        return new FileStream(file,FileMode.Open,FileAccess.Read,FileShare.Delete);
    }
    void AddHistory(string data){
        bool legacy=false;
        foreach(string name in Records){
            string path=Coastal.Child(data,name);
            if(!File.Exists(path))continue;
            var stream=Reserve(path);
            try {
                var bytes=new byte[20];
                int n=stream.Read(bytes,0,bytes.Length);
                if(name=="desk.sqlite3"){
                    legacy=n>=16 && System.Text.Encoding.ASCII.GetString(bytes,0,16)=="SQLite format 3\0";
                    if(!legacy){left.Add(path);continue;}
                }else if(name.EndsWith(".vault")){
                    if(n<20 || BitConverter.ToString(bytes)!="01-00-00-00-D0-8C-9D-DF-01-15-D1-11-8C-7A-00-C0-4F-C2-97-EB"){
                        left.Add(path); continue;
                    }
                }else if(!legacy){left.Add(path);continue;}
                files.Add(stream);
                stream=null;
            }finally{if(stream!=null)stream.Dispose();}
        }
    }
    void Include(string root,string version,bool installed) {
        Coastal.Guard(root);
        bool recognized=false;
        foreach(string line in Entries(version)){
            string relative=line.Substring(65);
            string target=Coastal.Child(root,relative);
            if(!File.Exists(target)) continue;
            var stream=Reserve(target);
            try {
                if(Coastal.Hash(stream)!=line.Substring(0,64)){
                    left.Add(target);
                    continue;
                }
                if(relative=="Coastal.exe" || relative=="_internal/guide.json" || relative=="_internal/SpaceGrotesk.ttf")recognized=true;
                files.Add(stream);
                stream=null;
            } finally { if(stream!=null)stream.Dispose(); }
            string dir=Path.GetDirectoryName(target);
            while(!Coastal.Same(dir,root)){
                if(!folders.Add(dir))break;
                dir=Path.GetDirectoryName(dir);
            }
        }
        if(!recognized)throw new IOException("Could not verify the files in "+root+". Restore the original package before trying again.");
        if(installed){
            Coastal.Guard(Coastal.Link(version));
            installs.Add(version);
        }
    }

    internal List<string> Run(string root,bool erase,IEnumerable<string> prior){
        root=Path.GetFullPath(root);
        string data=Coastal.History;
        string lockPath=Coastal.Child(data,"history.lock");
        FileStream reservation=null;
        bool historyExists=Directory.Exists(data);
        try{
            if(historyExists) {
                try{
                    reservation = new FileStream(lockPath, FileMode.CreateNew, FileAccess.Write,
                        FileShare.None,4096,FileOptions.DeleteOnClose);
                } catch(IOException){
                    throw new IOException("Close other copies of Coastal Diagnostics before uninstalling. History is locked.");
                }
            }
            Include(root,Coastal.Version,Coastal.Same(root,Coastal.Root(Coastal.Version)));
            if(erase){
                foreach(string v in prior){
                    if(v!="4.1.0" && v!="4.0.0") throw new IOException("Unsupported previous version.");
                    string dir=Coastal.Root(v);
                    Include(dir,v,true);
                    folders.Add(dir);
                    if(v=="4.1.0") folders.Add(Path.GetDirectoryName(dir));
                }
                if(historyExists)AddHistory(data);
            }
            // Do all busy, integrity and read-only checks before the first deletion.
            foreach(var f in files){
                Coastal.Guard(f.Name);
                if((File.GetAttributes(f.Name)&FileAttributes.ReadOnly)!=0)
                    throw new IOException("Read-only file. Check access to "+f.Name);
            }
            foreach(var f in files){
                Coastal.Guard(f.Name);
                File.Delete(f.Name);
                f.Dispose();
            }
            foreach(string version in installs){
                if(!Coastal.Shortcut(version,true))left.Add(Coastal.Link(version));
                if(version==Coastal.Version && !Coastal.Unregister())left.Add("Changed Installed apps entry");
            }
        }finally{
            foreach(var f in files)f.Dispose();
            if(reservation!=null)reservation.Dispose();
        }
        foreach(string folder in folders.OrderByDescending(s=>s.Length)) Coastal.Empty(folder);
        if(historyExists){
            if(erase)foreach(string name in Records)
                if(File.Exists(Path.Combine(data,name)))left.Add(Path.Combine(data,name));
            Coastal.Empty(data);
            Coastal.Empty(Path.GetDirectoryName(data));
            if(erase && Directory.Exists(data))left.Add(data);
        }
        if(Directory.Exists(root)&&Directory.EnumerateFileSystemEntries(root).Any(p=>!Coastal.Same(Path.GetFileName(p),"Uninstall.exe")))
            left.Add(root);
        foreach(string v in installs.Where(v=>v!=Coastal.Version))
            if(Directory.Exists(Coastal.Root(v)))left.Add(Coastal.Root(v));
        return left.Distinct().ToList();
    }

    internal static bool Choice(string root,out bool erase) {
        int pid;
        string option=Environment.GetEnvironmentVariable("COASTAL_REMOVE_CHOICE");
        bool handoff=Coastal.Same(root,Environment.GetEnvironmentVariable("COASTAL_REMOVE_ROOT")) &&
          (option=="erase" || option=="keep") &&
          int.TryParse(Environment.GetEnvironmentVariable("COASTAL_REMOVE_PID"),out pid) && pid>0;
        erase=false;
        if(handoff){
            int id=int.Parse(Environment.GetEnvironmentVariable("COASTAL_REMOVE_PID"));
            string token=Environment.GetEnvironmentVariable("COASTAL_REMOVE_SESSION");
            Guid session;
            if(!Guid.TryParseExact(token,"N",out session))return false;
            using(var process=Process.GetProcessById(id))
            using(var ready=EventWaitHandle.OpenExisting(@"Local\Coastal-Review-"+token)){
                if(process.HasExited || !Coastal.Same(process.MainModule.FileName,Path.Combine(root,"Coastal.exe")))
                    throw new IOException("The uninstall request did not come from this copy.");
                ready.Set();
                if(!process.WaitForExit(30000))throw new IOException("Close Coastal Diagnostics before trying again.");
            }
            erase=option=="erase";
            return true;
        }
        var result=MessageBox.Show("Uninstall Coastal Diagnostics 4.2.0 from\n"+root+
            "\n\nKeep this account's local history?\n\nYes — remove the app and keep history.\nNo — review permanent erasure.\nCancel — make no changes.\n\nExported reports and downloaded packages stay in place.",
            Coastal.Title, MessageBoxButtons.YesNoCancel,MessageBoxIcon.Question,MessageBoxDefaultButton.Button3);
        if(result==DialogResult.Cancel)return false;
        erase=result==DialogResult.No;
        return !erase || Coastal.Confirm("Permanently delete scans, tickets, notes, backups and older history shared by all local versions?\n\n"+Coastal.History+"\n\nThis cannot be undone.");
    }
    [STAThread]
    static int Main(string[] args){
        Application.EnableVisualStyles();
        try{
            if(args.Length!=1)throw new IOException("Open Uninstall.exe from the app folder.");
            string root=Path.GetFullPath(args[0]);
            Coastal.Guard(root);
            bool erase;
            if(!Choice(root,out erase))return 2;
            var older=new List<string>();
            if(erase)foreach(string v in new[]{"4.1.0","4.0.0"}){
                string dir=Coastal.Root(v);
                if(!Coastal.Same(dir,root)&&File.Exists(Path.Combine(dir,"Coastal.exe")) &&
                    Coastal.Confirm("Also uninstall the earlier "+v+" version?\n\n"+dir+"\n\nOnly original package files and a matching shortcut will be removed."))older.Add(v);
            }
            var left=new Removal().Run(root,erase,older);
            if(left.Count>0){
                MessageBox.Show("Some files or entries were left in place. Review these locations:\n\n"+
                    String.Join("\n",left.Take(5))+"\n\nModified and unrelated items were preserved.",Coastal.Title);
                return 3;
            }
            return erase ? 10 : 0;
        }catch(Exception error){
            MessageBox.Show("Uninstall could not finish. Close other copies and check access, then try again.\n\n"+error.Message,
                Coastal.Title,MessageBoxButtons.OK,MessageBoxIcon.Warning);
            return 1;
        }
    }
}
