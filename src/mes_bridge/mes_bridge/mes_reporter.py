"""MES 서버 연동 노드 — 검사 결과 + 벨트 상태를 FastAPI 서버에 보고.

컨베이어 검사 결과를 MES 서버의 /api/quality/inspections에 POST하고,
벨트 상태를 주기적으로 보고한다.
"""

import json

import httpx
import rclpy
from rclpy.node import Node
from std_msgs.msg import String


class MesReporter(Node):
    """MES 서버 보고 노드."""

    def __init__(self):
        super().__init__("mes_reporter")

        self.declare_parameter("mes.api_base_url", "http://192.168.0.10:8000")
        self.declare_parameter("mes.report_interval_sec", 5)

        self._base_url = self.get_parameter("mes.api_base_url").value
        interval = self.get_parameter("mes.report_interval_sec").value

        self._client = httpx.Client(base_url=self._base_url, timeout=5.0)
        self._last_belt_status = "idle"
        self._inspection_count = 0
        self._pass_count = 0
        self._fail_count = 0

        # 구독: 검사 결과
        self.create_subscription(
            String, "/conveyor/inspection/result", self._on_inspection_result, 10
        )

        # 구독: 벨트 상태
        self.create_subscription(
            String, "/conveyor/belt/status", self._on_belt_status, 10
        )

        # 주기적 상태 보고
        self.create_timer(float(interval), self._report_status)

        self.get_logger().info(f"MesReporter 시작 — MES: {self._base_url}")

    def _on_inspection_result(self, msg: String):
        """검사 결과 수신 → MES 서버에 보고."""
        result = msg.data  # "pass" 또는 "fail"
        self._inspection_count += 1
        if result == "pass":
            self._pass_count += 1
        else:
            self._fail_count += 1

        self.get_logger().info(
            f"MES 보고: 검사 #{self._inspection_count} → {result} "
            f"(양품: {self._pass_count}, 불량: {self._fail_count})"
        )

        # TODO: MES API로 검사 결과 POST
        # self._client.post("/api/quality/inspections", json={...})

    def _on_belt_status(self, msg: String):
        """벨트 상태 업데이트."""
        try:
            data = json.loads(msg.data)
            self._last_belt_status = data.get("belt", "unknown")
        except json.JSONDecodeError:
            self._last_belt_status = msg.data

    def _report_status(self):
        """주기적으로 MES 서버에 컨베이어 상태 보고."""
        self.get_logger().debug(
            f"벨트: {self._last_belt_status}, "
            f"검사: {self._inspection_count}건 "
            f"(양품 {self._pass_count} / 불량 {self._fail_count})"
        )
        # TODO: MES API로 상태 PUT
        # self._client.put("/api/production/equipment/conveyor-01", json={...})

    def destroy_node(self):
        self._client.close()
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = MesReporter()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
