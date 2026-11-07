"""BiasAperture interactive Audit Studio package.

Exports:
- ``build_standalone_studio_html``: Static zero-Python single-file compiler
- ``build_standalone_cockpit_html``: Deprecated alias of the above (pre-#110 name)
- ``load_canonical_presets``: Lossless canonical 5-model preset loader
- ``run_ui_server``: Local zero-dependency ThreadingHTTPServer runner
- ``serialize_report_context_for_ui``: Unified context-to-UI serializer
"""

from __future__ import annotations

from bias_aperture.ui.serializer import (
    load_canonical_presets,
    serialize_report_context_for_ui,
)
from bias_aperture.ui.server import (
    build_standalone_cockpit_html,
    build_standalone_studio_html,
    run_ui_server,
)

__all__ = [
    "build_standalone_cockpit_html",
    "build_standalone_studio_html",
    "load_canonical_presets",
    "run_ui_server",
    "serialize_report_context_for_ui",
]
