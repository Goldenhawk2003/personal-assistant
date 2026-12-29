import subprocess
import os
from pathlib import Path

class FireStick:
    def __init__(self, ip: str, adb_path: str):
        self.ip = ip
        self.adb_path = adb_path
        if not Path(self.adb_path).exists():
                raise FileNotFoundError(
                    f"ADB executable not found: {self.adb_path}"
                )

    FIRESTICK_APPS = {
         "netflix": {
        "package": "com.netflix.ninja",
        "activity": ".MainActivity",
    },
    }
    def connect(self):
        result = subprocess.run(
            [self.adb_path, "connect", f"{self.ip}:5555"],
            capture_output=True,
            text=True,
        )

        if "connected" not in result.stdout.lower():
            raise RuntimeError(
                "Could not connect to Fire Stick. It may be asleep or offline."
            )

    def _run_shell(self, *args):
        result = subprocess.run(
            [
                self.adb_path,
                "-s",
                f"{self.ip}:5555",
                "shell",
                *args,
            ],
            capture_output=True,
            text=True,
        )


        if result.returncode != 0:
            raise RuntimeError(
                f"ADB command failed.\n"
                f"stdout: {result.stdout}\n"
                f"stderr: {result.stderr}"
            )

        return result.stdout

    def home(self):
        self._run_shell("input", "keyevent", "KEYCODE_HOME")

    def back(self):
        self._run_shell("input", "keyevent", "KEYCODE_BACK")
    
    def start_app(self, package_name: str, activity_name: str):
        self._run_shell(
            "am",
            "start",
            "-n",
            f"{package_name}/{activity_name}",
        )

    def start_app_by_name(self, app_name: str):
        app_name = app_name.lower().strip()

        package_name = self.FIRESTICK_APPS.get(app_name)

        if package_name is None:
            raise ValueError(f"Unknown app: {app_name}")

        self.start_app(
        package_name["package"],
        package_name["activity"],
    )

    def play_pause(self):
        self._run_shell(
            "input",
            "keyevent",
            "KEYCODE_MEDIA_PLAY_PAUSE",
        )
    def pause(self):
        self._run_shell(
            "input",
            "keyevent",
            "KEYCODE_MEDIA_PAUSE",
        )