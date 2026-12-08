"""
RingTrace: Main Application Launcher & Network Server
Starts the FastAPI application and Analyst Workspace on 0.0.0.0 so that
ANY device (local PC, mobile phone, other laptops on Wi-Fi, or judges) can access it.
Auto-detects available ports (8000 -> 8080 -> 8090) to prevent conflicts.
"""

import sys
import os
import socket
import uvicorn

# Ensure the root directory is on the Python path
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))


def get_local_ip() -> str:
    """Attempts to find the primary IPv4 address on the local network."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def find_available_port(preferred_ports=[8000, 8080, 8090, 8888]) -> int:
    """Finds the first truly open port bound to 0.0.0.0."""
    for p in preferred_ports:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind((os.environ.get("RINGTRACE_HOST", "127.0.0.1"), p))
                return p
        except OSError:
            continue
    return 8000


def main():
    # Default to loopback: this tool handles financial-crime case data and has no authentication.
    # Opt in to LAN exposure explicitly:  RINGTRACE_HOST=0.0.0.0  (use only on a trusted network).
    bind_host = os.environ.get("RINGTRACE_HOST", "127.0.0.1")
    target_port = int(os.environ.get("PORT", 0)) or find_available_port()
    local_ip = get_local_ip()

    banner = rf"""
  ========================================================================
   ____  _             _____                    
  |  _ \(_)_ __   __ _|_   _| __ __ _  ___ ___  
  | |_) | | '_ \ / _` | | || '__/ _` |/ __/ _ \ 
  |  _ <| | | | | (_| | | || | | (_| | (_|  __/ 
  |_| \_\_|_| |_|\__, | |_||_|  \__,_|\___\___| 
                 |___/                          
  ========================================================================
  Evidence-Grounded Financial Crime Investigation
  with Adversarial Case Stress-Testing
  ------------------------------------------------------------------------
  * Team: Twilight (Saveetha Engineering College)
  * Track: Agentic AI / FinTech (K! Hacks 4.0)
  
  -> Workspace:              http://localhost:{target_port}
  -> LAN access:             {"ENABLED  http://" + local_ip + ":" + str(target_port) if bind_host != "127.0.0.1" else "disabled (set RINGTRACE_HOST=0.0.0.0 to enable)"}
  -> Interactive API Docs:   http://localhost:{target_port}/docs
  ========================================================================
    """
    print(banner)
    print(f">> Server running on {bind_host}:{target_port}")
    print(">> Press Ctrl+C to terminate.\n")

    uvicorn.run(
        "backend.main:app",
        host=bind_host,
        port=target_port,
        log_level="info",
        reload=False
    )


if __name__ == "__main__":
    main()
