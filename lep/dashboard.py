import argparse
import json
import math
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
COMMAND = [sys.executable, "-m", "lep.mission"]
FILES = {
    "/": ("index.html", "text/html"),
    "/style.css": ("style.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
}
ACTIONS = {"/api/start": "start", "/api/stop": "stop", "/api/kill": "kill"}
REQUESTS = {"stop": "Запрошена посадка", "kill": "Запрошен дизарм"}
FINISHED = {None: "Миссия завершена", "stop": "Миссия остановлена", "kill": "Миссия прервана"}


def read_record(row):
    x = float(row["x"])
    y = float(row["y"])
    number = int(row["number"])
    if not math.isfinite(x) or not math.isfinite(y):
        raise ValueError("Неверные координаты опоры")
    if not 1 <= number <= 4 or float(row["number"]) != number:
        raise ValueError("Номер изолятора должен быть от 1 до 4")
    if row["color"] not in ("black", "brown", "red"):
        raise ValueError("Неизвестный цвет")

    return {
        "id": str(row["id"]), "x": x, "y": y,
        "number": number, "color": row["color"], "state": str(row["state"])
    }


class Mission:
    def __init__(self):
        self.lock = threading.RLock()
        self.child = None
        self.pending = None
        self.status = "Готов к запуску"
        self.started = None
        self.finished = None
        self.records = {}
        self.positions = {}

    def refresh(self):
        if self.child is None:
            return
        code = self.child.poll()
        if code is None:
            return

        if code != 0:
            self.status = f"Миссия завершилась с ошибкой ({code})"
        else:
            self.status = FINISHED[self.pending]
        self.finished = time.monotonic()
        self.child = None
        self.pending = None

    def command(self, action):
        with self.lock:
            self.refresh()
            if action == "start":
                if self.child is not None:
                    return False
                print("Запуск:", *COMMAND, flush=True)
                self.child = subprocess.Popen(COMMAND, cwd=ROOT, start_new_session=True)
                self.status = "Запуск миссии"
                self.started = time.monotonic()
                self.finished = None
                self.records.clear()
                self.positions.clear()
                return True

            if self.child is None or action not in REQUESTS:
                return False
            if self.pending != "kill":
                self.pending = action
                self.status = REQUESTS[action]
            return True

    def on_status(self, msg):
        with self.lock:
            if self.pending is None and self.finished is None:
                self.status = msg.data[:200]

    def on_records(self, msg):
        updates = []
        try:
            data = json.loads(msg.data)
            for row in data["records"]:
                updates.append(read_record(row))
        except (KeyError, TypeError, ValueError, OverflowError) as error:
            print("Ошибка формата /insulators:", error, file=sys.stderr)
            return

        with self.lock:
            for row in updates:
                tower = row["id"]
                self.positions[tower] = (row["x"], row["y"])
                self.records[tower, row["number"]] = row

    def snapshot(self):
        with self.lock:
            self.refresh()
            elapsed = 0
            if self.started is not None:
                end = self.finished or time.monotonic()
                elapsed = int(end - self.started)

            rows = []
            for record in self.records.values():
                row = record.copy()
                row["x"], row["y"] = self.positions[row["id"]]
                rows.append(row)
            return {
                "running": self.child is not None,
                "status": self.status, "pending": self.pending,
                "elapsed": elapsed,
                "records": rows
            }


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def respond(self, data, mime="application/json", code=200):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(data)
        except ConnectionError:
            pass

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/api/state":
            self.respond(self.server.mission.snapshot())
        elif path in FILES:
            name, mime = FILES[path]
            file = ROOT / "web" / name
            self.respond(file.read_bytes(), mime)
        else:
            self.send_error(404)

    def do_POST(self):
        origin = self.headers.get("Origin")
        host = self.headers.get("Host")
        if self.headers.get("X-LEP") != "1" or (origin and urlsplit(origin).netloc != host):
            self.send_error(403)
            return
        if self.path not in ACTIONS:
            self.send_error(404)
            return

        mission = self.server.mission
        try:
            accepted = mission.command(ACTIONS[self.path])
        except OSError as error:
            self.respond({"error": str(error)}, code=500)
            return
        code = 200 if accepted else 409
        self.respond(mission.snapshot(), code=code)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8088)
    args = parser.parse_args()

    import rclpy
    from rclpy.signals import SignalHandlerOptions
    from std_msgs.msg import String

    mission = Mission()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    server.mission = mission

    rclpy.init(args=[], signal_handler_options=SignalHandlerOptions.NO)
    node = rclpy.create_node("lep_dashboard")
    node.create_subscription(String, "/insulators", mission.on_records, 50)
    node.create_subscription(String, "/lep/status", mission.on_status, 20)
    control = node.create_publisher(String, "/lep/control", 10)

    def send_command():
        with mission.lock:
            mission.refresh()
            if mission.pending:
                control.publish(String(data=mission.pending))

    node.create_timer(0.1, send_command)
    closing = threading.Event()

    def close(*args):
        closing.set()

    signal.signal(signal.SIGINT, close)
    signal.signal(signal.SIGTERM, close)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"ntounnt http://{args.host}:{args.port}", flush=True)

    try:
        while not closing.is_set():
            rclpy.spin_once(node, timeout_sec=0.2)
        server.shutdown()
        if mission.command("stop"):
            print("Ожидаем завершения посадки", flush=True)
            while mission.snapshot()["running"]:
                rclpy.spin_once(node, timeout_sec=0.2)
    finally:
        server.server_close()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
