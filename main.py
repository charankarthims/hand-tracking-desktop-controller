
import os
import sys
import cv2
import math
import time
import uuid
import struct
import ctypes
import threading
import mediapipe as mp
import pystray

from PIL import Image, ImageDraw
from ctypes import wintypes
from pycaw.pycaw import AudioUtilities


# ============================================================
# CONFIGURATION
# ============================================================

CAMERA_INDEX = 0

MIN_DISTANCE = 0.15
MAX_DISTANCE = 0.75

SMOOTHING = 0.20
OSD_THRESHOLD = 0.025

MODEL_PATH = os.path.join(
    getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))),
    "hand_landmarker.task"
)


# ============================================================
# WINDOWS API
# ============================================================

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

WM_POWERBROADCAST = 0x0218
PBT_POWERSETTINGCHANGE = 0x8013
WM_CLOSE = 0x0010
WM_DESTROY = 0x0002

VK_VOLUME_UP = 0xAF
VK_VOLUME_DOWN = 0xAE
KEYEVENTF_KEYUP = 0x0002

GUID_ENERGY_SAVER_STATUS = uuid.UUID(
    "550E8400-E29B-41D4-A716-446655440000"
)


# ============================================================
# SHARED STATE
# ============================================================

exit_event = threading.Event()

manual_paused = False
energy_saver_on = False

state_lock = threading.Lock()

tray_icon = None
power_window = None

current_volume = 0.0
last_osd_volume = 0.0

volume_control = None


# ============================================================
# AUDIO INITIALIZATION
# ============================================================

def initialize_audio():
    global volume_control
    global current_volume
    global last_osd_volume

    devices = AudioUtilities.GetSpeakers()

    if devices is None:
        raise RuntimeError("No audio output device found")

    volume_control = devices.EndpointVolume

    current_volume = volume_control.GetMasterVolumeLevelScalar()
    last_osd_volume = current_volume

    print("Audio initialized")


# ============================================================
# WINDOWS VOLUME INDICATOR
# ============================================================

def set_volume_with_windows_indicator(target_volume):
    global last_osd_volume

    target_volume = max(0.0, min(1.0, target_volume))

    if abs(target_volume - last_osd_volume) >= OSD_THRESHOLD:

        volume_key = (
            VK_VOLUME_UP
            if target_volume > last_osd_volume
            else VK_VOLUME_DOWN
        )

        user32.keybd_event(volume_key, 0, 0, 0)

        user32.keybd_event(
            volume_key,
            0,
            KEYEVENTF_KEYUP,
            0
        )

        time.sleep(0.015)

        volume_control.SetMasterVolumeLevelScalar(
            target_volume,
            None
        )

        last_osd_volume = target_volume

    else:
        volume_control.SetMasterVolumeLevelScalar(
            target_volume,
            None
        )


# ============================================================
# ENERGY SAVER DETECTION
# ============================================================

class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8)
    ]


class POWERBROADCAST_SETTING(ctypes.Structure):
    _fields_ = [
        ("PowerSetting", GUID),
        ("DataLength", wintypes.DWORD),
        ("Data", ctypes.c_ubyte * 1)
    ]


def make_guid(value):
    return GUID.from_buffer_copy(
        uuid.UUID(str(value)).bytes_le
    )


energy_guid = make_guid(GUID_ENERGY_SAVER_STATUS)


def energy_saver_changed(value):
    global energy_saver_on

    with state_lock:
        energy_saver_on = (value != 0)

    if value == 0:
        print("Energy Saver OFF - camera can resume")
    else:
        print("Energy Saver ON - camera paused")


WNDPROC = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t,
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM
)


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HANDLE),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR)
    ]


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt_x", ctypes.c_long),
        ("pt_y", ctypes.c_long)
    ]


def window_procedure(hwnd, message, wparam, lparam):

    if message == WM_POWERBROADCAST:

        if wparam == PBT_POWERSETTINGCHANGE and lparam:

            setting = ctypes.cast(
                lparam,
                ctypes.POINTER(POWERBROADCAST_SETTING)
            ).contents

            received_guid = ctypes.string_at(
                ctypes.byref(setting.PowerSetting),
                ctypes.sizeof(GUID)
            )

            expected_guid = ctypes.string_at(
                ctypes.byref(energy_guid),
                ctypes.sizeof(GUID)
            )

            if received_guid == expected_guid:
                if setting.DataLength >= 4:

                    data_address = (
                        lparam
                        + POWERBROADCAST_SETTING.Data.offset
                    )

                    value = struct.unpack(
                        "<I",
                        ctypes.string_at(data_address, 4)
                    )[0]

                    energy_saver_changed(value)

        return 1

    if message == WM_CLOSE:
        user32.DestroyWindow(hwnd)
        return 0

    if message == WM_DESTROY:
        user32.PostQuitMessage(0)
        return 0

    return user32.DefWindowProcW(
        hwnd,
        message,
        wparam,
        lparam
    )


window_callback = WNDPROC(window_procedure)


def energy_saver_listener():

    global power_window

    class_name = "HandTrackingEnergySaverListener"

    instance = kernel32.GetModuleHandleW(None)

    window_class = WNDCLASSW()
    window_class.lpfnWndProc = window_callback
    window_class.hInstance = instance
    window_class.lpszClassName = class_name

    atom = user32.RegisterClassW(
        ctypes.byref(window_class)
    )

    if not atom:
        print("Could not register power notification window")
        return

    power_window = user32.CreateWindowExW(
        0,
        class_name,
        "Energy Saver Listener",
        0,
        0, 0, 0, 0,
        None,
        None,
        instance,
        None
    )

    if not power_window:
        print("Could not create power notification window")
        return

    user32.RegisterPowerSettingNotification.restype = wintypes.HANDLE

    notification = user32.RegisterPowerSettingNotification(
        power_window,
        ctypes.byref(energy_guid),
        0
    )

    if not notification:
        print("Could not register Energy Saver notification")
    else:
        print("Energy Saver listener active")

    message = MSG()

    while not exit_event.is_set():

        result = user32.GetMessageW(
            ctypes.byref(message),
            None,
            0,
            0
        )

        if result <= 0:
            break

        user32.TranslateMessage(ctypes.byref(message))
        user32.DispatchMessageW(ctypes.byref(message))

    if notification:
        user32.UnregisterPowerSettingNotification(notification)

    power_window = None


# ============================================================
# SYSTEM TRAY
# ============================================================

def create_tray_image():

    image = Image.new(
        "RGB",
        (64, 64),
        (30, 30, 30)
    )

    draw = ImageDraw.Draw(image)

    draw.ellipse(
        (8, 8, 56, 56),
        fill=(35, 130, 220)
    )

    draw.text(
        (19, 22),
        "HT",
        fill="white"
    )

    return image


def is_camera_paused():

    with state_lock:
        return manual_paused or energy_saver_on


def toggle_pause(icon, item):

    global manual_paused

    with state_lock:
        manual_paused = not manual_paused

        paused = manual_paused

    print(
        "Camera manually paused"
        if paused
        else "Camera manually resumed"
    )

    icon.update_menu()


def get_pause_label(item):

    with state_lock:
        paused = manual_paused

    return "Resume Camera" if paused else "Pause Camera"


def get_status_label(item):

    with state_lock:

        if manual_paused:
            return "Status: Manually paused"

        if energy_saver_on:
            return "Status: Energy Saver active"

    return "Status: Running"


def exit_application(icon, item):

    exit_event.set()

    if power_window:
        user32.PostMessageW(
            power_window,
            WM_CLOSE,
            0,
            0
        )

    icon.stop()


def start_tray():

    global tray_icon

    menu = pystray.Menu(

        pystray.MenuItem(
            get_status_label,
            None,
            enabled=False
        ),

        pystray.MenuItem(
            get_pause_label,
            toggle_pause
        ),

        pystray.MenuItem(
            "Exit",
            exit_application
        )
    )

    tray_icon = pystray.Icon(
        "HandTrackingVolume",
        create_tray_image(),
        "Hand Tracking Volume Controller",
        menu
    )

    tray_icon.run()


# ============================================================
# GESTURE DETECTION
# ============================================================

def detect_volume_gesture(hand_landmarks):

    middle_closed = (
        hand_landmarks[12].y >
        hand_landmarks[10].y
    )

    ring_closed = (
        hand_landmarks[16].y >
        hand_landmarks[14].y
    )

    pinky_raised = (
        hand_landmarks[20].y <
        hand_landmarks[18].y
    )

    gesture_active = (
        middle_closed
        and ring_closed
        and pinky_raised
    )

    if not gesture_active:
        return None

    thumb = hand_landmarks[4]
    index = hand_landmarks[8]

    wrist = hand_landmarks[0]
    middle_base = hand_landmarks[9]

    pinch_distance = math.hypot(
        thumb.x - index.x,
        thumb.y - index.y
    )

    hand_size = math.hypot(
        wrist.x - middle_base.x,
        wrist.y - middle_base.y
    )

    if hand_size <= 0:
        return None

    relative_distance = pinch_distance / hand_size

    target_volume = (
        relative_distance - MIN_DISTANCE
    ) / (
        MAX_DISTANCE - MIN_DISTANCE
    )

    target_volume = max(
        0.0,
        min(1.0, target_volume)
    )

    return target_volume


# ============================================================
# CAMERA AND HAND TRACKING
# ============================================================

def camera_worker():

    global current_volume

    if not os.path.exists(MODEL_PATH):
        print("ERROR: hand_landmarker.task not found")
        return

    base_options = mp.tasks.BaseOptions(
        model_asset_path=MODEL_PATH
    )

    options = mp.tasks.vision.HandLandmarkerOptions(
        base_options=base_options,
        running_mode=mp.tasks.vision.RunningMode.VIDEO,
        num_hands=2,
        min_hand_detection_confidence=0.6,
        min_hand_presence_confidence=0.6,
        min_tracking_confidence=0.6
    )

    landmarker = mp.tasks.vision.HandLandmarker.create_from_options(
        options
    )

    camera = None

    try:

        while not exit_event.is_set():

            if is_camera_paused():

                if camera is not None:
                    camera.release()
                    camera = None
                    print("Camera released")

                time.sleep(0.25)
                continue

            if camera is None:

                camera = cv2.VideoCapture(CAMERA_INDEX)

                if not camera.isOpened():

                    print("Could not open camera")

                    camera.release()
                    camera = None

                    time.sleep(2)
                    continue

                print("Camera started")

            success, frame = camera.read()

            if not success:
                time.sleep(0.05)
                continue

            frame = cv2.flip(frame, 1)

            rgb_frame = cv2.cvtColor(
                frame,
                cv2.COLOR_BGR2RGB
            )

            mp_image = mp.Image(
                image_format=mp.ImageFormat.SRGB,
                data=rgb_frame
            )

            timestamp_ms = int(
                time.monotonic() * 1000
            )

            result = landmarker.detect_for_video(
                mp_image,
                timestamp_ms
            )

            # Only one active hand controls volume per frame.
            # Either the left or right hand can be used.

            active_target = None

            if result.hand_landmarks:

                for hand_landmarks in result.hand_landmarks:

                    target = detect_volume_gesture(
                        hand_landmarks
                    )

                    if target is not None:
                        active_target = target
                        break

            if active_target is not None:

                current_volume = (
                    (1.0 - SMOOTHING) * current_volume
                    + SMOOTHING * active_target
                )

                set_volume_with_windows_indicator(
                    current_volume
                )

    finally:

        if camera is not None:
            camera.release()

        landmarker.close()

        print("Camera and hand tracker stopped")


# ============================================================
# APPLICATION START
# ============================================================

def main():

    initialize_audio()

    power_thread = threading.Thread(
        target=energy_saver_listener,
        daemon=True
    )

    power_thread.start()

    camera_thread = threading.Thread(
        target=camera_worker,
        daemon=True
    )

    camera_thread.start()

    tray_thread = threading.Thread(
        target=start_tray,
        daemon=True
    )

    tray_thread.start()

    print("Hand Tracking Volume Controller started")

    try:

        while not exit_event.is_set():
            time.sleep(0.5)

    except KeyboardInterrupt:

        exit_event.set()

    finally:

        if power_window:
            user32.PostMessageW(
                power_window,
                WM_CLOSE,
                0,
                0
            )

        camera_thread.join(timeout=5)

        print("Application exited")


if __name__ == "__main__":
    main()
