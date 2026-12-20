using System;

// Offline: no UI, registry or account access.
class BridgeChecks {
    static void Check(bool ok,string name){
        if(!ok)throw new Exception(name);
    }
    static void RejectPrefix(string typed){
        try {AntigravityBridge.PrefixReady("测试消息",2,4,typed);}
        catch(Exception) {return;}
        throw new Exception("Accepted an unexpected draft");
    }
    public static void Main(){
        Check(AntigravityBridge.EmptyValue("",false,false,false),"standard empty");
        Check(!AntigravityBridge.EmptyValue("",true,true,true),"send enabled");
        for(int mask=0; mask<8; mask++){
            bool hint=(mask&1)!=0, voice=(mask&2)!=0, send=(mask&4)!=0;
            Check(AntigravityBridge.EmptyValue("\n",hint,voice,send)==(mask==3),"layout LF");
        }
        foreach(var v in new string[]{null," ","\n\n","\r\n","\t","\u200b","\uFFFC","未完成","\n草稿","草稿\n"}){
            Check(!AntigravityBridge.EmptyValue(v,true,true,false),"nonempty draft");
        }
        foreach(var v in new[]{"\n","","测"})
            Check(!AntigravityBridge.PrefixReady("测试消息",0,2,v),"pending first batch");
        Check(AntigravityBridge.PrefixReady("测试消息",0,2,"测试"),"first batch");
        Check(!AntigravityBridge.PrefixReady("测试消息",2,4,"测试"),"unchanged");
        Check(!AntigravityBridge.PrefixReady("测试消息",2,4,"测试消"),"partial");
        Check(AntigravityBridge.PrefixReady("测试消息",2,4,"测试消息"),"complete");
        foreach(var v in new string[]{null,"\n","","测","测试X","测试消息 "})RejectPrefix(v);
    }
}
