from pathlib import Path
import subprocess
import time

import cv2
from picamera2 import Picamera2
from ultralytics import YOLO

BASE = Path(__file__).resolve().parent
MODEL = BASE / "best_ncnn_model"
LED_PROGRAM = BASE / "helmet_led"
ALARM_SECONDS = 3.0
MAX_FRAME_GAP = 2.0


def main():
    if not MODEL.is_dir():
        raise FileNotFoundError(f"Model not found: {MODEL}")
    if not LED_PROGRAM.is_file():
        raise FileNotFoundError(
            f"LED program not found: {LED_PROGRAM}. "
            "Compile with: gcc helmet_led.c -o helmet_led -lwiringPi"
        )

    model = YOLO(str(MODEL))
    names = model.names
    if "no_helmet" not in names.values():
        raise ValueError(f"Model has no no_helmet class: {names}")

    # The C program owns the LED GPIO; commands go through its stdin pipe.
    led = subprocess.Popen(
        [str(LED_PROGRAM)], stdin=subprocess.PIPE, text=True, bufsize=1
    )
    camera = None
    last_sent = None

    def send(state):
        nonlocal last_sent
        if led.poll() is not None:
            raise RuntimeError(f"LED program exited: {led.returncode}")
        if state != last_sent:
            try:
                led.stdin.write(state + "\n")
                led.stdin.flush()
            except BrokenPipeError as exc:
                raise RuntimeError("LED program stopped") from exc
            last_sent = state

    try:
        send("O")
        camera = Picamera2()
        camera.preview_configuration.main.size = (640, 480)
        camera.preview_configuration.main.format = "RGB888"
        camera.preview_configuration.align()
        camera.configure("preview")
        camera.start()

        start = None
        candidate = None
        previous_frame = None
        while True:
            frame = camera.capture_array()
            result = model.predict(source=frame, conf=0.5, verbose=False)[0]
            now = time.monotonic()
            detected = {names[int(box.cls[0])] for box in result.boxes}
            # Do not count long gaps with no successful inference as detection time.
            if previous_frame is not None and now - previous_frame > MAX_FRAME_GAP:
                start = None
                candidate = None
            previous_frame = now

            # If both are detected, prioritise the missing-helmet warning.
            current = (
                "R" if "no_helmet" in detected
                else "B" if "helmet" in detected
                else None
            )
            if current is None:
                candidate = None
                start = None
                send("O")
            else:
                if current != candidate:
                    candidate = current
                    start = now
                send(current if now - start >= ALARM_SECONDS else "O")

            cv2.imshow("Helmet detection", result.plot())
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        try:
            if camera is not None:
                camera.close()
            cv2.destroyAllWindows()
        finally:
            if led.stdin:
                led.stdin.close()
            try:
                led.wait(timeout=3)
            except subprocess.TimeoutExpired:
                led.terminate()
                led.wait(timeout=3)


if __name__ == "__main__":
    main()
