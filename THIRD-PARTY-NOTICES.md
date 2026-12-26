# Third-party notices

K5 Studio has no third-party Python dependencies. The Windows program (`K5Studio.exe`) bundles a Python runtime and the
parts of its standard library the app uses; running from source uses your own installation of them. The app's own code is
under the MIT license in [LICENSE](LICENSE).

| Component | What it's for | License |
|---|---|---|
| [Python](https://www.python.org/) 3.12 and its standard library | the runtime | [PSF License 2.0](https://docs.python.org/3/license.html) |
| [Tcl/Tk](https://www.tcl.tk/) 8.6 (tkinter) | the window | [Tcl/Tk license](https://www.tcl.tk/software/tcltk/license.html) (BSD-style) |
| [OpenSSL](https://www.openssl.org/) 3, as built into Python | comes with Python; the app makes no network connections | [Apache 2.0](https://www.openssl.org/source/license.html) |
| [libffi](https://sourceware.org/libffi/), as built into Python | ctypes (the Windows USB functions) | MIT |
| [PyInstaller](https://pyinstaller.org/) bootloader | starts the bundled Python | GPL 2.0 with the bootloader exception, which allows distributing it with any program |

`k5studio/effects.bin` holds light colors computed by the keyboard's own firmware, recorded for the previews. It contains
no Cherry or Xtrfy code.
