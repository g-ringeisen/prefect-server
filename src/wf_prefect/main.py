"""Server entry point: prints the banner and runs uvicorn."""
import os

import prefect
import prefect.cli._app as _cli
import uvicorn
from prefect.settings import (
    PREFECT_SERVER_API_HOST,
    PREFECT_SERVER_API_KEEPALIVE_TIMEOUT,
    PREFECT_SERVER_API_PORT,
    PREFECT_SERVER_API_WEBSOCKET_PING_INTERVAL,
    PREFECT_SERVER_API_WEBSOCKET_PING_TIMEOUT,
    PREFECT_SERVER_LOGGING_LEVEL,
)

from .app import create_custom_app


def main() -> None:
    workers = 1
    host = PREFECT_SERVER_API_HOST.value()
    port = PREFECT_SERVER_API_PORT.value()

    base_url = f"http://{host}:{port}"
    api_url = f"{base_url}/api"
    docs_url = f"{base_url}/docs"

    _cli.console.print(
        rf"""Starting server with {workers} worker processes.
            ___ ___ ___ ___ ___ ___ _____
            | _ \ _ \ __| __| __/ __|_   _|
            |  _/   / _|| _|| _| (__  | |
            |_| |_|_\___|_| |___\___| |_|

        Configure Prefect to communicate with the server with:

            prefect config set PREFECT_API_URL={api_url}

        View the API reference documentation at {docs_url}
        Check out the dashboard at {base_url}
        """,
        style="blue",
    )

    try:
        if workers == 1:
            uvicorn.run(
                app=create_custom_app(),
                app_dir=str(prefect.__module_path__.parent),
                host=host,
                port=port,
                timeout_keep_alive=PREFECT_SERVER_API_KEEPALIVE_TIMEOUT.value(),
                ws_ping_interval=PREFECT_SERVER_API_WEBSOCKET_PING_INTERVAL.value(),
                ws_ping_timeout=PREFECT_SERVER_API_WEBSOCKET_PING_TIMEOUT.value(),
                log_level=PREFECT_SERVER_LOGGING_LEVEL.value().lower(),
            )
        else:
            # Draft: multi-worker mode is untested and unsupported.
            os.environ["PREFECT__SERVER_FINAL"] = "1"
            os.environ["PREFECT__SERVER_WEBSERVER_ONLY"] = "1"

            uvicorn.run(
                app="wf_prefect.app:create_custom_app",
                factory=True,
                host=host,
                port=port,
                timeout_keep_alive=PREFECT_SERVER_API_KEEPALIVE_TIMEOUT.value(),
                ws_ping_interval=PREFECT_SERVER_API_WEBSOCKET_PING_INTERVAL.value(),
                ws_ping_timeout=PREFECT_SERVER_API_WEBSOCKET_PING_TIMEOUT.value(),
                log_level=PREFECT_SERVER_LOGGING_LEVEL.value().lower(),
                workers=workers,
            )
    finally:
        _cli.console.print("Server stopped!")


if __name__ == "__main__":
    main()
