import sys


def use_utf8():
    """Windows при перенаправлении вывода берёт cp1251/cp866 и падает на эмодзи."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
