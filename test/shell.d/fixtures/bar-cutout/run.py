import json
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path


def run(case, source, model):
  # Hyprland's Unix socket path has to fit even if the suite's TMPDIR is long.
  with tempfile.TemporaryDirectory(prefix="bar-cutout-", dir="/tmp") as directory:
    work = Path(directory)
    runtime = work / "run"
    runtime.mkdir(mode=0o700)
    instance = runtime / "hypr" / "isolated"
    instance.mkdir(parents=True)
    (work / "BarModel.js").symlink_to(model)
    screens = work / "screens.json"
    screens.write_text(json.dumps({"screens": [{"name": "eDP-1", "width": 1440, "height": 810}]}))
    panel = source.split("  component BarPanel: PanelWindow {", 1)[1]
    fixture = Path(__file__).with_name("shell.qml.in").read_text()
    # Run the production bindings, not a separately implemented approximation.
    def capture(pattern, text):
      return re.search(pattern, text, re.M).group()

    bindings = capture(r"^    readonly property var panelMode:[\s\S]+?(?=^    // The same thickness)", panel)
    completion = capture(r"^    Component.onCompleted:[^\n]+", panel)
    for token, part in {
        "modeFunction": capture(r"^  function panelModeFor\(screen\) \{[\s\S]+?^  \}", source),
        "visibility": capture(r"^    visible:[^\n]+", panel),
        "bindings": bindings,
        "completion": "" if completion in bindings else completion,
    }.items():
      fixture = fixture.replace(f"@{token}@", part)
    (work / "shell.qml").write_text(fixture)
    with socket.socket(socket.AF_UNIX) as control, socket.socket(socket.AF_UNIX) as events:
      for listener, suffix in ((control, ""), (events, "2")):
        listener.bind(str(instance / f".socket{suffix}.sock"))
        listener.listen()

      def serve():
        started = None
        while True:
          conn, _ = control.accept()
          with conn:
            request = conn.recv(1024)
            if b"monitors" not in request:
              reply = {} if b"activewindow" in request else []
            else:
              now = time.monotonic()
              if started is None:
                started = now
              elapsed = now - started
              ready = elapsed >= (0.45 if case == "ready" else 2.15)
              reply = [{
                "id": 0, "name": "eDP-1", "width": 1920 if ready else 0, "height": 1080 if ready else 0,
                "refreshRate": 60, "x": 0, "y": 0, "scale": 4 / 3, "focused": True,
                "transform": int(case == "ready" and 1.15 < elapsed < 1.65),
                "activeWorkspace": {"id": 1, "name": "1"}, "specialWorkspace": {"id": 0, "name": ""},
                "reserved": [0, 0, 0, 0], "dpmsStatus": True, "disabled": False,
              }]
            conn.sendall(json.dumps(reply).encode())

      threading.Thread(target=serve, daemon=True).start()
      env = {
        "HOME": directory, "XDG_RUNTIME_DIR": str(runtime), "HYPRLAND_INSTANCE_SIGNATURE": "isolated",
        "QT_QPA_PLATFORM": "offscreen:configfile=" + str(screens), "QT_QUICK_BACKEND": "software",
        "PATH": "/usr/bin", "LC_ALL": "C.UTF-8",
      }
      result = subprocess.run(
        ["dbus-run-session", "--", "quickshell", "--no-color", "-p", str(work)],
        env=env, timeout=10, check=False, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
      )
    expected = ["true false 0", "false true 48"]
    expected.insert(1, "true true 0" if case == "timeout" else "false true 0")
    samples = re.findall(r"CUTOUT (.+)", result.stdout)
    if result.returncode or "Binding loop detected" in result.stdout or not all(s in samples for s in expected):
      sys.exit(f"{case}: expected {expected}; got:\n{result.stdout}")
    if ("true true 0" in samples) != (case == "timeout"):
      sys.exit(f"{case}: incorrect pending visibility:\n{result.stdout}")


root = Path(sys.argv[1]).resolve()
bar = root / "shell/plugins/bar"
source = Path(sys.argv[2]) if len(sys.argv) > 2 else bar / "Bar.qml"
for case in ("ready", "timeout"):
  run(case, source.read_text(), bar / "BarModel.js")
  print(f"ok - bar cutout {case}", flush=True)
