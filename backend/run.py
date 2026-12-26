"""Starts the NEXUS server.

PORT and HOST come from the environment. Without them only this computer can
open NEXUS, at port 8001.
"""

import os
import sys

import uvicorn

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def check_storage() -> None:
    """On Railway everything outside a volume is lost at the next restart.
    Better not to start than to lose cases."""
    if not os.environ.get("RAILWAY_PROJECT_ID"):
        return
    volume = os.environ.get("RAILWAY_VOLUME_MOUNT_PATH")
    if not volume:
        sys.exit("NEXUS has no volume here, so all cases would be lost at the next restart.\n"
                 "Add a volume with the mount path /data to this service (docs/HOSTING.md).")
    os.environ["DATA_DIR"] = volume


if __name__ == "__main__":
    check_storage()
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", 8001))
    print("\n  NEXUS")
    print(f"  http://127.0.0.1:{port}\n")
    uvicorn.run("app.main:app", host=host, port=port, reload=False)
