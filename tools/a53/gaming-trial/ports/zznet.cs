// A stand-in for a port that runs on .NET, for closing.py: it talks and draws all the time, and saves when it is asked to end, as zzgame does.
// .NET takes the signal itself: this runs its end-of-program code, not the game's window code. So the save is there.
using System;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

static class Game
{
    const string SDL = "libSDL2-2.0.so.0";
    [DllImport(SDL)] static extern int SDL_Init(uint what);
    [DllImport(SDL)] static extern IntPtr SDL_CreateWindow(string title, int x, int y, int w, int h, uint flags);
    [DllImport(SDL)] static extern IntPtr SDL_CreateRenderer(IntPtr window, int which, uint flags);
    [DllImport(SDL)] static extern int SDL_SetRenderDrawColor(IntPtr r, byte red, byte green, byte blue, byte a);
    [DllImport(SDL)] static extern int SDL_RenderClear(IntPtr r);
    [DllImport(SDL)] static extern void SDL_RenderPresent(IntPtr r);
    [DllImport(SDL)] static extern int SDL_PollEvent(byte[] e);
    [DllImport(SDL)] static extern IntPtr SDL_GetError();

    static string number;
    static double Now => Stopwatch.GetTimestamp() / (double)Stopwatch.Frequency;   // the same clock as time.monotonic()
    static void Note(string text) => File.AppendAllText("notes.txt", FormattableString.Invariant($"{Now:F3} {number} {text}\n"));

    static void Save()
    {
        Note("asked");
        using (var f = new FileStream("save.new", FileMode.Create))
            for (int i = 0, n = int.Parse(File.ReadAllText("pieces")); i < n; i++)
            {
                var line = Encoding.ASCII.GetBytes($"{number} piece {i}\n");
                for (int k = 0; k < 2000; k++) f.Write(line);
                f.Flush(true);
                Console.WriteLine($"saving {i}");
                Thread.Sleep(100);
            }
        File.Move("save.new", "save.bin", true);
        Console.WriteLine($"saved {number}");
        Note("saved, asked 1 times");
    }

    static void Main(string[] args)
    {
        number = args[0];
        AppDomain.CurrentDomain.ProcessExit += (_, _) => Save();
        Note($"runs {Environment.ProcessId}");
        IntPtr r = IntPtr.Zero;
        if (SDL_Init(0x20) == 0)
            r = SDL_CreateRenderer(SDL_CreateWindow("zznet", 0, 0, 720, 480, 0x1001), -1, 2 | 4);
        Note(r == IntPtr.Zero ? "no picture: " + Marshal.PtrToStringAnsi(SDL_GetError()) : "draws");
        var e = new byte[56];
        for (int n = 0; ; n++)
        {
            while (r != IntPtr.Zero && SDL_PollEvent(e) != 0)
                if (BitConverter.ToUInt32(e) == 0x100) { Note("its window was closed"); return; }
            if (r != IntPtr.Zero)
            {
                SDL_SetRenderDrawColor(r, (byte)(n % 200), 60, 120, 255);
                SDL_RenderClear(r);
                SDL_RenderPresent(r);
            }
            if (n % 5 == 0) Console.WriteLine("a line of talk");
            Thread.Sleep(10);
        }
    }
}
