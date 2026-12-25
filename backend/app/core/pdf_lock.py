"""PyMuPDF must not be used by two threads at the same moment; that can crash
the whole program. NEXUS reads scanned pages in the background while it makes
reports, so every use of PyMuPDF happens ``with PYMUPDF:``."""

import threading

PYMUPDF = threading.RLock()
