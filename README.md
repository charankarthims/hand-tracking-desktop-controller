<p align="center">
  <img src="project-banner.png" width="100%" alt="Hand Tracking Desktop Controller">
</p>

# Hand Tracking Desktop Volume Controller

A gesture-based desktop volume controller built with Python, OpenCV, and MediaPipe. It allows users to adjust Windows system volume using real-time hand gestures captured through a webcam.

## Overview

This project uses computer vision and hand landmark detection to turn hand movements into desktop volume controls.

The application detects either the left or right hand and uses the distance between the thumb and index finger to determine the target volume.

## Features

- Real-time hand tracking using MediaPipe
- Supports detection of up to two hands
- Volume control using thumb-index finger pinching
- Pinky-raised gesture activation
- Smooth volume transitions
- Windows volume indicator integration
- System tray controls for pausing, resuming, and exiting
- Automatic camera pausing when Windows Energy Saver is active
- ## Application Preview

### System Tray Controls

![System Tray Controls](system-tray.png)

## Gesture Controls

| Gesture | Function |
|---|---|
| Raise pinky while keeping middle and ring fingers closed | Activate volume control |
| Move thumb and index finger closer together | Decrease volume |
| Move thumb and index finger farther apart | Increase volume |

Either the left or right hand can be used. Only one detected hand controls the volume at a time.

## Technologies Used

- Python
- OpenCV
- MediaPipe
- Pycaw
- Pystray
- Pillow
- Windows API

## Project Structure

```text
hand-tracking-desktop-controller/
│
├── main.py
├── hand_landmarker.task
├── requirements.txt
└── README.md
```

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/charankarthims/hand-tracking-desktop-controller.git
```

### 2. Navigate to the project directory

```bash
cd hand-tracking-desktop-controller
```

### 3. Create a virtual environment

```bash
python -m venv .venv
```

### 4. Activate the virtual environment

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

### 5. Install dependencies

```bash
pip install -r requirements.txt
```

### 6. Run the application

```bash
python main.py
```

## Requirements

- Windows operating system
- Python installed
- Webcam
- Working audio output device

## How It Works

1. The webcam captures video frames.
2. MediaPipe detects hand landmarks.
3. The application checks whether the required gesture is active.
4. The distance between the thumb and index finger is normalized relative to hand size.
5. The normalized distance is mapped to a target volume.
6. Smoothing is applied before updating Windows system volume.

## Future Improvements

- Customizable gesture mappings
- Improved gesture calibration
- Additional desktop controls
- Performance and responsiveness improvements
- User-configurable settings

## Author

**Charan Karthi**

GitHub: [@charankarthims](https://github.com/charankarthims)
---

## Application Preview

### System Tray Controls

![System Tray Controls](system-tray.png)

### Windows Volume Control

![Windows Volume Control](volume-control.png)

---

*Built as a hands-on project exploring computer vision, human-computer interaction, and Python-based desktop automation.*
