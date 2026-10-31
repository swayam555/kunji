import os
import sys

# On GNOME Wayland, run through XWayland: only there can a window refuse
# keyboard focus, which an on-screen keyboard needs.
if os.environ.get("WAYLAND_DISPLAY") and os.environ.get("DISPLAY"):
    os.environ["GDK_BACKEND"] = "x11"

from .app import main  # noqa: E402

sys.exit(main())
