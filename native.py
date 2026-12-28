import ctypes as c


def enable_dpi():
    user = c.windll.user32
    try:
        user.SetProcessDpiAwarenessContext(c.c_void_p(-4))
    except AttributeError:
        user.SetProcessDPIAware()


def dark_title(hwnd):
    setter = c.windll.dwmapi.DwmSetWindowAttribute
    def set_value(attr, value):
        return setter(c.c_void_p(hwnd), attr, c.byref(c.c_uint32(value)), 4)
    if set_value(20, 1):
        set_value(19, 1)
    set_value(35, 0x191011)
    set_value(36, 0xFAF1F2)


def tk_title(window):
    window.update_idletasks()
    hwnd = int(window.tk.call("wm", "frame", window._w), 0)
    dark_title(hwnd)
    return hwnd
