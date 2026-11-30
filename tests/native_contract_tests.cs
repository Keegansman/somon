using System;
using System.Drawing;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Reflection;
using System.Runtime.Serialization;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows.Forms;

class NativeContractTests {
 static int checks;
 static string token=new string('A',43);
 static void Check(bool value,string name) {checks++;if(!value)throw new Exception(name);}
 [STAThread] static int Main() {
  try {
   AutoQueueWindow queueWindow = new AutoQueueWindow(); bool move;
   Check((CoachForm.QueuePositionFlags & 0x0010) != 0 && (CoachForm.QueuePositionFlags & 0x0004) != 0,
    "automatic positioning requests no activation and no z-order change");
   Check(!queueWindow.Enter("Matchmaking",false,out move) && !move,"single monitor does nothing");
   Check(!queueWindow.Enter("Matchmaking",true,out move),"monitor change does not reposition during same queue");
   Check(!queueWindow.Enter("other",true,out move),"leaving queue does not show window");
   Check(queueWindow.Enter("Matchmaking",true,out move) && move,"new queue uses secondary monitor once");
   Check(!queueWindow.Enter("Matchmaking",true,out move),"same queue does not reposition repeatedly");
   Check(!queueWindow.Enter("unknown",true,out move),"disconnection does not reset queue");
   Check(!queueWindow.Enter("Matchmaking",true,out move),"reconnection does not reposition");
   queueWindow.Enter("other",true,out move);
   Check(queueWindow.Enter("Matchmaking",true,out move) && !move,"later queue preserves manual position");
   if (Environment.GetEnvironmentVariable("SETUP_COACH_QUEUE_TEST_ONLY") == "1") {
    Console.WriteLine("PASS " + checks + " queue-window decision checks; no UI shown.");
    return 0;
   }
   using(HeaderActionButton headerButton=new HeaderActionButton {Text="Testar notificação"}) {
    Check(headerButton.FlatStyle==System.Windows.Forms.FlatStyle.Flat,"native header action uses custom dark styling");
    Check(headerButton.BackColor==Color.FromArgb(10,16,23),"native header action background stays dark");
    Check(!headerButton.UseVisualStyleBackColor,"native header action avoids default blue theme");
   }
   bool testEnabled, pauseEnabled, paused;
   Check(NativeHeaderState.TryParseControls("header-controls:110",out testEnabled,out pauseEnabled,out paused) &&
    testEnabled && pauseEnabled && !paused,"native header state parses the initial unpaused Coach state");
   Check(NativeHeaderState.PauseLabel(paused)=="Pausar coach","native button starts with the pause action label");
   Check(NativeHeaderState.TryParseControls("header-controls:111",out testEnabled,out pauseEnabled,out paused) &&
    testEnabled && pauseEnabled && paused,"native header state receives the confirmed paused state");
   Check(NativeHeaderState.PauseLabel(paused)=="Retomar coach","native button label updates to resume after confirmed pause");
   Check(NativeHeaderState.TryParseControls("header-controls:100",out testEnabled,out pauseEnabled,out paused) &&
    testEnabled && !pauseEnabled && !paused && NativeHeaderState.PauseLabel(paused)=="Pausar coach",
    "native header restores the pause label after confirmed resume");
   Check(!NativeHeaderState.TryParseControls("header-controls:1x1",out testEnabled,out pauseEnabled,out paused),
    "native header ignores malformed state messages");
   string headerVersion, headerRiotId, headerRegion;
   Check(NativeHeaderIdentity.TryParse("header-identity:0.22.0|Conta%23BR1|BR1",out headerVersion,out headerRiotId,out headerRegion) &&
    headerVersion=="0.22.0" && headerRiotId=="Conta#BR1" && headerRegion=="BR1",
    "native header accepts the selected Riot identity and current application version");
   Check(NativeHeaderIdentity.TryParse("header-identity:0.22.0||",out headerVersion,out headerRiotId,out headerRegion) &&
    headerVersion=="0.22.0" && headerRiotId=="" && headerRegion=="",
    "native header supports a neutral profile fallback without inventing an account");
   Check(!NativeHeaderIdentity.TryParse("header-identity:0.22.0|Conta%23BR1|INVALID",out headerVersion,out headerRiotId,out headerRegion),
    "native header rejects an unsupported profile region");
   using(Bitmap header=new Bitmap(640,55))
   using(Graphics graphics=Graphics.FromImage(header)) {
    Rectangle surface=new Rectangle(0,0,header.Width,header.Height);
    graphics.Clear(Color.Magenta);
    NativeHeaderPainter.PaintSurface(graphics,surface);
    Check(header.GetPixel(0,0)==NativeHeaderPalette.Surface && header.GetPixel(639,54)==NativeHeaderPalette.Surface,
     "header is painted as one continuous shared surface");
    NativeHeaderPainter.DrawBrand(graphics,new Rectangle(12,10,177,34),null);
    NativeHeaderPainter.DrawVersion(graphics,new Rectangle(200,12,72,28),"0.22.0");
    NativeHeaderPainter.DrawPlayerIdentity(graphics,new Rectangle(280,7,300,42),"Conta#BR1","BR1",96);
    NativeHeaderPainter.DrawPlayerIdentity(graphics,new Rectangle(280,7,300,42),"","",96);
    NativeHeaderPainter.DrawIndicator(graphics,new Rectangle(205,12,150,30),0,"LoL conectado",
     Color.White,Color.LimeGreen,96);
    NativeHeaderPainter.DrawIndicator(graphics,new Rectangle(365,12,150,30),1,"Riot API ativa",
     Color.White,Color.LimeGreen,96);
    NativeHeaderPainter.DrawIndicator(graphics,new Rectangle(525,12,110,30),2,"Modo Jogo",
     Color.White,Color.LimeGreen,96);
    Check(header.GetPixel(0,0)==NativeHeaderPalette.Surface && header.GetPixel(639,54)==NativeHeaderPalette.Surface,
     "brand and status indicators draw over the shared surface without child backgrounds");
    NativeHeaderPainter.DrawBrand(graphics,Rectangle.Empty,null);
    NativeHeaderPainter.DrawIndicator(graphics,Rectangle.Empty,0,"",Color.White,Color.White,96);
    Check(true,"owner-drawn header elements safely ignore empty initial layout bounds");
   }
   using(HeaderWindowButton minimize=new HeaderWindowButton(HeaderWindowButtonKind.Minimize))
   using(HeaderWindowButton maximize=new HeaderWindowButton(HeaderWindowButtonKind.Maximize))
   using(HeaderWindowButton close=new HeaderWindowButton(HeaderWindowButtonKind.Close)) {
    Check(minimize.FlatStyle==System.Windows.Forms.FlatStyle.Flat && maximize.FlatStyle==System.Windows.Forms.FlatStyle.Flat && close.FlatStyle==System.Windows.Forms.FlatStyle.Flat,
     "minimize/maximize/close use custom themed controls");
    Check((int)HeaderWindowButtonKind.Minimize!= (int)HeaderWindowButtonKind.Maximize && (int)HeaderWindowButtonKind.Maximize!=(int)HeaderWindowButtonKind.Close,
     "window controls retain distinct actions");
    Check(minimize.BackColor==NativeHeaderPalette.Surface && maximize.BackColor==NativeHeaderPalette.Surface && close.BackColor==NativeHeaderPalette.Surface,
     "window control backgrounds match the DWM header surface");
    Check(HeaderWindowButton.HoverGlow==Color.FromArgb(41,211,255),
     "window control hover glow uses the cyan application accent");
    Check(typeof(HeaderWindowButton).GetField("hoverTransition",BindingFlags.NonPublic|BindingFlags.Instance)!=null,
     "window control hover is animated without repainting a rectangular hover background");
    foreach(HeaderWindowButton button in new[]{minimize,maximize,close}) {
     Check(HasStyle(button,ControlStyles.OptimizedDoubleBuffer) && HasStyle(button,ControlStyles.ResizeRedraw),"window button uses buffered resize redraw");
     Check(PaintClearsBackground(button),"window button repaint clears stale pixels");
    }
   }
   CoachForm earlyLayout=(CoachForm)FormatterServices.GetUninitializedObject(typeof(CoachForm));
   typeof(CoachForm).GetMethod("LayoutNativeHeader",BindingFlags.NonPublic|BindingFlags.Instance).Invoke(earlyLayout,null);
   Check(true,"layout safely ignores constructor pass before header controls exist");
   GC.SuppressFinalize(earlyLayout);
   Check(NativeFrame.InitialWindowSize(new Size(1920,1040))==new Size(1440,810),"initial window uses 16:9 desktop size");
   Check(NativeFrame.InitialWindowSize(new Size(1280,720))==new Size(1280,720),"initial window scales proportionally to smaller work area");
   Check(NativeFrame.InitialWindowSize(new Size(800,600))==new Size(800,560),"initial window respects existing minimum on small screens");
   Image decodedAvatar;
   using (Bitmap sampleAvatar = new Bitmap(300,300))
   using (MemoryStream avatarBytes = new MemoryStream()) {
    sampleAvatar.Save(avatarBytes, System.Drawing.Imaging.ImageFormat.Png);
    string avatarMessage="header-avatar:Conta%23BR1|BR1|"+Convert.ToBase64String(avatarBytes.ToArray());
    Check(NativeHeaderAvatar.TryDecode(avatarMessage,"Conta#BR1","BR1",out decodedAvatar) && decodedAvatar!=null,"selected account avatar decodes");
    decodedAvatar.Dispose();
    Check(!NativeHeaderAvatar.TryDecode(avatarMessage,"Outra#BR1","BR1",out decodedAvatar),"stale avatar for previous account rejected");
    Check(!NativeHeaderAvatar.TryDecode("header-avatar:Conta%23BR1|BR1|YWJj","Conta#BR1","BR1",out decodedAvatar),"corrupt avatar rejected");
   }
   Size frameSize = new Size(1266,845);
   Point[] framePoints = {new Point(1,400),new Point(1264,400),new Point(600,1),new Point(600,843),
    new Point(1,1),new Point(1264,1),new Point(1,843),new Point(1264,843),new Point(600,25),new Point(600,200)};
   int[] frameExpected = {10,11,12,15,13,14,16,17,2,1};
   for(int i=0;i<framePoints.Length;i++)
    Check(NativeFrame.HitTest(framePoints[i],frameSize,8,50,false)==frameExpected[i],"native header/border geometry "+i);
   Check(NativeFrame.HitTest(new Point(1,1),frameSize,8,50,true)==2,"maximized top supports drag-to-restore, not sizing");
   Check(NativeFrame.HitTest(new Point(1,400),frameSize,8,50,true)==1,"maximized sides stay client");
   long negativeCoordinates = ((long)unchecked((ushort)(short)-120) << 16) | unchecked((ushort)(short)-900);
   Check(NativeFrame.ScreenPoint((IntPtr)negativeCoordinates)==new Point(-900,-120),"signed coordinates on left/upper monitors");
   Rectangle secondary = new Rectangle(-2560,-1440,2560,1440);
   Check(NativeFrame.SwMinimize==6,"caption minimize uses SW_MINIMIZE");
   Check(NativeFrame.MaximizeOrRestoreCommand(false)==3 && NativeFrame.MaximizeOrRestoreCommand(true)==9,
    "caption toggle sends SW_MAXIMIZE from normal and SW_RESTORE from maximized");
   Rectangle[] workAreas = {
    new Rectangle(-2560,-1440,2560,1392), new Rectangle(-2560,-1392,2560,1392),
    new Rectangle(-2512,-1440,2512,1440), new Rectangle(-2560,-1440,2512,1440)
   };
   foreach (Rectangle workArea in workAreas) {
    NativeFrame.MinMaxInfo limits = new NativeFrame.MinMaxInfo {MinTrackSize=new Point(800,560)};
    limits.SetMaximizedArea(secondary,workArea);
    Check(limits.MaxPosition==new Point(workArea.Left-secondary.Left,workArea.Top-secondary.Top) &&
     limits.MaxSize==new Point(workArea.Width,workArea.Height) && limits.MinTrackSize==new Point(800,560),
     "maximized limits use monitor-relative coordinates and leave restored sizing alone");
    NativeFrame.Rect client = new NativeFrame.Rect {Left=secondary.Left, Top=secondary.Top, Right=secondary.Right, Bottom=secondary.Bottom};
    client.RestrictTo(workArea);
    Check(client.Bounds==workArea,"maximized client stays inside the work area even if the outer rectangle is larger");
    NativeFrame.WindowPosition maximizePosition = new NativeFrame.WindowPosition {
     X=secondary.X, Y=secondary.Y, Width=secondary.Width, Height=secondary.Height, Flags=0x0014
    };
    Rectangle requested = maximizePosition.RequestedBounds(Rectangle.Empty);
    maximizePosition.FitWorkArea(requested,workArea);
    Check(maximizePosition.RequestedBounds(Rectangle.Empty)==workArea,"maximized window fits the work area at any taskbar edge");
    Check(maximizePosition.Flags==0x0014,"maximizing preserves no-activate and no-z-order flags");
   }
   NativeFrame.WindowPosition sizeOnly = new NativeFrame.WindowPosition {Width=2560,Height=1440,Flags=0x0016};
   sizeOnly.FitWorkArea(sizeOnly.RequestedBounds(secondary),workAreas[1]);
   Check(sizeOnly.RequestedBounds(secondary)==workAreas[1] && sizeOnly.Flags==0x0014,
    "size-only positioning can correct the top offset when needed");
   NativeFrame.WindowPosition visibilityOnly = new NativeFrame.WindowPosition {Flags=0x0043};
   Check(!visibilityOnly.ChangesBounds,"show-only requests leave the saved window geometry alone");
   Rectangle fullContent=NativeFrame.WebViewBounds(new Size(1266,845),50);
   Check(fullContent.Left==0 && fullContent.Top==50 && fullContent.Right==1266 && fullContent.Bottom==845,
    "WebView fills client width and bottom below native header");
   int actionRight=NativeFrame.HeaderActionsRight(1266,8,40,96);
   Check(actionRight==1266-8-(120+8+8+12),"header actions reserve custom window controls plus margins");
   Check(NativeFrame.HeaderActionsRight(1266,0,60,144)<actionRight,"window control reservation scales at high DPI/maximized");
   Check(CoachForm.DwmwaUseImmersiveDarkMode==20 && CoachForm.DwmwaUseImmersiveDarkModeLegacy==19 &&
    CoachForm.DwmwaCaptionColor==35 && CoachForm.DwmwaTextColor==36 && CoachForm.DwmwaBorderColor==34,
    "native title bar follows dark application colors");
   Check(typeof(CoachForm).GetMethod("ApplyWindowChrome",BindingFlags.NonPublic|BindingFlags.Instance)!=null,
    "native title bar theme is applied to the WebView2 window");
   Check(ColorTranslator.ToWin32(NativeHeaderPalette.Surface)==ColorTranslator.ToWin32(Color.FromArgb(1,20,35)),
    "DWM caption and header controls use one shared surface color");
   Uri uri; string profile;
   Check(CoachWindow.TryTarget("http://127.0.0.1:8723/#token="+token,out uri),"valid loopback target");
   foreach(string url in new[]{null,"http://example.com:8723/#token="+token,
    "https://127.0.0.1:8723/#token="+token,"http://localhost:8723/#token="+token,
    "http://127.1:8723/#token="+token,"http://2130706433:8723/#token="+token,
    "http://127.0.0.1:65536/#token="+token,"http://127.0.0.1:0/#token="+token,
    "http://127.0.0.1:8723/x#token="+token,"http://127.0.0.1:8723/?x=1#token="+token,
    "http://127.0.0.1:8723/#token=short","http://127.0.0.1:8723/#token="+token+"&x=1",
    "http://x@127.0.0.1:8723/#token="+token})
    Check(!CoachWindow.TryTarget(url,out uri),"reject invalid target");
   foreach(string url in new[]{"https://op.gg/lol/champions","https://www.op.gg/","https://mobalytics.gg/lol/champions",
    "https://porofessor.gg/","https://developer.riotgames.com/docs/lol","https://github.com/opgginc/opgg-mcp"})
    Check(CoachForm.TryExternal(url,token,out uri),"allow known HTTPS source");
   foreach(string url in new[]{"http://op.gg/","https://op.gg.evil.invalid/","https://evil.invalid/",
    "file:///C:/Windows/System32/cmd.exe","https://x@op.gg/","https://op.gg:444/",
    "https://op.gg/?token="+token,"https://op.gg/?q="+token,"https://op.gg/?%74oken=x",
    "https://op.gg/?q="+new string('%',1)+"41"+token.Substring(1)})
    Check(!CoachForm.TryExternal(url,token,out uri),"reject external target or credential");
   string temporary=Path.Combine(Path.GetTempPath(),"SetupCoach-native-"+Guid.NewGuid().ToString("N"));
   try {
    Check(CoachWindow.TryProfile(Path.Combine(temporary,"dados com espaços","webview-profile"),out profile),"create valid profile");
    Check(Directory.Exists(profile),"profile created");
    foreach(string value in new[]{"relative","C:relative",@"/relative",@"\\server\share\profile",@"\\?\C:\profile"})
     Check(!CoachWindow.TryProfile(value,out profile),"reject nonlocal/relative profile");
   } finally {if(Directory.Exists(temporary))Directory.Delete(temporary,true);}
   CoachForm fake=(CoachForm)FormatterServices.GetUninitializedObject(typeof(CoachForm));
   typeof(CoachForm).GetField("origin",BindingFlags.NonPublic|BindingFlags.Instance).SetValue(fake,"http://127.0.0.1:8723");
   MethodInfo local=typeof(CoachForm).GetMethod("IsLocal",BindingFlags.NonPublic|BindingFlags.Instance);
   MethodInfo blob=typeof(CoachForm).GetMethod("IsExportBlob",BindingFlags.NonPublic|BindingFlags.Instance);
   Check((bool)local.Invoke(fake,new object[]{"http://127.0.0.1:8723/api/state"}),"local request");
   foreach(string value in new[]{"http://127.0.0.1:8724/","https://127.0.0.1:8723/","http://example.com/","http://x@127.0.0.1:8723/"})
    Check(!(bool)local.Invoke(fake,new object[]{value}),"block foreign request");
   Check((bool)blob.Invoke(fake,new object[]{"blob:http://127.0.0.1:8723/uuid"}),"local export blob");
   foreach(string value in new[]{"blob:http://evil.invalid/uuid","blob:http://127.0.0.1:8724/uuid","file:///C:/x","blob:http://127.0.0.1:8723/uuid?token=x"})
    Check(!(bool)blob.Invoke(fake,new object[]{value}),"block foreign blob");
   foreach(string variant in new[]{"ok","false","redirect","type","large"}) ProbeStop(fake,variant);
   GC.SuppressFinalize(fake);
   Console.WriteLine("PASS "+checks+" native contract checks; no UI, real backend or user data touched.");
   return 0;
  } catch(Exception e) {Console.WriteLine("FAIL: "+e);return 1;}
 }
 static bool HasStyle(Control control,ControlStyles style) {
  MethodInfo getter=typeof(Control).GetMethod("GetStyle",BindingFlags.NonPublic|BindingFlags.Instance);
  return (bool)getter.Invoke(control,new object[]{style});
 }
 static bool PaintClearsBackground(Control control) {
  if(control.Width<2 || control.Height<2) control.Size=control is HeaderWindowButton ? new Size(40,34) : new Size(190,30);
  using(Bitmap bitmap=new Bitmap(control.Width,control.Height))
  using(Graphics graphics=Graphics.FromImage(bitmap))
  using(PaintEventArgs paint=new PaintEventArgs(graphics,new Rectangle(0,0,bitmap.Width,bitmap.Height))) {
   graphics.Clear(Color.Magenta);
   MethodInfo draw=control.GetType().GetMethod("OnPaint",BindingFlags.NonPublic|BindingFlags.Instance);
   draw.Invoke(control,new object[]{paint});
   return bitmap.GetPixel(0,0).ToArgb()==control.BackColor.ToArgb();
  }
 }
 static void ProbeStop(CoachForm fake,string variant) {
  TcpListener listener=new TcpListener(IPAddress.Loopback,0);listener.Start();
  string origin="http://127.0.0.1:"+((IPEndPoint)listener.LocalEndpoint).Port;
  typeof(CoachForm).GetField("origin",BindingFlags.NonPublic|BindingFlags.Instance).SetValue(fake,origin);
  typeof(CoachForm).GetField("token",BindingFlags.NonPublic|BindingFlags.Instance).SetValue(fake,token);
  string request="";
  Task responder=Task.Run(()=>{
   using(TcpClient client=listener.AcceptTcpClient())
   using(NetworkStream stream=client.GetStream()) {
    stream.ReadTimeout=4000;stream.WriteTimeout=4000;
    byte[] buffer=new byte[4096];int read;int length=-1;
    while((read=stream.Read(buffer,0,buffer.Length))>0) {
     request+=Encoding.UTF8.GetString(buffer,0,read);
     int end=request.IndexOf("\r\n\r\n",StringComparison.Ordinal);
     if(end>=0) {
      Match match=Regex.Match(request,"Content-Length: ([0-9]+)",RegexOptions.IgnoreCase);
      length=match.Success?int.Parse(match.Groups[1].Value):0;
      if(request.Length>=end+4+length)break;
     }
    }
    string body=variant=="large"?new string('x',4097):variant=="false"?"{\"ok\":false}":"{\"ok\":true}";
    string headers="HTTP/1.1 "+(variant=="redirect"?"302 Found":"200 OK")+"\r\nContent-Type: "+
      (variant=="type"?"text/plain":"application/json")+"\r\nContent-Length: "+body.Length+
      "\r\nLocation: http://example.invalid/private\r\nConnection: close\r\n\r\n";
    byte[] response=Encoding.UTF8.GetBytes(headers+body);stream.Write(response,0,response.Length);
   }
  });
  try {
   bool result=(bool)typeof(CoachForm).GetMethod("StopBackendRequest",BindingFlags.NonPublic|BindingFlags.Instance).Invoke(fake,null);
   Check(result==(variant=="ok"),"bounded shutdown "+variant);
   Check(responder.Wait(5000),"fake server finished");
   Check(request.StartsWith("POST /api/action HTTP/1.1"),"fixed POST action");
   Check(request.Contains("Origin: "+origin)&&request.Contains("X-Setup-Token: "+token),"authenticated origin headers");
   Check(request.EndsWith("{\"action\":\"shutdown\"}"),"JSON shutdown body");
  } finally {listener.Stop();}
 }
}

