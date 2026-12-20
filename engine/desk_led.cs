// Bluetooth link to the iStrip+ desk LED. Started by desk_led.py, owns the connection on its own,
// so a slow or missing LED can never hold up the other lights.
//   desk_led.exe <address hex> <log file>
// UDP 127.0.0.1:47824, text messages (rest colour and hold time travel with every message):
//   F r g b bri  R G B hold   show colour at brightness 0-100
//   W R G B hold   get connected, show nothing yet
//   R R G B hold          go back to the rest colour, disconnect after <hold> seconds
//   X R G B pause         give the LED to the phone now, stay away for <pause> seconds
//   Q                     only ask for the state
// Every message is answered with: connected | searching | absent | paused | idle
// If messages stop for 3 s (engine crashed) the LED goes back to the rest colour by itself.
using System; using System.Diagnostics; using System.IO; using System.Net; using System.Net.Sockets;
using System.Security.Cryptography; using System.Text; using System.Threading;
using Windows.Devices.Bluetooth; using Windows.Devices.Bluetooth.Advertisement;
using Windows.Devices.Bluetooth.GenericAttributeProfile; using Windows.Foundation; using Windows.Storage.Streams;

class DeskLed {
  const int PORT = 47824;
  static readonly Guid SERVICE = new Guid("0000ac50-1212-efde-1523-785fedbeda25");
  static readonly Guid CONTROL = new Guid("0000ac52-1212-efde-1523-785fedbeda25"); // never ae01: that is the firmware updater
  static readonly byte[] KEY = { 0x34,0x52,0x2A,0x5B,0x7A,0x6E,0x49,0x2C,0x08,0x09,0x0A,0x9D,0x8D,0x2A,0x23,0xF8 };
  static ICryptoTransform enc; static ulong address; static string logPath;
  static readonly Stopwatch clock = Stopwatch.StartNew();
  static readonly object gate = new object();

  // shared with the UDP thread, guarded by gate
  static byte[] want; static byte[] rest = { 0, 0, 0 };
  static long needUntil, idleSince, pausedUntil; static int hold = 600;
  static bool quit; static volatile string state = "idle";

  // worker only
  static BluetoothLEDevice dev; static GattDeviceService svc; static GattCharacteristic ctl;
  static byte[] shown; static bool dirty; static long nextTry; static int misses;

  static long Now { get { return clock.ElapsedMilliseconds; } }
  static void Log(string s) {
    try { File.AppendAllText(logPath, DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + " desk: " + s + "\n"); } catch (Exception) { }
  }
  static T Wait<T>(IAsyncOperation<T> op, int ms = 8000) {
    long end = Now + ms;
    while (op.Status == AsyncStatus.Started) { if (Now > end) { op.Cancel(); throw new TimeoutException(); } Thread.Sleep(1); }
    if (op.Status == AsyncStatus.Error) throw op.ErrorCode;
    return op.GetResults();
  }
  static bool Needed() { lock (gate) return !quit && Now < needUntil && Now >= pausedUntil; }

  static bool Send(params byte[] body) {
    var p = new byte[16]; p[0] = 0x54; p[1] = 0x52; p[3] = 0x57; Array.Copy(body, 0, p, 4, body.Length);
    var w = new DataWriter(); w.WriteBytes(enc.TransformFinalBlock(p, 0, 16));
    return Wait(ctl.WriteValueAsync(w.DetachBuffer(), GattWriteOption.WriteWithoutResponse), 3000) == GattCommunicationStatus.Success;
  }
  static bool Color(byte[] c) { return Send(2, 1, 0, c[0], c[1], c[2], c.Length > 3 ? c[3] : (byte)100, 100); }

  static void Drop(string why) {
    if (dev != null) Log(why);
    ctl = null; shown = null;
    try { if (svc != null) svc.Dispose(); } catch (Exception) { }
    try { if (dev != null) dev.Dispose(); } catch (Exception) { }
    svc = null; dev = null;
  }

  static void Connect() {
    state = misses == 0 ? "searching" : "absent";
    var seen = new ManualResetEvent(false); var type = BluetoothAddressType.Public;
    var w = new BluetoothLEAdvertisementWatcher(); w.ScanningMode = BluetoothLEScanningMode.Active;
    w.Received += (s, e) => { if (e.BluetoothAddress == address) { type = e.BluetoothAddressType; seen.Set(); } };
    long t0 = Now; bool found = false;
    try { w.Start(); while (!(found = seen.WaitOne(50)) && Now - t0 < 10000 && Needed()) { } } finally { try { w.Stop(); } catch (Exception) { } }
    if (!found) {
      if (Needed()) { // off, out of range, or in use by the phone: look again later, less and less often
        if (misses++ == 0) Log("LED not found (off, or the phone is using it)");
        nextTry = Now + Math.Min(60000, 10000 * misses); state = "absent";
      }
      return;
    }
    dev = Wait(BluetoothLEDevice.FromBluetoothAddressAsync(address, type));
    if (dev == null) throw new Exception("no device");
    var r = Wait(dev.GetGattServicesForUuidAsync(SERVICE, BluetoothCacheMode.Uncached));
    if (r.Status != GattCommunicationStatus.Success || r.Services.Count == 0) throw new Exception("service " + r.Status);
    svc = r.Services[0];
    var c = Wait(svc.GetCharacteristicsForUuidAsync(CONTROL, BluetoothCacheMode.Uncached));
    if (c.Status != GattCommunicationStatus.Success || c.Characteristics.Count == 0) throw new Exception("control " + c.Status);
    ctl = c.Characteristics[0];
    if (!Send(1, 1)) throw new Exception("join");   // the LED ignores everything until it has "joined"
    Thread.Sleep(120);
    misses = 0; state = "connected"; Log("connected in " + (Now - t0) + " ms");
  }

  static void GoRest() {
    if (!dirty || ctl == null) return;
    byte[] c; lock (gate) c = rest;
    for (int i = 0; i < 3; i++) { Color(c); Thread.Sleep(60); }  // writes are not acknowledged, so repeat
    dirty = false; shown = null;
  }

  static void Step() {
    byte[] c; bool need, paused, stop; long idle; int h;
    lock (gate) {
      need = Now < needUntil; paused = Now < pausedUntil; stop = quit; c = want; h = hold;
      if (!need && idleSince == 0) idleSince = Now; if (need) idleSince = 0;
      idle = idleSince == 0 ? 0 : Now - idleSince;
    }
    if (ctl != null && dev.ConnectionStatus != BluetoothConnectionStatus.Connected) { Drop("connection lost"); nextTry = Now + 1500; }
    if (stop || paused) {
      if (ctl != null) { GoRest(); Drop(stop ? "closed" : "handed to the phone"); }
      state = "paused"; if (!stop) Thread.Sleep(50); return;
    }
    if (need) {
      if (ctl == null) { if (Now >= nextTry) Connect(); else Thread.Sleep(50); return; }
      if (c != null && (shown == null || c[0] != shown[0] || c[1] != shown[1] || c[2] != shown[2] || c[3] != shown[3])) {
        dirty = true; if (!Color(c)) throw new Exception("write failed"); shown = c;
      }
      Thread.Sleep(5); return;
    }
    if (ctl != null) {
      GoRest(); state = "connected";
      if (idle >= h * 1000L) { Drop("released"); state = "idle"; }
    } else {
      state = "idle"; if (idle > 3000) lock (gate) quit = true;
    }
    Thread.Sleep(30);
  }

  static void Worker() {
    while (true) {
      try { Step(); }
      catch (Exception e) { Drop("retry: " + e.Message.Trim()); state = "searching"; nextTry = Now + 1500; }
      lock (gate) if (quit && ctl == null) return;
    }
  }

  static void Shutdown(Thread worker) { lock (gate) quit = true; worker.Join(4000); }

  static byte[] Rgb(string[] a, int i) { return new[] { byte.Parse(a[i]), byte.Parse(a[i + 1]), byte.Parse(a[i + 2]) }; }

  static int Main(string[] args) {
    address = Convert.ToUInt64(args[0], 16); logPath = args[1];
    var udp = new Socket(AddressFamily.InterNetwork, SocketType.Dgram, ProtocolType.Udp);
    udp.ExclusiveAddressUse = true;
    try { udp.Bind(new IPEndPoint(IPAddress.Loopback, PORT)); } catch (SocketException) { return 0; } // already running
    udp.IOControl(unchecked((int)0x9800000C), new byte[4], null); // do not fail when an asker has gone away
    udp.ReceiveTimeout = 200;
    var aes = Aes.Create(); aes.Mode = CipherMode.ECB; aes.Padding = PaddingMode.None; aes.Key = KEY; enc = aes.CreateEncryptor();
    needUntil = Now + 3000;
    var worker = new Thread(Worker); worker.IsBackground = true; worker.Start();
    Microsoft.Win32.SystemEvents.SessionEnding += (s, e) => Shutdown(worker);
    Microsoft.Win32.SystemEvents.PowerModeChanged += (s, e) => { if (e.Mode == Microsoft.Win32.PowerModes.Suspend) Shutdown(worker); };
    var buf = new byte[256];
    while (worker.IsAlive) {
      EndPoint from = new IPEndPoint(IPAddress.Loopback, 0); int n;
      try { n = udp.ReceiveFrom(buf, ref from); } catch (SocketException) { continue; }
      try {
        var a = Encoding.ASCII.GetString(buf, 0, n).Split(' ');
        lock (gate) {
          if (a[0] == "F") { want = new[] { byte.Parse(a[1]), byte.Parse(a[2]), byte.Parse(a[3]), byte.Parse(a[4]) }; rest = Rgb(a, 5); hold = int.Parse(a[8]); needUntil = Now + 3000; }
          else if (a[0] == "W") { if (Now >= needUntil) want = null; rest = Rgb(a, 1); hold = int.Parse(a[4]); needUntil = Now + 3000; }
          else if (a[0] == "R") { want = null; rest = Rgb(a, 1); hold = int.Parse(a[4]); needUntil = 0; }
          else if (a[0] == "X") { want = null; rest = Rgb(a, 1); needUntil = 0; pausedUntil = Now + 1000L * int.Parse(a[4]); }
        }
        udp.SendTo(Encoding.ASCII.GetBytes(state), from);
      } catch (Exception) { }
    }
    return 0;
  }
}
