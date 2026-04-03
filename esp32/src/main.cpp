/**
 * 컨베이어 벨트 ESP32 펌웨어
 *
 * 역할:
 *   1. TOF250 로더 센서로 주물 도착 감지 → 벨트 시작
 *   2. TOF250 검사 센서로 정위치 감지 → 벨트 정지 + RPi5에 검사 요청
 *   3. RPi5로부터 검사 완료 수신 → 벨트 재시작
 *   4. 시리얼(UART)로 RPi5와 JSON 메시지 교환
 *
 * 시리얼 프로토콜 (JSON, newline 구분):
 *   ESP32 → RPi5:
 *     {"type":"detected","sensor":"loader","distance":120}
 *     {"type":"detected","sensor":"inspector","distance":85}
 *     {"type":"status","belt":"running","speed":128}
 *     {"type":"status","belt":"stopped","reason":"inspection"}
 *
 *   RPi5 → ESP32:
 *     {"cmd":"start"}           — 벨트 시작
 *     {"cmd":"stop"}            — 벨트 정지
 *     {"cmd":"speed","value":200}  — 속도 변경
 *     {"cmd":"inspection_done","result":"pass"}  — 검사 완료
 */

#include <Arduino.h>
#include <Wire.h>
#include "config.h"

// ── 벨트 상태 ──
enum BeltState {
    IDLE,           // 대기 (주물 없음)
    RUNNING,        // 구동 중
    APPROACHING,    // 검사 구간 접근 (감속)
    INSPECTING,     // 검사 중 (정지)
};

BeltState beltState = IDLE;
uint8_t currentSpeed = 0;

// ── TOF250 거리 읽기 ──
int readTOF250(uint8_t addr) {
    Wire.beginTransmission(addr);
    Wire.write(0x00);  // 거리 레지스터
    if (Wire.endTransmission(false) != 0) {
        return -1;  // 통신 실패
    }
    Wire.requestFrom(addr, (uint8_t)2);
    if (Wire.available() >= 2) {
        int high = Wire.read();
        int low = Wire.read();
        return (high << 8) | low;
    }
    return -1;
}

// ── 모터 속도 설정 ──
void setMotorSpeed(uint8_t speed) {
    currentSpeed = speed;
    ledcWrite(PWM_CHANNEL, speed);
    if (speed > 0) {
        digitalWrite(MOTOR_EN_PIN, HIGH);
    } else {
        digitalWrite(MOTOR_EN_PIN, LOW);
    }
}

// ── 시리얼 JSON 전송 ──
void sendJson(const char* json) {
    Serial.println(json);
}

void sendDetected(const char* sensor, int distance) {
    char buf[80];
    snprintf(buf, sizeof(buf),
        "{\"type\":\"detected\",\"sensor\":\"%s\",\"distance\":%d}",
        sensor, distance);
    sendJson(buf);
}

void sendStatus() {
    const char* stateStr;
    const char* reason = "";
    switch (beltState) {
        case IDLE:        stateStr = "idle"; break;
        case RUNNING:     stateStr = "running"; break;
        case APPROACHING: stateStr = "approaching"; break;
        case INSPECTING:  stateStr = "stopped"; reason = "inspection"; break;
        default:          stateStr = "unknown"; break;
    }
    char buf[120];
    snprintf(buf, sizeof(buf),
        "{\"type\":\"status\",\"belt\":\"%s\",\"speed\":%d,\"reason\":\"%s\"}",
        stateStr, currentSpeed, reason);
    sendJson(buf);
}

// ── 시리얼 명령 처리 ──
String serialBuffer = "";

void processCommand(const String& line) {
    // 간이 JSON 파싱 (ArduinoJson 미사용 — 경량화)
    if (line.indexOf("\"cmd\":\"start\"") >= 0) {
        beltState = RUNNING;
        setMotorSpeed(BELT_SPEED_DEFAULT);
        sendStatus();
    }
    else if (line.indexOf("\"cmd\":\"stop\"") >= 0) {
        beltState = IDLE;
        setMotorSpeed(BELT_SPEED_STOP);
        sendStatus();
    }
    else if (line.indexOf("\"cmd\":\"speed\"") >= 0) {
        int idx = line.indexOf("\"value\":");
        if (idx >= 0) {
            int val = line.substring(idx + 8).toInt();
            if (val >= 0 && val <= 255) {
                setMotorSpeed((uint8_t)val);
                sendStatus();
            }
        }
    }
    else if (line.indexOf("\"cmd\":\"inspection_done\"") >= 0) {
        // 검사 완료 → 벨트 재시작
        beltState = RUNNING;
        setMotorSpeed(BELT_SPEED_DEFAULT);
        sendStatus();
    }
}

// ── 타이밍 ──
unsigned long lastLoaderPoll = 0;
unsigned long lastInspectorPoll = 0;
unsigned long lastStatusReport = 0;
bool loaderPrevDetected = false;
bool inspectorPrevDetected = false;

// ── Setup ──
void setup() {
    Serial.begin(SERIAL_BAUD);
    Wire.begin();  // I2C 마스터

    // 모터 핀 설정
    pinMode(MOTOR_DIR_PIN, OUTPUT);
    pinMode(MOTOR_EN_PIN, OUTPUT);
    digitalWrite(MOTOR_DIR_PIN, HIGH);  // 정방향
    digitalWrite(MOTOR_EN_PIN, LOW);    // 초기 비활성

    // PWM 설정
    ledcSetup(PWM_CHANNEL, PWM_FREQ, PWM_RESOLUTION);
    ledcAttachPin(MOTOR_PWM_PIN, PWM_CHANNEL);
    setMotorSpeed(BELT_SPEED_STOP);

    Serial.println("{\"type\":\"boot\",\"device\":\"esp32_conveyor\",\"version\":\"0.1.0\"}");
}

// ── Loop ──
void loop() {
    unsigned long now = millis();

    // 1. 시리얼 명령 수신
    while (Serial.available()) {
        char c = Serial.read();
        if (c == '\n') {
            serialBuffer.trim();
            if (serialBuffer.length() > 0) {
                processCommand(serialBuffer);
            }
            serialBuffer = "";
        } else {
            serialBuffer += c;
        }
    }

    // 2. 로더 TOF250 폴링 (주물 도착 감지)
    if (now - lastLoaderPoll >= TOF_POLL_MS) {
        lastLoaderPoll = now;
        int dist = readTOF250(TOF_LOADER_ADDR);
        if (dist >= 0) {
            bool detected = dist <= LOADER_TRIGGER_MM;
            // 상승 엣지: 주물 새로 감지
            if (detected && !loaderPrevDetected) {
                sendDetected("loader", dist);
                // 벨트가 대기 상태면 자동 시작
                if (beltState == IDLE) {
                    beltState = RUNNING;
                    setMotorSpeed(BELT_SPEED_DEFAULT);
                }
            }
            loaderPrevDetected = detected;
        }
    }

    // 3. 검사 구간 TOF250 폴링 (정위치 정지)
    if (now - lastInspectorPoll >= TOF_INSPECT_POLL_MS) {
        lastInspectorPoll = now;
        int dist = readTOF250(TOF_INSPECTOR_ADDR);
        if (dist >= 0) {
            bool detected = dist <= INSPECTOR_STOP_MM;
            // 상승 엣지: 검사 위치 도달
            if (detected && !inspectorPrevDetected && beltState == RUNNING) {
                sendDetected("inspector", dist);
                beltState = INSPECTING;
                setMotorSpeed(BELT_SPEED_STOP);
            }
            inspectorPrevDetected = detected;
        }
    }

    // 4. 상태 보고 (1초 간격)
    if (now - lastStatusReport >= 1000) {
        lastStatusReport = now;
        sendStatus();
    }
}
