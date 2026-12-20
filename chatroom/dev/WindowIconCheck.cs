using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.Text;
using System.Diagnostics;
using System.Runtime.InteropServices;
public class HeyiIconRead {
    delegate bool EnumProc(IntPtr h,IntPtr p);
    [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc cb,IntPtr p);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h,StringBuilder sb,int len);
    [DllImport("user32.dll")] static extern IntPtr SendMessageTimeout(IntPtr h,uint m,IntPtr w,IntPtr l,uint f,uint t,out IntPtr result);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h,out int pid);
    [DllImport("user32.dll")] static extern uint GetDpiForWindow(IntPtr h);
    public static void Main(string[] args) {
        string tag = args.Length==0 ? "icon" : args[0];
        EnumWindows((h,p)=>{
            var s=new StringBuilder(256);
            GetWindowText(h,s,256);
            if(!s.ToString().EndsWith(" · 合议位 ChatGMN") && s.ToString()!="合议位 ChatGMN")return true;
            int pid;GetWindowThreadProcessId(h,out pid);
            string process=Process.GetProcessById(pid).ProcessName;
            if(process!="msedge" && process!="ChatGMN")return true;
            Console.WriteLine(process+" hwnd="+h+" dpi="+GetDpiForWindow(h));
            for(int i=0;i<2;i++){
                IntPtr ico;
                SendMessageTimeout(h,0x7f,(IntPtr)i,IntPtr.Zero,2,1000,out ico);
                if(ico==IntPtr.Zero)continue;
                using(var bmp=Icon.FromHandle(ico).ToBitmap()){
                    string path=System.IO.Path.Combine(System.IO.Path.GetTempPath(),"heyi-"+tag+"-"+h+"-"+i+".png");
                    bmp.Save(path, ImageFormat.Png);
                    Console.WriteLine(bmp.Width+"x"+bmp.Height+" "+path);
                }
            }
            return true;
        },IntPtr.Zero);
    }
}
