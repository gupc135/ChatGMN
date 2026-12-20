using System;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Windows.Automation;
using System.Collections.Generic;
using System.Web.Script.Serialization;

// Targets only the selected conversation exposed by the Antigravity accessibility tree.
// No private endpoints, clipboard, global keystrokes or guessed coordinates.
class AntigravityBridge {
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
    [DllImport("user32.dll")] static extern bool GetGUIThreadInfo(uint thread, ref GuiInfo info);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern bool PostMessage(IntPtr h, uint msg, IntPtr w, IntPtr l);
    [StructLayout(LayoutKind.Sequential)] struct GuiInfo {
        public int size,flags;
        public IntPtr active,focus,capture,menu,move,caret;
        public int left,top,right,bottom;
    }
    [DllImport("user32.dll")] static extern bool IsWindowEnabled(IntPtr h);
    [DllImport("user32.dll")] static extern IntPtr GetLastActivePopup(IntPtr h);
    static void RequireFocus(IntPtr window,AutomationElement editor){
        uint pid;
        var info=new GuiInfo();
        info.size=Marshal.SizeOf(info);
        if(!GetGUIThreadInfo(GetWindowThreadProcessId(window,out pid),ref info) ||
           !IsWindowEnabled(window) || GetLastActivePopup(window)!=window ||
           !editor.Current.HasKeyboardFocus)
            throw new Exception("请保持 Antigravity 原会话输入框选中，且无弹窗");
        if(info.focus!=window || GetForegroundWindow()!=window)
            throw new Exception("Antigravity 窗口焦点已变化，未发送");
    }
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr window);
    static JavaScriptSerializer json = new JavaScriptSerializer();
    static AutomationElement[] Find(AutomationElement node, Condition filter) {
        return node.FindAll(TreeScope.Descendants, filter).Cast<AutomationElement>().ToArray();
    }
    static Condition Kind(ControlType t) {
        return new PropertyCondition(AutomationElement.ControlTypeProperty, t);
    }
    static string Value(AutomationElement node) {
        return (string)node.GetCurrentPropertyValue(ValuePattern.ValueProperty);
    }
    static string Name(AutomationElement e) { return e.Current.Name; }
    static string Id(AutomationElement doc) {
        var m = Regex.Match(Value(doc) ?? "", @"^http://(?:127\.0\.0\.1|localhost):\d+/c/([a-fA-F0-9-]{36})(?:[?#]|$)");
        return m.Success ? m.Groups[1].Value : "";
    }
    static IEnumerable<AutomationElement> Docs() {
        foreach (var proc in Process.GetProcessesByName("Antigravity")) {
            using (proc) {
                if (proc.MainWindowHandle == IntPtr.Zero) continue;
                var win = AutomationElement.FromHandle(proc.MainWindowHandle);
                foreach (var doc in Find(win,Kind(ControlType.Document)))
                    if (Id(doc)!="") yield return doc;
            }
        }
    }
    static AutomationElement Editor(AutomationElement doc) {
        var items = Find(doc,Kind(ControlType.ComboBox)).Where(x =>
            Regex.IsMatch(Name(x), "^(消息输入框|Message input|Message input box)$",RegexOptions.IgnoreCase)).ToArray();
        if (items.Length!=1) throw new Exception("未找到唯一的 Antigravity 消息输入框");
        return items[0];
    }
    static void Check(AutomationElement doc, string id) {
        if (Id(doc)!=id) throw new Exception("Antigravity 已切换会话，已停止操作");
    }
    static bool SendButton(AutomationElement button) {
        return Regex.IsMatch(Name(button),"^(发送消息|Send message)$",RegexOptions.IgnoreCase);
    }
    // A focused empty Antigravity editor may expose its layout break as a single LF.
    // Never trim other whitespace, strip content, or replace the user's draft.
    internal static bool EmptyValue(string value, bool hint, bool voice, bool send) {
        return !send && (value=="" || (value=="\n" && hint && voice));
    }
    static bool EmptyEditor(AutomationElement editor) {
        var container=TreeWalker.ControlViewWalker.GetParent(editor);
        if(container==null)return false;
        var value=Value(editor);
        if(value!="" && value!="\n")return false;
        var buttons=Find(container,Kind(ControlType.Button));
        bool send=buttons.Any(SendButton);
        bool voice=buttons.Any(b=>Name(b)=="开启语音模式");
        bool hint=container.FindFirst(TreeScope.Descendants,new AndCondition(
            Kind(ControlType.Text),new PropertyCondition(AutomationElement.NameProperty,
            "输入任意问题，@ 引用文件，/ 触发指令")))!=null;
        return EmptyValue(value,hint,voice,send) && Value(editor)==value;
    }
    static void RequireEmpty(AutomationElement editor) {
        if(!EmptyEditor(editor))throw new Exception("Antigravity 输入框可能有草稿，未写入或发送");
    }
    // WM_CHAR is asynchronous. A stale value is not evidence that the draft changed.
    // Wait for the exact prefix; never resend, overwrite, or trim a partial draft.
    internal static bool PrefixReady(string text,int start,int end,string typed) {
        if(start==0 && typed=="\n")return false;
        if(typed==null || typed.Length<start || typed.Length>end ||
           !text.StartsWith(typed,StringComparison.Ordinal))
            throw new Exception("输入内容发生变化，未发送，请检查原会话草稿");
        return typed.Length==end;
    }
    static void TypeMessage(AutomationElement doc,string id,AutomationElement editor,
                            IntPtr window,string text) {
        var timer=Stopwatch.StartNew();
        int start=0;
        while(start<text.Length){
            Check(doc,id);
            RequireFocus(window,editor);
            if(timer.ElapsedMilliseconds>=27000)
                throw new Exception("输入超时，未发送，请检查原会话草稿");
            int end=Math.Min(start+96,text.Length);
            if(end<text.Length && Char.IsHighSurrogate(text[end-1]))end--;
            for(int i=start;i<end;i++){
                if(!PostMessage(window,0x102,(IntPtr)text[i],(IntPtr)1))
                    throw new Exception("无法输入本次提问");
            }
            long deadline=timer.ElapsedMilliseconds+2200;
            while(!PrefixReady(text,start,end,Value(editor))){
                if(timer.ElapsedMilliseconds>=deadline || timer.ElapsedMilliseconds>=27000)
                    throw new Exception("等待输入框更新超时，未发送，请检查原会话草稿");
                Thread.Sleep(20);
            }
            start=end;
        }
    }
    static void Send(AutomationElement doc, string id, string text) {
        var editor=Editor(doc);
        RequireEmpty(editor);
        var busy=Find(doc,Kind(ControlType.Button)).Any(b=>Regex.IsMatch(Name(b),@"^(停止(生成|回复|运行|代理)?|Stop( generating| agent| response)?)$",RegexOptions.IgnoreCase));
        if (busy) throw new Exception("Antigravity 正在生成，请稍后再试");
        Check(doc,id);
        if(text.Any(Char.IsControl))throw new Exception("仅支持单行传输");
        var window=Process.GetProcessById(doc.Current.ProcessId).MainWindowHandle;
        if(window==IntPtr.Zero)throw new Exception("未找到会话窗口");
        var previous=GetForegroundWindow();
        try{
            if(previous!=window || !editor.Current.HasKeyboardFocus){
                editor.SetFocus();
                for(int i=0;i<20 && (GetForegroundWindow()!=window || !editor.Current.HasKeyboardFocus);i++)
                    Thread.Sleep(50);
            }
            RequireFocus(window,editor);
            Check(doc,id);
            RequireEmpty(editor);
            TypeMessage(doc,id,editor,window,text);
            Submit(doc,id,editor,window,text);
        }finally{
            // Don't steal focus back if the user has switched to a third window.
            if(previous!=IntPtr.Zero && previous!=window && GetForegroundWindow()==window)
                SetForegroundWindow(previous);
        }
    }
    static void Submit(AutomationElement doc,string id,AutomationElement editor,IntPtr window,string text){
        for(int i=0;i<14;i++){
            Thread.Sleep(130);
            Check(doc,id);
            var buttons=Find(doc,Kind(ControlType.Button)).Where(b=>SendButton(b)&&b.Current.IsEnabled).ToArray();
            if(buttons.Length!=1)continue;
            Check(doc,id);
            RequireFocus(window,editor);
            if(Value(editor)!=text)throw new Exception("输入框最终内容不一致，未发送");
            ((InvokePattern)buttons[0].GetCurrentPattern(InvokePattern.Pattern)).Invoke();
            return;
        }
        throw new Exception("未出现唯一的发送按钮，请检查输入框");
    }
    static string Read(AutomationElement doc,string id,string marker){
        var filter=new OrCondition(Kind(ControlType.Text),Kind(ControlType.Group),Kind(ControlType.Button));
        var line=new List<string>();
        bool matched=false, agent=false, complete=false;
        {
            var cache=new CacheRequest();
            cache.Add(AutomationElement.NameProperty);
            cache.Add(AutomationElement.ControlTypeProperty);
            using(cache.Activate()){
                foreach(var n in Find(doc,filter)){
                    string s=n.Cached.Name;
                    if(s=="你问"||s=="You asked"){matched=false;agent=false;line.Clear();continue;}
                    if(!agent && s.Contains(marker))matched=true;
                    if(matched && (s=="Agent 回复"||s=="Agent response"||s=="Agent replied")){agent=true;continue;}
                    if(!agent)continue;
                    if(s=="回复操作"||s=="Response actions"||s=="Reply actions"){complete=true;break;}
                    if(n.Cached.ControlType==ControlType.Text)line.Add(s);
                }
            }
        }
        Check(doc,id);
        return complete ? String.Join("\n",line) : "";
    }

    public static int Main(string[] args) {
        Console.OutputEncoding=new UTF8Encoding(false);
        Console.InputEncoding=new UTF8Encoding(false);
        try{
            if(args[0]=="list"){
                var result=Docs().Select(d=>new{id=Id(d),title=Name(d)}).ToArray();
                Console.WriteLine(json.Serialize(result));
                return 0;
            }
            string id=args[1];
            var doc=Docs().Where(x=>Id(x)==id).SingleOrDefault();
            if(doc==null)throw new Exception("请在 Antigravity 窗口中打开已绑定的原会话");
            if(args[0]=="send")Send(doc,id,Console.In.ReadToEnd());
            else if(args[0]=="read")Console.WriteLine(json.Serialize(Read(doc,id,args[2])));
            else if(args[0]=="check")Console.WriteLine(json.Serialize(new{empty=EmptyEditor(Editor(doc))}));
            else throw new Exception("未知操作");
            return 0;
        }catch(ElementNotAvailableException){
            if(args[0]=="read"){Console.WriteLine("\"\"");return 0;}
            Console.WriteLine(json.Serialize("对话界面发生变化，请核对原窗口"));return 1;
        }catch(Exception e){Console.WriteLine(json.Serialize(e.Message));return 1;}
    }
}
