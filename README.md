# Casting Conveyor — 주물 컨베이어 벨트 검사 시스템

주조 공장 컨베이어 벨트의 주물 이송 + 비전 검사 + MES 연동 시스템.

## 시스템 아키텍처

```
ESP32 (실시간 제어)              RPi5 (비전 + ROS2)             MES 서버
┌─────────────────┐   UART/USB   ┌─────────────────────┐   REST API   ┌──────────┐
│ 모터 PWM 제어    │ ──────────→ │ esp32_bridge        │ ──────────→ │ FastAPI  │
│ TOF250 로더      │ ←────────── │ vision_inspector    │             │ SQLite   │
│ TOF250 검사구간  │   JSON      │ mes_bridge          │             │ :8000    │
│ 벨트 상태 관리   │             │ ROS2 Jazzy          │             └──────────┘
└─────────────────┘             └─────────────────────┘
   Arduino/ESP-IDF                 Python + OpenCV
```

## 하드웨어

| 장치 | 하드웨어 | 역할 |
|------|---------|------|
| 벨트 제어기 | ESP32 | 모터 PWM + TOF250 센서 2개 (I2C) |
| 비전 검사기 | Raspberry Pi 5 | 카메라 검사 + ROS2 Jazzy + MES 연동 |
| 카메라 | USB 카메라 또는 PiCamera2 | 주물 양품/불량 판정 |
| 로더 센서 | TOF250 (I2C: 0x52) | 주물 도착 감지 → 벨트 시작 |
| 검사 센서 | TOF250 (I2C: 0x53) | 검사 위치 정위치 → 벨트 정지 |

## 프로젝트 구조

```
casting-conveyor/
├── esp32/                    ← ESP32 펌웨어 (PlatformIO)
│   ├── src/main.cpp
│   ├── include/config.h
│   └── platformio.ini
│
├── src/                      ← ROS2 워크스페이스 (RPi5, colcon build)
│   ├── esp32_bridge/         ← ESP32 시리얼 ↔ ROS2 토픽 브릿지
│   ├── vision_inspector/     ← 카메라 품질 검사 노드
│   └── mes_bridge/           ← MES 서버 REST API 연동
│
├── docs/
├── scripts/
└── README.md
```

## ROS2 토픽

| 토픽 | 타입 | 방향 | 설명 |
|------|------|------|------|
| `/conveyor/loader/detected` | Bool | ESP32→RPi5 | 로더측 주물 감지 |
| `/conveyor/loader/distance` | Float32 | ESP32→RPi5 | 로더 TOF250 거리 (mm) |
| `/conveyor/inspector/detected` | Bool | ESP32→RPi5 | 검사 구간 도달 |
| `/conveyor/inspector/distance` | Float32 | ESP32→RPi5 | 검사 TOF250 거리 (mm) |
| `/conveyor/belt/status` | String | ESP32→RPi5 | 벨트 상태 JSON |
| `/conveyor/cmd/start` | Empty | RPi5→ESP32 | 벨트 시작 명령 |
| `/conveyor/cmd/stop` | Empty | RPi5→ESP32 | 벨트 정지 명령 |
| `/conveyor/inspection/result` | String | RPi5→ESP32 | 검사 결과 (pass/fail) |

## 빌드 및 실행

### ESP32 펌웨어
```bash
cd esp32
pio run --target upload
```

### ROS2 패키지 (RPi5)
```bash
cd ~/casting-conveyor
source /opt/ros/jazzy/setup.bash
colcon build
source install/setup.bash

# 전체 실행
ros2 launch esp32_bridge serial_bridge.launch.py
ros2 launch vision_inspector inspector.launch.py
ros2 launch mes_bridge mes_reporter.launch.py
```

## 작동 흐름

1. **주물 도착**: 로더 TOF250이 150mm 이내 감지 → ESP32가 벨트 모터 시작
2. **이송**: 벨트 구동 (기본 속도 50%)
3. **정위치 정지**: 검사 구간 TOF250이 100mm 이내 감지 → ESP32가 벨트 정지
4. **비전 검사**: RPi5 카메라가 주물 캡처 → OpenCV/ML 검사 → pass/fail 판정
5. **결과 전달**: 검사 결과를 ESP32에 전송 + MES 서버에 보고
6. **벨트 재시작**: ESP32가 검사 완료 수신 → 벨트 재시작 → 1번으로 반복
