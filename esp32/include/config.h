#pragma once

// ── 모터 제어 핀 ──
#define MOTOR_PWM_PIN      25   // PWM 출력 (벨트 속도)
#define MOTOR_DIR_PIN      26   // 방향 제어
#define MOTOR_EN_PIN       27   // 모터 드라이버 Enable

// PWM 설정
#define PWM_CHANNEL        0
#define PWM_FREQ           5000  // 5kHz
#define PWM_RESOLUTION     8     // 8비트 (0-255)

// ── TOF250 센서 I2C ──
#define TOF_LOADER_ADDR    0x52  // 로더측 센서
#define TOF_INSPECTOR_ADDR 0x53  // 검사 구간 센서

// 감지 거리 임계값 (mm)
#define LOADER_TRIGGER_MM    150  // 주물 도착 감지
#define INSPECTOR_STOP_MM    100  // 검사 위치 정지

// ── 시리얼 통신 (RPi5 ↔ ESP32) ──
#define SERIAL_BAUD        115200

// ── 벨트 속도 ──
#define BELT_SPEED_DEFAULT   128  // 0-255 (50% → 128)
#define BELT_SPEED_SLOW       64  // 감속 (검사 구간 접근 시)
#define BELT_SPEED_STOP        0

// ── 폴링 간격 ──
#define TOF_POLL_MS           50  // 20Hz (로더)
#define TOF_INSPECT_POLL_MS   33  // 30Hz (검사 구간 — 정밀 정지)
