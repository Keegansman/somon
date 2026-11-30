# Setup Coach's silent, persistent Windows 10/11 notification worker.
# JSON lines on stdin/stdout only. No text supplied by Python is evaluated.
# Creates/updates only the user's own Start-menu shortcut with our own AUMID.
# Does not change notification settings, policy, registry, startup entries or focus.
# Microsoft references:
# https://learn.microsoft.com/windows/win32/shell/enable-desktop-toast-with-appusermodelid
# https://learn.microsoft.com/windows/win32/shell/quickstart-sending-desktop-toast
# https://learn.microsoft.com/uwp/schemas/tiles/toastschema/element-audio
# https://learn.microsoft.com/uwp/api/windows.ui.notifications.toastnotifier.setting

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::InputEncoding = New-Object System.Text.UTF8Encoding($false)
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$OutputEncoding = [Console]::OutputEncoding
$appId = 'SetupPro.SetupCoach'
$group = 'live'
$notifier = $null
$currentToast = $null
$currentId = ''
$hooks = @()
$lastSetting = ''
$lastSettingsCheck = [DateTime]::MinValue

function Send-Packet($packet) {
    [Console]::WriteLine(($packet | ConvertTo-Json -Depth 4 -Compress))
    [Console]::Out.Flush()
}

function Limit-Text([string]$value, [int]$limit) {
    if ($null -eq $value) { return '' }
    $value = [regex]::Replace($value, '[\x00-\x08\x0B\x0C\x0E-\x1F]', '').Trim()
    if ($value.Length -gt $limit) {
        $value = $value.Substring(0, $limit)
        if ([char]::IsHighSurrogate($value[$value.Length - 1])) {
            $value = $value.Substring(0, $value.Length - 1)
        }
    }
    # The Python side excludes invalid Unicode; verification is a second boundary.
    $null = [System.Xml.XmlConvert]::VerifyXmlChars($value)
    return $value
}

function Clear-CurrentToast {
    foreach ($hook in $script:hooks) {
        try { $hook.Dispose() } catch { }
    }
    $script:hooks = @()
    if ($null -ne $script:currentToast -and $null -ne $script:notifier) {
        try { $script:notifier.Hide($script:currentToast) } catch { }
    }
    $script:currentToast = $null
    $script:currentId = ''
    try { [Windows.UI.Notifications.ToastNotificationManager]::History.RemoveGroup($script:group, $script:appId) } catch { }
}

function Publish-Setting([string]$type = 'state', [bool]$force = $false) {
    try {
        # A normal PowerShell property read hides exceptions from WinRT getters.
        $setting = [string]$script:notifier.GetType().GetProperty('Setting').GetValue($script:notifier)
    } catch {
        $settingError = $_.Exception
        while ($null -ne $settingError.InnerException) { $settingError = $settingError.InnerException }
        # On first use Windows may not have a settings entry until the first
        # Show. Permit that attempt without claiming permission is Enabled;
        # Windows still enforces its own blocks and reports Failed callbacks.
        if ($settingError.HResult -ne -2147023728) { throw } # 0x80070490: element not found
        $setting = 'unknown'
    }
    $available = $setting -eq 'Enabled' -or $setting -eq 'unknown'
    if ($force -or $setting -ne $script:lastSetting) {
        $message = 'Pronto para encaminhar avisos silenciosos ao Windows. Tela cheia e Não perturbe podem ocultar os banners.'
        if ($setting -eq 'unknown') {
            $message = 'Primeiro uso: o Windows ainda não informou a permissão deste aplicativo. Solicite um teste silencioso; o Windows decide se o aviso pode ser exibido.'
        } elseif (-not $available) {
            switch ($setting) {
                'DisabledForApplication' { $message = 'O Windows desativou as notificações do Setup Coach. Confira Sistema > Notificações.' }
                'DisabledForUser' { $message = 'As notificações estão desativadas para este usuário do Windows.' }
                'DisabledByGroupPolicy' { $message = 'Uma política do Windows bloqueia as notificações. O aplicativo respeita esse bloqueio.' }
                'DisabledByManifest' { $message = 'O Windows não reconheceu a identidade de notificações do Setup Coach. Reinicie o aplicativo.' }
                default { $message = 'O Windows não disponibilizou as notificações. Os avisos continuam no painel.' }
            }
        }
        Send-Packet @{type=$type; available=$available; setting=$setting; message=$message}
        $script:lastSetting = $setting
    }
    $script:lastSettingsCheck = [DateTime]::UtcNow
    return $available
}

try {
    # Shell-link interop and WinRT event bridge use only the installed .NET Framework.
    # Register-ObjectEvent in Windows PowerShell 5.1 cannot subscribe to WinRT events.
    # The bridge uses WindowsRuntimeMarshal and queues callbacks as data, so no
    # PowerShell scriptblock runs on an arbitrary Windows callback thread.
    Add-Type -ReferencedAssemblies 'System.Core.dll' -TypeDefinition @'
using System;
using System.IO;
using System.Text;
using System.Reflection;
using System.Linq.Expressions;
using System.Collections.Concurrent;
using System.Threading.Tasks;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;

namespace SetupCoachNative {
    public static class Input {
        // Console.In.ReadLineAsync is synchronous on .NET Framework's
        // SyncTextReader. Keep the blocking read off the PowerShell loop so
        // settings, callbacks, and the very first command can be processed.
        public static Task<string> ReadAsync() {
            return Task.Run<string>(() => Console.ReadLine());
        }
    }

    [ComImport, Guid("00021401-0000-0000-C000-000000000046")]
    public class ShellLink { }

    [ComImport, Guid("000214F9-0000-0000-C000-000000000046"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IShellLinkW {
        void GetPath([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder path, int length, IntPtr data, uint flags);
        void GetIDList(out IntPtr id);
        void SetIDList(IntPtr id);
        void GetDescription([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder text, int length);
        void SetDescription([MarshalAs(UnmanagedType.LPWStr)] string text);
        void GetWorkingDirectory([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder path, int length);
        void SetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)] string path);
        void GetArguments([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder args, int length);
        void SetArguments([MarshalAs(UnmanagedType.LPWStr)] string args);
        void GetHotkey(out short hotkey);
        void SetHotkey(short hotkey);
        void GetShowCmd(out int command);
        void SetShowCmd(int command);
        void GetIconLocation([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder path, int length, out int index);
        void SetIconLocation([MarshalAs(UnmanagedType.LPWStr)] string path, int index);
        void SetRelativePath([MarshalAs(UnmanagedType.LPWStr)] string path, uint reserved);
        void Resolve(IntPtr window, uint flags);
        void SetPath([MarshalAs(UnmanagedType.LPWStr)] string path);
    }

    [StructLayout(LayoutKind.Sequential, Pack=4)]
    public struct PropertyKey {
        public Guid Format;
        public uint Id;
        public PropertyKey(Guid format, uint id) { Format = format; Id = id; }
    }

    [StructLayout(LayoutKind.Explicit, Size=24)]
    public struct PropVariant {
        [FieldOffset(0)] public ushort Type;
        [FieldOffset(8)] public IntPtr Pointer;
    }

    [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IPropertyStore {
        [PreserveSig] int GetCount(out uint count);
        [PreserveSig] int GetAt(uint index, out PropertyKey key);
        [PreserveSig] int GetValue(ref PropertyKey key, out PropVariant value);
        [PreserveSig] int SetValue(ref PropertyKey key, ref PropVariant value);
        [PreserveSig] int Commit();
    }

    public static class Identity {
        [DllImport("ole32.dll")] private static extern int PropVariantClear(ref PropVariant value);
        [DllImport("shell32.dll", CharSet=CharSet.Unicode)]
        private static extern int SetCurrentProcessExplicitAppUserModelID(string appId);

        public static void EnsureShortcut(string shortcut, string target, string directory, string icon, string appId) {
            if (!File.Exists(target)) throw new FileNotFoundException("Setup Coach launcher unavailable.");
            object instance = new ShellLink();
            try {
                IShellLinkW link = (IShellLinkW)instance;
                IPropertyStore store = (IPropertyStore)instance;
                IPersistFile file = (IPersistFile)instance;
                PropertyKey key = new PropertyKey(new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"), 5);
                if (File.Exists(shortcut)) {
                    // We update this shortcut's property store after checking
                    // ownership. STGM_READ would reject SetValue on the next run.
                    file.Load(shortcut, 2); // STGM_READWRITE
                    PropVariant old;
                    Marshal.ThrowExceptionForHR(store.GetValue(ref key, out old));
                    string previous = null;
                    try {
                        if (old.Type == 31 && old.Pointer != IntPtr.Zero) previous = Marshal.PtrToStringUni(old.Pointer);
                    } finally { PropVariantClear(ref old); }
                    if (!String.Equals(previous, appId, StringComparison.Ordinal))
                        throw new InvalidOperationException("An unrelated shortcut already occupies the application name.");
                }
                link.SetPath(target);
                link.SetArguments("");
                link.SetWorkingDirectory(directory);
                link.SetDescription("Setup Coach Local");
                link.SetShowCmd(7);
                if (File.Exists(icon)) link.SetIconLocation(icon, 0);
                PropVariant value = new PropVariant();
                value.Type = 31;
                value.Pointer = Marshal.StringToCoTaskMemUni(appId);
                try { Marshal.ThrowExceptionForHR(store.SetValue(ref key, ref value)); }
                finally { PropVariantClear(ref value); }
                Marshal.ThrowExceptionForHR(store.Commit());
                Directory.CreateDirectory(Path.GetDirectoryName(shortcut));
                file.Save(shortcut, true);
                Marshal.ThrowExceptionForHR(SetCurrentProcessExplicitAppUserModelID(appId));
            } finally { Marshal.FinalReleaseComObject(instance); }
        }
    }

    public sealed class ToastHook : IDisposable {
        private readonly Type handlerType;
        private readonly Delegate remove;
        private readonly Delegate handler;
        private bool disposed;
        public ToastHook(Type type, Delegate removeHandler, Delegate value) {
            handlerType = type; remove = removeHandler; handler = value;
        }
        public void Dispose() {
            if (disposed) return;
            disposed = true;
            ToastEvents.MarshalMethod("RemoveEventHandler", 2).MakeGenericMethod(handlerType)
                .Invoke(null, new object[] { remove, handler });
        }
    }

    public static class ToastEvents {
        private static readonly ConcurrentQueue<string> events = new ConcurrentQueue<string>();
        public static MethodInfo MarshalMethod(string name, int parameterCount) {
            Type type = Type.GetType("System.Runtime.InteropServices.WindowsRuntime.WindowsRuntimeMarshal, mscorlib", true);
            foreach (MethodInfo method in type.GetMethods(BindingFlags.Public | BindingFlags.Static))
                if (method.Name == name && method.IsGenericMethodDefinition && method.GetParameters().Length == parameterCount)
                    return method;
            throw new MissingMethodException(name);
        }
        public static ToastHook Subscribe(object toast, string eventName, string id) {
            EventInfo info = toast.GetType().GetEvent(eventName);
            if (info == null) throw new MissingMemberException(eventName);
            Type handlerType = info.EventHandlerType;
            MethodInfo invoke = handlerType.GetMethod("Invoke");
            ParameterInfo[] arguments = invoke.GetParameters();
            ParameterExpression sender = Expression.Parameter(arguments[0].ParameterType, "sender");
            ParameterExpression args = Expression.Parameter(arguments[1].ParameterType, "args");
            MethodInfo record = typeof(ToastEvents).GetMethod("Record", BindingFlags.Public | BindingFlags.Static);
            Expression body = Expression.Call(record, Expression.Constant(eventName), Expression.Constant(id), Expression.Convert(args, typeof(object)));
            Delegate handler = Expression.Lambda(handlerType, body, sender, args).Compile();
            MethodInfo addMethod = info.GetAddMethod();
            MethodInfo removeMethod = info.GetRemoveMethod();
            Type tokenType = addMethod.ReturnType;
            Delegate add = Delegate.CreateDelegate(typeof(Func<,>).MakeGenericType(handlerType, tokenType), toast, addMethod);
            Delegate remove = Delegate.CreateDelegate(typeof(Action<>).MakeGenericType(tokenType), toast, removeMethod);
            MarshalMethod("AddEventHandler", 3).MakeGenericMethod(handlerType).Invoke(null, new object[] { add, remove, handler });
            return new ToastHook(handlerType, remove, handler);
        }
        public static void Record(string kind, string id, object args) {
            string code = "";
            if (kind == "Failed" && args != null) {
                try {
                    object value = args.GetType().GetProperty("ErrorCode").GetValue(args, null);
                    Exception error = value as Exception;
                    code = error == null ? Convert.ToString(value) : "0x" + error.HResult.ToString("X8");
                } catch { code = "unknown"; }
            }
            if (events.Count < 32) events.Enqueue(kind + "|" + id + "|" + code);
        }
        public static bool TryRead(out string value) { return events.TryDequeue(out value); }
    }
}
'@

    $base = [IO.Path]::GetFullPath($env:SETUP_COACH_HOME)
    $shortcut = Join-Path ([Environment]::GetFolderPath('Programs')) 'Setup Coach Local.lnk'
    [SetupCoachNative.Identity]::EnsureShortcut($shortcut, (Join-Path $base 'INICIAR.bat'), $base, (Join-Path $base 'web\icon.ico'), $appId)
    $null = [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime]
    $null = [Windows.UI.Notifications.ToastNotification, Windows.UI.Notifications, ContentType=WindowsRuntime]
    $null = [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom, ContentType=WindowsRuntime]
    $notifier = [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId)
    Clear-CurrentToast
    $null = Publish-Setting 'ready' $true
    $readTask = [SetupCoachNative.Input]::ReadAsync()

    while ($true) {
        # Drain callbacks while waiting for input, without an event-dependent UI loop.
        $nativeEvent = ''
        while ([SetupCoachNative.ToastEvents]::TryRead([ref]$nativeEvent)) {
            $parts = $nativeEvent -split '\|', 3
            if ($parts.Length -lt 2 -or $parts[1] -ne $currentId) { continue }
            if ($parts[0] -eq 'Failed') {
                Send-Packet @{type='error'; id=$currentId; message='O Windows recusou a notificação. Os avisos continuam no painel.'; code=$parts[2]}
                Clear-CurrentToast
            } elseif ($parts[0] -eq 'Activated') {
                # Informational only: selecting an alert dismisses it, never moves
                # focus to another window and never interacts with the game.
                Clear-CurrentToast
            }
        }
        if (([DateTime]::UtcNow - $lastSettingsCheck).TotalSeconds -ge 2) {
            $null = Publish-Setting
        }
        if (-not $readTask.IsCompleted) {
            [Threading.Thread]::Sleep(50)
            continue
        }
        $line = $readTask.GetAwaiter().GetResult()
        if ($null -eq $line) { break }
        $readTask = [SetupCoachNative.Input]::ReadAsync()
        if ($line.Length -gt 8192) {
            Send-Packet @{type='error'; message='O aviso excedeu o tamanho permitido.'}
            continue
        }
        $id = ''
        try {
            $cmd = $line | ConvertFrom-Json
            if ($cmd.type -eq 'stop') { break }
            if ($cmd.type -eq 'clear') {
                Clear-CurrentToast
                Send-Packet @{type='cleared'}
                continue
            }
            if ($cmd.type -ne 'notify') { continue }
            $id = [string]$cmd.id
            if ($id -notmatch '^\d{1,20}$') { throw 'Invalid identifier.' }
            $created = [double]$cmd.created_at
            $epoch = [DateTime]::SpecifyKind([DateTime]'1970-01-01', [DateTimeKind]::Utc)
            $age = ([DateTime]::UtcNow - $epoch).TotalSeconds - $created
            if ([double]::IsNaN($age) -or $age -gt 5 -or $age -lt -5) {
                Send-Packet @{type='skipped'; id=$id}
                continue
            }
            if (-not (Publish-Setting)) {
                Send-Packet @{type='skipped'; id=$id}
                continue
            }
            if ($cmd.title -isnot [string] -or $cmd.body -isnot [string]) { throw 'Invalid text.' }
            $title = Limit-Text $cmd.title 100
            $body = Limit-Text $cmd.body 500
            if (-not $title -or -not $body) { throw 'Empty notification.' }
            Clear-CurrentToast
            $xml = New-Object Windows.Data.Xml.Dom.XmlDocument
            $xml.LoadXml('<toast duration="short"><visual><binding template="ToastGeneric"><text></text><text></text></binding></visual><audio silent="true"/></toast>')
            $nodes = $xml.GetElementsByTagName('text')
            $null = $nodes.Item(0).AppendChild($xml.CreateTextNode($title))
            $null = $nodes.Item(1).AppendChild($xml.CreateTextNode($body))
            $currentToast = [Windows.UI.Notifications.ToastNotification]::new($xml)
            $currentId = $id
            $currentToast.Tag = 'current'
            $currentToast.Group = $group
            $currentToast.ExpirationTime = [DateTimeOffset]::Now.AddSeconds(8)
            # Never mirror gameplay notifications to another device when supported.
            try { $currentToast.NotificationMirroring = [Windows.UI.Notifications.NotificationMirroring]::Disabled } catch { }
            $hooks = @(
                [SetupCoachNative.ToastEvents]::Subscribe($currentToast, 'Activated', $id),
                [SetupCoachNative.ToastEvents]::Subscribe($currentToast, 'Failed', $id)
            )
            $notifier.Show($currentToast)
            Send-Packet @{type='sent'; id=$id}
        } catch {
            Clear-CurrentToast
            Send-Packet @{type='error'; id=$id; message='Não foi possível encaminhar este aviso ao Windows. Os avisos continuam no painel.'}
        }
    }
} catch {
    Send-Packet @{type='error'; message='Não foi possível preparar as notificações nativas do Windows. Os avisos continuam no painel. Reinicie o Setup Coach para tentar novamente.'}
} finally {
    Clear-CurrentToast
}
