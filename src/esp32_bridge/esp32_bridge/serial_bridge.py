"""ESP32 시리얼 ↔ ROS2 토픽 브릿지 노드.

ESP32에서 시리얼(UART/USB)로 수신한 JSON 메시지를 ROS2 토픽으로 변환하고,
ROS2 토픽의 명령을 ESP32로 전달한다.

ESP32 → RPi5 (시리얼 → ROS2 토픽):
  {"type":"detected","sensor":"loader","distance":120}   → /conveyor/loader/detected (Bool)
  {"type":"detected","sensor":"inspector","distance":85} → /conveyor/inspector/detected (Bool)
  {"type":"status","belt":"running","speed":128}          → /conveyor/belt/status (String)

RPi5 → ESP32 (ROS2 토픽 → 시리얼):
  /conveyor/cmd/start (Empty)           → {"cmd":"start"}
  /conveyor/cmd/stop (Empty)            → {"cmd":"stop"}
  /conveyor/inspection/result (String)  → {"cmd":"inspection_done","result":"pass"}
"""

import json
import threading

import rclpy
from rclpy.node import Node
from std_msgs.msg import Bool, Empty, Float32, String

import serial


class SerialBridge(Node):
    """ESP32 시리얼 ↔ ROS2 토픽 브릿지."""

    def __init__(self):
        super().__init__("esp32_serial_bridge")

        # 파라미터
        self.declare_parameter("serial.port", "/dev/ttyUSB0")
        self.declare_parameter("serial.baud_rate", 115200)
        self.declare_parameter("serial.timeout_sec", 1.0)

        port = self.get_parameter("serial.port").value
        baud = self.get_parameter("serial.baud_rate").value
        timeout = self.get_parameter("serial.timeout_sec").value

        # 시리얼 연결
        try:
            self._ser = serial.Serial(port, baud, timeout=timeout)
            self.get_logger().info(f"ESP32 연결 성공: {port} @ {baud}bps")
        except serial.SerialException as e:
            self.get_logger().error(f"ESP32 시리얼 연결 실패: {e}")
            self._ser = None

        # 발행: ESP32에서 수신한 데이터 → ROS2
        self._loader_pub = self.create_publisher(Bool, "/conveyor/loader/detected", 10)
        self._loader_dist_pub = self.create_publisher(Float32, "/conveyor/loader/distance", 10)
        self._inspector_pub = self.create_publisher(Bool, "/conveyor/inspector/detected", 10)
        self._inspector_dist_pub = self.create_publisher(Float32, "/conveyor/inspector/distance", 10)
        self._belt_status_pub = self.create_publisher(String, "/conveyor/belt/status", 10)

        # 구독: ROS2 명령 → ESP32로 전달
        self.create_subscription(Empty, "/conveyor/cmd/start", self._on_cmd_start, 10)
        self.create_subscription(Empty, "/conveyor/cmd/stop", self._on_cmd_stop, 10)
        self.create_subscription(String, "/conveyor/inspection/result", self._on_inspection_result, 10)

        # 시리얼 수신 스레드
        if self._ser:
            self._reader_thread = threading.Thread(target=self._serial_reader, daemon=True)
            self._reader_thread.start()

    def _serial_reader(self):
        """시리얼 수신 루프 (별도 스레드)."""
        while rclpy.ok():
            try:
                line = self._ser.readline().decode("utf-8").strip()
                if not line:
                    continue
                self._handle_esp32_message(line)
            except (serial.SerialException, UnicodeDecodeError) as e:
                self.get_logger().warn(f"시리얼 수신 오류: {e}")

    def _handle_esp32_message(self, line: str):
        """ESP32 JSON 메시지 파싱 후 ROS2 토픽 발행."""
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            return

        msg_type = data.get("type")

        if msg_type == "detected":
            sensor = data.get("sensor")
            distance = data.get("distance", 0)

            if sensor == "loader":
                self._loader_pub.publish(Bool(data=True))
                self._loader_dist_pub.publish(Float32(data=float(distance)))
                self.get_logger().info(f"로더 감지: {distance}mm")

            elif sensor == "inspector":
                self._inspector_pub.publish(Bool(data=True))
                self._inspector_dist_pub.publish(Float32(data=float(distance)))
                self.get_logger().info(f"검사 위치 도달: {distance}mm")

        elif msg_type == "status":
            belt = data.get("belt", "unknown")
            speed = data.get("speed", 0)
            status_msg = String()
            status_msg.data = json.dumps({"belt": belt, "speed": speed})
            self._belt_status_pub.publish(status_msg)

    def _send_to_esp32(self, cmd: dict):
        """ESP32로 JSON 명령 전송."""
        if self._ser and self._ser.is_open:
            line = json.dumps(cmd) + "\n"
            self._ser.write(line.encode("utf-8"))

    def _on_cmd_start(self, msg: Empty):
        self._send_to_esp32({"cmd": "start"})
        self.get_logger().info("ESP32 → 벨트 시작 명령")

    def _on_cmd_stop(self, msg: Empty):
        self._send_to_esp32({"cmd": "stop"})
        self.get_logger().info("ESP32 → 벨트 정지 명령")

    def _on_inspection_result(self, msg: String):
        self._send_to_esp32({"cmd": "inspection_done", "result": msg.data})
        self.get_logger().info(f"ESP32 → 검사 완료 ({msg.data})")


def main(args=None):
    rclpy.init(args=args)
    node = SerialBridge()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if node._ser:
            node._ser.close()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
