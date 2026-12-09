import ctypes
import errno
import os


def isolate_network():
    """Keep the bound HTTP listener. Deny new sockets and outbound connections."""
    seccomp = ctypes.CDLL("libseccomp.so.2")
    seccomp.seccomp_init.argtypes = [ctypes.c_uint32]
    seccomp.seccomp_init.restype = ctypes.c_void_p
    seccomp.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    seccomp.seccomp_rule_add.argtypes = [
        ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint
    ]
    seccomp.seccomp_load.argtypes = [ctypes.c_void_p]
    seccomp.seccomp_release.argtypes = [ctypes.c_void_p]
    allow = 0x7FFF0000  # SCMP_ACT_ALLOW
    deny = 0x00050000 | errno.EPERM  # SCMP_ACT_ERRNO(EPERM)
    rules = seccomp.seccomp_init(allow)
    if not rules:
        raise RuntimeError("Cannot initialize the Christmas network sandbox")
    try:
        for name in (
            b"socket", b"socketpair", b"connect", b"io_uring_setup",
            b"io_uring_enter", b"io_uring_register", b"pidfd_getfd",
            b"execve", b"execveat", b"unshare", b"setns",
        ):
            syscall = seccomp.seccomp_syscall_resolve_name(name)
            if syscall == -1 or seccomp.seccomp_rule_add(rules, deny, syscall, 0) != 0:
                raise RuntimeError(f"Cannot block {name.decode()} in the Christmas sandbox")
        if seccomp.seccomp_load(rules) != 0:
            raise RuntimeError("Cannot activate the Christmas network sandbox")
    finally:
        seccomp.seccomp_release(rules)


def drop_privileges():
    os.setgroups([])
    os.setgid(10001)
    os.setuid(10001)
    if os.getuid() != 10001 or os.geteuid() != 10001:
        raise RuntimeError("Christmas must run as an unprivileged user")
