"""Real competing processes without application transports."""
import subprocess
import sys
import unittest
import uuid


def launch(group, mode):
    return subprocess.Popen([sys.executable, "-m", "tests.test_instance", group, mode],
                            stdout=subprocess.PIPE, text=True)


class InstanceTests(unittest.TestCase):
    def test_race_exit_and_crash(self):
        group = uuid.uuid4().hex
        for modes in (("normal", "normal"), ("normal", "lab")):
            first = launch(group, modes[0])
            if modes[1] == "lab":
                self.assertEqual(first.stdout.readline().strip(), "owner")
            second = launch(group, modes[1])
            logs = [p.communicate(timeout=12)[0] for p in (first, second)]
            self.assertEqual(sorted(logs), sorted(["owner\nF\n" if modes[1] == "normal" else "L\n", "client\n"]))
            self.assertEqual([first.returncode, second.returncode], [0, 0])
        crash = launch(group, "crash")
        self.assertEqual(crash.communicate(timeout=6)[0], "owner\n")
        self.assertEqual(crash.returncode, 7)
        restart = launch(group, "restart")
        self.assertEqual(restart.communicate(timeout=6)[0], "owner\n")


if __name__ == "__main__":
    import os
    from PySide6.QtCore import QCoreApplication, QTimer
    from src.instance import Instance
    app = QCoreApplication([])
    guard = Instance(sys.argv[1])
    if not guard.enter(sys.argv[2] == "lab"):
        print("client")
    else:
        print("owner", flush=True)
        if sys.argv[2] == "crash":
            os._exit(7)
        if sys.argv[2] != "restart":
            guard.requested.connect(lambda action: (print(action.decode()), QTimer.singleShot(150, app.quit)))
            QTimer.singleShot(8000, app.quit)
            app.exec()
