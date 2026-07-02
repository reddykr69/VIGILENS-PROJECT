\# 👁️ VigiLens



\### Intelligent AI-Driven Video Surveillance System for Real-Time Abandoned Object Detection



> An AI-powered desktop surveillance application that automatically detects unattended objects from live CCTV or webcam feeds using Computer Vision and Deep Learning.



\---



\## 📌 Overview



VigiLens is a Windows-based surveillance application designed to enhance public safety by automatically detecting unattended objects such as backpacks, handbags, and suitcases in real time.



The system combines object detection, object tracking, ownership association, and intelligent alert generation to reduce manual monitoring efforts in surveillance environments.



\---



\## ✨ Key Features



\- Real-time object detection

\- Live webcam support

\- CCTV video file support

\- Person-object association

\- Ownership tracking

\- Unattended object detection

\- Automated alert generation

\- Alert acknowledgement and reset

\- Modern desktop GUI

\- Windows executable (.exe)



\---



\## 🖥 Demo



| Login | Dashboard |

|-------|-----------|

| ![Login Screen](images/login.png) | \*(Add Screenshot)\* |



\---



\## ⚙️ Tech Stack



\*\*Programming Language\*\*



\- Python



\*\*Computer Vision\*\*



\- OpenCV

\- YOLOv8



\*\*Deep Learning\*\*



\- PyTorch

\- Ultralytics



\*\*Desktop Application\*\*



\- PyQt5



\*\*Utilities\*\*



\- NumPy

\- PyInstaller



\---



\## 🏗 Architecture



```

Camera / CCTV

&#x20;     │

&#x20;     ▼

Video Frame Processing

&#x20;     │

&#x20;     ▼

Object Detection

&#x20;     │

&#x20;     ▼

Object Tracking

&#x20;     │

&#x20;     ▼

Ownership Association

&#x20;     │

&#x20;     ▼

Unattended Object Detection

&#x20;     │

&#x20;     ▼

Alert Generation

&#x20;     │

&#x20;     ▼

Desktop Dashboard

```



\---



\## 📂 Project Structure



```

VigiLens

│

├── assets/

├── models/

├── src/

│   ├── camera.py

│   ├── detection.py

│   ├── tracking.py

│   ├── ownership.py

│   ├── alerts.py

│   ├── gui.py

│   └── main.py

│

├── ui/

├── screenshots/

├── requirements.txt

└── README.md

```



\---



\## 🚀 Getting Started



\### Clone Repository



```bash

git clone https://github.com/yourusername/VigiLens.git

```



\### Install Dependencies



```bash

pip install -r requirements.txt

```



\### Run Application



```bash

python src/main.py

```



\---



\## 📦 Build Windows Executable



```bash

pyinstaller --onefile --windowed src/main.py

```



\---



\## 📊 Workflow



```

User Login



↓



Select Webcam / CCTV



↓



Start Monitoring



↓



Detect Persons \& Objects



↓



Associate Owner



↓



Track Object



↓



Identify Unattended Object



↓



Generate Alert



↓



Operator Verification



↓



Reset Alert

```



\---



\## 🎯 Future Enhancements



\- Multi-camera monitoring

\- Face recognition

\- Weapon detection

\- Crowd analytics

\- Mobile notifications

\- Cloud dashboard

\- Edge AI deployment



\---



\## 📸 Screenshots



\### Login Screen



\*(Add Screenshot)\*



\---



\### Surveillance Dashboard



\*(Add Screenshot)\*



\---



\### Object Detection



\*(Add Screenshot)\*



\---



\### Alert Generation



\*(Add Screenshot)\*



\---



\## 💼 Resume Highlights



\*\*Developed an AI-powered desktop surveillance application capable of detecting unattended objects in real time using Computer Vision and Deep Learning.\*\*



\*\*Implemented person-object association, intelligent tracking, and automated alert generation while supporting both live webcam streams and CCTV footage.\*\*



\---



\## 👨‍💻 Author



\*\*Rupesh Reddy\*\*



Computer Science \& Engineering



LinkedIn: \*(Add Link)\*



GitHub: \*(Add Link)\*



\---



⭐ If you found this project interesting, consider giving it a Star.

