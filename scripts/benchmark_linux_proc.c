/* Standalone rehearsal diagnostic; never qualification evidence. */
#ifdef __linux__
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ptrace.h>
#include <sys/resource.h>
#include <sys/signalfd.h>
#include <sys/types.h>
#include <sys/utsname.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define FLAG_FORK (1u << PTRACE_EVENT_FORK)
#define FLAG_VFORK (1u << PTRACE_EVENT_VFORK)
#define FLAG_CLONE (1u << PTRACE_EVENT_CLONE)
#define FLAG_EXEC (1u << PTRACE_EVENT_EXEC)
#define FLAG_EXIT (1u << PTRACE_EVENT_EXIT)
#define FLAG_CHILD_MASK (FLAG_FORK | FLAG_VFORK | FLAG_CLONE | FLAG_EXEC)

static double now(void) {
  struct timespec t;
  if (clock_gettime(CLOCK_MONOTONIC, &t))
    return -1;
  return t.tv_sec + t.tv_nsec / 1e9;
}

static void js(const char *s) {
  putchar('"');
  for (; *s; s++) {
    unsigned char c = (unsigned char)*s;
    if (c == '"' || c == '\\') {
      putchar('\\');
      putchar(c);
    } else if (c < 32 || c >= 127)
      printf("\\u%04x", c);
    else
      putchar(c);
  }
  putchar('"');
}

static void write_errno_and_exit(int fd, int err) {
  ssize_t ignored = write(fd, &err, sizeof(err));
  (void)ignored;
  _exit(127);
}

static pid_t read_tgid(pid_t tid) {
  char path[64];
  int n = snprintf(path, sizeof(path), "/proc/%d/status", (int)tid);
  if (n < 0 || (size_t)n >= sizeof(path))
    return -1;
  FILE *f = fopen(path, "r");
  if (!f)
    return -1;
  char line[256];
  pid_t tgid = -1;
  while (fgets(line, sizeof(line), f)) {
    if (strncmp(line, "Tgid:", 5) == 0) {
      char *p = line + 5;
      while (*p == ' ' || *p == '\t')
        p++;
      char *end = NULL;
      long val = strtol(p, &end, 10);
      if (end != p && val > 0)
        tgid = (pid_t)val;
      break;
    }
  }
  fclose(f);
  return tgid;
}

typedef struct {
  pid_t *items;
  size_t len;
  size_t cap;
} tid_set_t;

static int tid_set_has(const tid_set_t *set, pid_t tid) {
  for (size_t i = 0; i < set->len; i++) {
    if (set->items[i] == tid)
      return 1;
  }
  return 0;
}

static int tid_set_add(tid_set_t *set, pid_t tid) {
  if (tid_set_has(set, tid))
    return 1;
  if (set->len == set->cap) {
    size_t next = set->cap ? set->cap * 2 : 16;
    pid_t *buf = realloc(set->items, next * sizeof(pid_t));
    if (!buf)
      return 0;
    set->items = buf;
    set->cap = next;
  }
  set->items[set->len++] = tid;
  return 1;
}

static void tid_set_remove(tid_set_t *set, pid_t tid) {
  for (size_t i = 0; i < set->len; i++) {
    if (set->items[i] == tid) {
      set->items[i] = set->items[--set->len];
      return;
    }
  }
}

int main(int argc, char **argv) {
  pid_t pid = -1;
  int sfd = -1, errpipe[2] = {-1, -1};
  int status = 0, spawned = 0, reaped = 0, result = 1, exit_seen = 0;
  int cleanup_attempted = 0, group_kill_errno = -1;
  unsigned int flags = 0;
  double start = -1, resumed = -1, ended = -1, cleanup_started = -1,
         cleanup_ended = -1;
  struct rusage usage = {0};
  const char *reason = "setup error", *stage = "argument validation";
  struct utsname os = {0};
  tid_set_t seen_threads = {0};
  sigset_t chld_mask, orig_mask;
  int sig_blocked = 0;

  if (argc < 5 || strcmp(argv[3], "--")) {
    fprintf(stderr,
            "usage: %s TIMEOUT_SECONDS DELAY_MS -- ABSOLUTE_BINARY [ARGS...]\n",
            argv[0]);
    return 2;
  }
  char *end;
  long timeout = strtol(argv[1], &end, 10);
  if (*end || timeout < 1 || timeout > 120)
    return 2;
  long delay = strtol(argv[2], &end, 10);
  if (*end || delay < 0 || delay > 1000 || argv[4][0] != '/')
    return 2;

  stage = "uname";
  if (uname(&os))
    goto done;

  stage = "spawn setup";
  sigemptyset(&chld_mask);
  sigaddset(&chld_mask, SIGCHLD);
  if (sigprocmask(SIG_BLOCK, &chld_mask, &orig_mask) < 0)
    goto done;
  sig_blocked = 1;

  sfd = signalfd(-1, &chld_mask, SFD_NONBLOCK | SFD_CLOEXEC);
  if (sfd < 0)
    goto done;

  if (pipe2(errpipe, O_CLOEXEC) < 0)
    goto done;

  stage = "spawn";
  start = now();
  if (start < 0)
    goto done;
  pid = fork();
  if (pid < 0)
    goto done;
  if (pid == 0) {
    close(errpipe[0]);
    sigprocmask(SIG_SETMASK, &orig_mask, NULL);
    if (setpgid(0, 0) < 0)
      write_errno_and_exit(errpipe[1], errno);
    int devnull = open("/dev/null", O_RDWR);
    if (devnull < 0 || dup2(devnull, STDIN_FILENO) < 0 ||
        dup2(devnull, STDOUT_FILENO) < 0 || dup2(devnull, STDERR_FILENO) < 0)
      write_errno_and_exit(errpipe[1], errno);
    if (devnull > STDERR_FILENO)
      close(devnull);
    if (ptrace(PTRACE_TRACEME, 0, NULL, NULL) < 0)
      write_errno_and_exit(errpipe[1], errno);
    execv(argv[4], &argv[4]);
    write_errno_and_exit(errpipe[1], errno);
  }

  spawned = 1;
  close(errpipe[1]);
  errpipe[1] = -1;
  (void)fcntl(errpipe[0], F_SETFL, O_NONBLOCK);
  (void)setpgid(pid, pid);

  stage = "event registration";
  int init_status = 0;
  pid_t w;
  do {
    w = wait4(pid, &init_status, 0, &usage);
  } while (w < 0 && errno == EINTR);

  int child_errno = 0;
  ssize_t err_n = read(errpipe[0], &child_errno, sizeof(child_errno));
  close(errpipe[0]);
  errpipe[0] = -1;

  if (err_n > 0 || w != pid || !WIFSTOPPED(init_status) ||
      WSTOPSIG(init_status) != SIGTRAP) {
    if (w == pid && (WIFEXITED(init_status) || WIFSIGNALED(init_status))) {
      status = init_status;
      exit_seen = 1;
      reaped = 1;
      if (err_n > 0)
        stage = "spawn";
      goto done;
    }
    goto cleanup;
  }

  unsigned long opts = PTRACE_O_TRACEFORK | PTRACE_O_TRACEVFORK |
                       PTRACE_O_TRACECLONE | PTRACE_O_TRACEEXEC |
                       PTRACE_O_TRACEEXIT | PTRACE_O_EXITKILL;
  if (ptrace(PTRACE_SETOPTIONS, pid, NULL, (void *)(uintptr_t)opts) < 0)
    goto cleanup;

  stage = "resume child";
  resumed = now();
  if (resumed < 0 || ptrace(PTRACE_CONT, pid, NULL, NULL) < 0)
    goto cleanup;

  if (delay) {
    struct timespec pause_ts = {delay / 1000, (delay % 1000) * 1000000};
    while (nanosleep(&pause_ts, &pause_ts) < 0 && errno == EINTR) {
    }
  }

  double deadline = resumed + timeout;
  while (!reaped) {
    stage = "event wait";
    for (;;) {
      int st = 0;
      struct rusage ru = {0};
      pid_t tw = wait4(-1, &st, WNOHANG | __WALL, &ru);
      if (tw == 0)
        break;
      if (tw < 0) {
        if (errno == EINTR)
          continue;
        reason = "missing exit or wait4 error";
        goto cleanup;
      }
      if (WIFEXITED(st) || WIFSIGNALED(st)) {
        if (tw == pid) {
          ended = now();
          status = st;
          usage = ru;
          exit_seen = 1;
          reaped = 1;
          flags |= FLAG_EXIT;
          break;
        }
        tid_set_remove(&seen_threads, tw);
        continue;
      }
      if (!WIFSTOPPED(st)) {
        reason = "unexpected event";
        goto cleanup;
      }
      int sig = WSTOPSIG(st);
      unsigned int event = (unsigned int)st >> 16;
      if (sig == SIGTRAP && event != 0) {
        if (event == PTRACE_EVENT_FORK) {
          flags |= FLAG_FORK;
          reason = "fork or exec observed";
          goto cleanup;
        }
        if (event == PTRACE_EVENT_VFORK) {
          flags |= FLAG_VFORK;
          reason = "fork or exec observed";
          goto cleanup;
        }
        if (event == PTRACE_EVENT_EXEC) {
          flags |= FLAG_EXEC;
          reason = "fork or exec observed";
          goto cleanup;
        }
        if (event == PTRACE_EVENT_CLONE) {
          unsigned long new_tid = 0;
          if (ptrace(PTRACE_GETEVENTMSG, tw, NULL, &new_tid) < 0 ||
              new_tid == 0) {
            reason = "event error";
            goto cleanup;
          }
          pid_t tgid = read_tgid((pid_t)new_tid);
          if (tgid < 0) {
            reason = "event error";
            goto cleanup;
          }
          if (tgid != pid) {
            flags |= FLAG_CLONE;
            reason = "fork or exec observed";
            goto cleanup;
          }
          if (ptrace(PTRACE_CONT, tw, NULL, NULL) < 0 && errno != ESRCH) {
            reason = "event error";
            goto cleanup;
          }
          continue;
        }
        if (event == PTRACE_EVENT_EXIT) {
          if (tw == pid) {
            flags |= FLAG_EXIT;
            exit_seen = 1;
          }
          if (ptrace(PTRACE_CONT, tw, NULL, NULL) < 0 && errno != ESRCH) {
            reason = "event error";
            goto cleanup;
          }
          continue;
        }
        reason = "unexpected event";
        goto cleanup;
      }
      if (tw != pid && sig == SIGSTOP && !tid_set_has(&seen_threads, tw)) {
        pid_t tgid = read_tgid(tw);
        if (tgid < 0) {
          reason = "event error";
          goto cleanup;
        }
        if (tgid != pid) {
          flags |= FLAG_FORK;
          reason = "fork or exec observed";
          goto cleanup;
        }
        if (!tid_set_add(&seen_threads, tw)) {
          reason = "event error";
          goto cleanup;
        }
        if (ptrace(PTRACE_CONT, tw, NULL, NULL) < 0 && errno != ESRCH) {
          reason = "event error";
          goto cleanup;
        }
        continue;
      }
      if (ptrace(PTRACE_CONT, tw, NULL, (void *)(uintptr_t)sig) < 0 &&
          errno != ESRCH) {
        reason = "event error";
        goto cleanup;
      }
    }
    if (reaped)
      break;
    double remaining = deadline - now();
    if (remaining <= 0) {
      reason = "timeout";
      goto cleanup;
    }
    int wait_ms = (int)(remaining * 1000.0);
    if (wait_ms < 1)
      wait_ms = 1;
    struct pollfd pfd = {sfd, POLLIN, 0};
    int ready = poll(&pfd, 1, wait_ms);
    if (ready < 0) {
      if (errno == EINTR)
        continue;
      reason = "event error";
      goto cleanup;
    }
    if (ready == 0) {
      reason = "timeout";
      goto cleanup;
    }
    struct signalfd_siginfo si;
    while (read(sfd, &si, sizeof(si)) == (ssize_t)sizeof(si)) {
    }
  }

  stage = "wait4";
  if (ended < 0 || !WIFEXITED(status) || WEXITSTATUS(status) != 0 ||
      usage.ru_maxrss <= 0 || usage.ru_maxrss > LLONG_MAX / 1024) {
    reason = "abnormal exit or missing RSS";
    goto cleanup;
  }
  reason = "no fork or exec observed; ptrace diagnostic only, not qualifying";
  result = 0;

cleanup:
  if (result && spawned && (!reaped || (flags & FLAG_CHILD_MASK))) {
    cleanup_attempted = 1;
    cleanup_started = now();
    if (kill(-pid, SIGKILL) < 0)
      group_kill_errno = errno;
    else
      group_kill_errno = 0;
    kill(pid, SIGKILL);
    double until = now() + 2.0;
    while (now() < until) {
      int st = 0;
      struct rusage ru = {0};
      pid_t tw = wait4(-1, &st, WNOHANG | __WALL, &ru);
      if (tw > 0) {
        if (WIFEXITED(st) || WIFSIGNALED(st)) {
          if (tw == pid) {
            status = st;
            usage = ru;
            exit_seen = 1;
            flags |= FLAG_EXIT;
            reaped = 1;
          }
        } else if (WIFSTOPPED(st)) {
          kill(tw, SIGKILL);
          (void)ptrace(PTRACE_CONT, tw, NULL, NULL);
        }
        continue;
      }
      if (tw < 0 && errno == ECHILD)
        break;
      if (tw < 0 && errno != EINTR)
        break;
      struct timespec pause_ts = {0, 10000000};
      nanosleep(&pause_ts, NULL);
    }
    cleanup_ended = now();
  }

done:
  if (errpipe[0] >= 0)
    close(errpipe[0]);
  if (errpipe[1] >= 0)
    close(errpipe[1]);
  if (sfd >= 0)
    close(sfd);
  if (sig_blocked)
    sigprocmask(SIG_SETMASK, &orig_mask, NULL);
  free(seen_threads.items);

  long long maxrss_bytes = 0;
  if (usage.ru_maxrss > 0 && usage.ru_maxrss <= LLONG_MAX / 1024)
    maxrss_bytes = (long long)usage.ru_maxrss * 1024LL;

  printf("{\"qualification\":\"pending\",\"diagnostic\":");
  js(result ? "rejected" : "observed-no-child");
  printf(",\"reason\":");
  js(reason);
  printf(",\"system\":");
  js(os.sysname);
  printf(",\"kernel\":");
  js(os.release);
  printf(",\"kernel_version\":");
  js(os.version);
  printf(",\"failure_stage\":");
  js(result ? stage : "complete");
  printf(",\"command\":[");
  for (int i = 4; i < argc; i++) {
    if (i > 4)
      putchar(',');
    js(argv[i]);
  }
  putchar(']');
  printf(
      ",\"timeout_seconds\":%ld,\"flags\":%u,\"exit_observed\":%s,\"reaped\":%"
      "s,\"cleanup_attempted\":%s,\"group_kill_errno\":%d,\"cleanup_seconds\":%"
      ".9f,\"wait_status\":%d,\"maxrss_bytes\":%lld,\"spawn_begin_to_exit_event_"
      "seconds\":%.9f,\"suspended_setup_seconds\":%.9f,\"delay_ms\":%ld}\n",
      timeout, flags, exit_seen ? "true" : "false", reaped ? "true" : "false",
      cleanup_attempted ? "true" : "false", group_kill_errno,
      cleanup_ended >= 0 && cleanup_started >= 0
          ? cleanup_ended - cleanup_started
          : -1.0,
      status, maxrss_bytes,
      ended >= 0 && start >= 0 ? ended - start : -1.0,
      resumed >= 0 && start >= 0 ? resumed - start : -1.0, delay);
  return result;
}
#else
#include <stdio.h>
int main(void) {
  fputs("{\"qualification\":\"pending\",\"diagnostic\":\"unsupported\"}\n",
        stdout);
  return 1;
}
#endif
