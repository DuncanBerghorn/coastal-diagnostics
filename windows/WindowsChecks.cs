// Built into a separate test program. Never distributed with the toolkit.
using System;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using Microsoft.Win32;

class Checks {
    static string Work;
    static string Root {get{return Coastal.Root(Coastal.Version);}}
    static string Data {get{return Coastal.History;}}
    static void Check(bool ok,string label){
        if(!ok)throw new IOException("FAILED "+label);
        Console.WriteLine("PASS "+label);
    }
    static void Throws(Action a,string label){
        try{a();}catch(IOException){Check(true,label);return;}
        throw new IOException("Expected refusal "+label);
    }
    static byte[] Protect(){
        return ProtectedData.Protect(Encoding.ASCII.GetBytes("test"),null,DataProtectionScope.CurrentUser);
    }
    static void Records(){
        Directory.CreateDirectory(Data);
        foreach(string n in new[]{"history.vault","previous.vault","unreadable.vault"})
            File.WriteAllBytes(Path.Combine(Data,n),Protect());
        File.WriteAllText(Path.Combine(Data,"desk.sqlite3"),"SQLite format 3\0example");
        foreach(string n in new[]{"-wal","-shm","-journal"})
            File.WriteAllText(Path.Combine(Data,"desk.sqlite3"+n),"fixture");
    }
    static void Install(){
        var setup=Assembly.LoadFile(Path.GetFullPath("release/Coastal-Setup-4.2.0.exe"));
        using(var payload=setup.GetManifestResourceStream("payload"))
        using(var zip=new ZipArchive(payload,ZipArchiveMode.Read)){
            Setup.Install(zip);
        }
    }
    static void CleanRemainder(){
        // Emulate the NSIS stub's final step for these isolated test copies.
        File.Delete(Path.Combine(Root,"Uninstall.exe"));
        Coastal.Empty(Root);Coastal.Empty(Path.GetDirectoryName(Root));Coastal.Empty(Coastal.ProgramBase);
    }
    static void Old(string file,string v){
        string dest=Coastal.Root(v);
        if(v=="4.1.0")dest=Path.GetDirectoryName(dest);
        ZipFile.ExtractToDirectory(file,dest);
        Coastal.Shortcut(v,false);
    }
    static void CheckRegistration(){
        using(var key=Registry.CurrentUser.OpenSubKey(Coastal.RegistryName))
            Check(Coastal.RegistrationMatches(key) && File.Exists(Coastal.Link(Coastal.Version)),"test shortcut and registration");
    }
    static void Removed(){
        using(var key=Registry.CurrentUser.OpenSubKey(Coastal.RegistryName))
            Check(key==null && !File.Exists(Coastal.Link(Coastal.Version)),"removed test shortcut and registration");
    }
    static void Scenario(){
        Install(); CheckRegistration(); Records();
        var keep=File.ReadAllBytes(Path.Combine(Data,"history.vault"));
        var none=new string[0];
        Check(new Removal().Run(Root,false,none).Count==0,"application-only removal");
        CleanRemainder();Removed();
        Check(!Directory.Exists(Coastal.ProgramBase) && Directory.GetFiles(Data).Length==7 &&
              keep.SequenceEqual(File.ReadAllBytes(Path.Combine(Data,"history.vault"))),"all seven history files retained byte-for-byte for reinstall");
        Install(); CheckRegistration();
        Check(keep.SequenceEqual(File.ReadAllBytes(Path.Combine(Data,"history.vault"))),"reinstall preserves vault");
        string app=Path.Combine(Root,"Coastal.exe");
        string busy=Path.Combine(Data,"history.lock");
        File.WriteAllText(busy,"busy");
        Throws(()=>new Removal().Run(Root,true,none),"active vault lock blocks removal");
        File.Delete(busy);
        using(var db=File.Open(Path.Combine(Data,"desk.sqlite3"),FileMode.Open,FileAccess.ReadWrite,FileShare.None))
            Throws(()=>new Removal().Run(Root,true,none),"locked legacy database blocks erase");
        using(var used=File.Open(app,FileMode.Open,FileAccess.Read,FileShare.None))
            Throws(()=>new Removal().Run(Root,false,none),"active application blocks removal");
        Check(File.Exists(app) && !File.Exists(busy) && Directory.GetFiles(Data).Length==7,"preflight failures have no side effects");
        string portable=Path.Combine(Work,"Portable & test");
        ZipFile.ExtractToDirectory("release/Coastal-Diagnostics-4.2.0-Windows.zip",portable);
        string pr=Path.Combine(portable,"Coastal");
        File.WriteAllText(Path.Combine(pr,"_internal","user.txt"),"not mine");
        File.AppendAllText(Path.Combine(pr,"Start here.txt"),"user edits");
        Check(new Removal().Run(pr,false,none).Count>0,"modified files are reported");
        File.Delete(Path.Combine(pr,"Uninstall.exe"));
        Check(File.Exists(Path.Combine(pr,"_internal","user.txt")) && File.Exists(Path.Combine(pr,"Start here.txt")) &&
              !File.Exists(Path.Combine(pr,"Coastal.exe")) && File.Exists(app),"portable cleanup protects custom files and installed copy");
        CheckRegistration();
        string exported=Path.Combine(Data,"Exported.pdf");
        File.WriteAllText(exported,"personal document");
        File.WriteAllText(Path.Combine(Data,"unreadable.vault"),"personal");
        Check(new Removal().Run(Root,true,none).Count>0,"unknown files trigger partial status");
        CleanRemainder();Removed();
        Check(File.Exists(exported) && File.ReadAllText(Path.Combine(Data,"unreadable.vault"))=="personal" &&
            Directory.GetFiles(Data).Length==2,"exports and unrelated lookalikes preserved");
        File.Delete(exported);
        Install();Records();
        Old("../release17/Coastal-Diagnostics-4.1.0-Windows.zip","4.1.0");
        Old("../output/Coastal-Portable-4.0.0.zip","4.0.0");
        Check(new Removal().Run(Root,true,new[]{"4.0.0","4.1.0"}).Count==0,"opt-in earlier installations and history erased");
        CleanRemainder();Removed();
        Check(!Directory.Exists(Coastal.ProgramBase) && !Directory.Exists(Path.GetDirectoryName(Data)) &&
              !Directory.EnumerateFileSystemEntries(Coastal.Menu).Any(),"no app-owned files remain in clean test installation");
        Throws(()=>Coastal.Child(Root,"../outside"),"out-of-root path rejected");
        Throws(()=>Coastal.Child(Root,@"C:\outside"),"absolute path rejected");
    }
    [STAThread] static int Main(){
        var key=Guid.NewGuid().ToString("N");
        Work=Path.GetFullPath(Path.Combine("build","test-"+key));
        if(Directory.Exists(Work))return 3;
        Directory.CreateDirectory(Work);
        Coastal.Local=Path.Combine(Work,"Profile");
        Coastal.Menu=Path.Combine(Work,"Test Menu");
        Coastal.RegistryName=@"Software\Coastal-QA-"+key;
        try{
            Scenario();
            return 0;
        }catch(Exception e){
            Console.WriteLine(e.ToString());Console.WriteLine(Work);return 1;
        }finally{
            Registry.CurrentUser.DeleteSubKey(Coastal.RegistryName,false);
        }
    }
}
