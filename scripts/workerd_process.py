"""Give the Node probe workerd's PID and OS peak RSS, excluding the test driver."""
import json
import resource
import subprocess
import sys


def darwin_cpu_ms(pid):
    # rusage_info_v0 starts with a UUID followed by user and system Mach ticks.
    import ctypes

    lib = ctypes.CDLL("/usr/lib/libproc.dylib", use_errno=True)
    info = (ctypes.c_uint64 * 12)()
    timebase = (ctypes.c_uint32 * 2)()
    if lib.mach_timebase_info(timebase) != 0 or lib.proc_pid_rusage(pid, 0, info) != 0:
        raise OSError(ctypes.get_errno(), "could not read workerd CPU time")
    return (info[2] + info[3]) * timebase[0] / timebase[1] / 1_000_000


# workerd writes its own listen events to the same control stream. EOF on
# stdin also shuts it down if the test driver exits before normal cleanup.
with subprocess.Popen(sys.argv[1:], stdin=subprocess.DEVNULL) as server:
    print(json.dumps({"event": "pid", "pid": server.pid}), flush=True)
    try:
        for command in sys.stdin.buffer:
            if command == b"cpu\n" and sys.platform == "darwin":
                print(json.dumps({"event": "cpu", "ms": darwin_cpu_ms(server.pid)}), flush=True)
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()
            raise

usage = resource.getrusage(resource.RUSAGE_CHILDREN)
scale = 1 if sys.platform == "darwin" else 1024
print(json.dumps({"event": "usage", "peakRssBytes": usage.ru_maxrss * scale,
                  "totalCpuMs": round(1000 * (usage.ru_utime + usage.ru_stime), 3)}))
