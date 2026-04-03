"""비전 검사 노드 — 카메라로 주물 양품/불량 판정.

ESP32 브릿지에서 /conveyor/inspector/detected 토픽을 받으면
카메라를 캡처하여 검사를 수행하고 결과를 발행한다.
"""

import cv2
import numpy as np
import rclpy
from rclpy.node import Node
from std_msgs.msg import Bool, String


class InspectorNode(Node):
    """카메라 기반 주물 품질 검사 노드."""

    def __init__(self):
        super().__init__("vision_inspector")

        # 파라미터
        self.declare_parameter("camera.device_id", 0)
        self.declare_parameter("camera.use_picamera2", False)
        self.declare_parameter("camera.width", 640)
        self.declare_parameter("camera.height", 480)
        self.declare_parameter("inspection.confidence_threshold", 0.85)
        self.declare_parameter("inspection.save_images", True)
        self.declare_parameter("inspection.save_path", "/home/pi/inspection_images")
        self.declare_parameter("inspection.model_path", "")

        self._device_id = self.get_parameter("camera.device_id").value
        self._use_picam = self.get_parameter("camera.use_picamera2").value
        self._width = self.get_parameter("camera.width").value
        self._height = self.get_parameter("camera.height").value
        self._threshold = self.get_parameter("inspection.confidence_threshold").value
        self._save = self.get_parameter("inspection.save_images").value
        self._save_path = self.get_parameter("inspection.save_path").value

        # 카메라 초기화
        self._cap = None
        self._init_camera()

        # 구독: 검사 구간 도착 신호
        self.create_subscription(
            Bool, "/conveyor/inspector/detected", self._on_inspection_trigger, 10
        )

        # 발행: 검사 결과 → ESP32 브릿지 → 벨트 재시작
        self._result_pub = self.create_publisher(
            String, "/conveyor/inspection/result", 10
        )

        self.get_logger().info(
            f"VisionInspector 시작 — 카메라: {'PiCamera2' if self._use_picam else f'USB({self._device_id})'}, "
            f"해상도: {self._width}x{self._height}"
        )

    def _init_camera(self):
        """카메라 초기화."""
        if self._use_picam:
            # PiCamera2 사용 시 (라즈베리파이 전용)
            try:
                from picamera2 import Picamera2
                self._picam2 = Picamera2()
                config = self._picam2.create_still_configuration(
                    main={"size": (self._width, self._height)}
                )
                self._picam2.configure(config)
                self._picam2.start()
                self.get_logger().info("PiCamera2 초기화 완료")
            except ImportError:
                self.get_logger().error("picamera2 패키지 미설치 — USB 카메라로 폴백")
                self._use_picam = False
                self._init_usb_camera()
        else:
            self._init_usb_camera()

    def _init_usb_camera(self):
        """USB 카메라 초기화 (OpenCV)."""
        self._cap = cv2.VideoCapture(self._device_id)
        if self._cap.isOpened():
            self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, self._width)
            self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self._height)
            self.get_logger().info(f"USB 카메라 {self._device_id} 초기화 완료")
        else:
            self.get_logger().error(f"USB 카메라 {self._device_id} 열기 실패")

    def _capture_frame(self) -> np.ndarray | None:
        """카메라에서 프레임 1장 캡처."""
        if self._use_picam:
            try:
                return self._picam2.capture_array()
            except Exception as e:
                self.get_logger().error(f"PiCamera2 캡처 실패: {e}")
                return None
        elif self._cap and self._cap.isOpened():
            ret, frame = self._cap.read()
            return frame if ret else None
        return None

    def _inspect(self, frame: np.ndarray) -> tuple[str, float]:
        """주물 품질 검사 수행. (result, confidence) 반환.

        TODO: ML 모델 연동 시 이 메서드를 교체.
        현재: 규칙 기반 검사 (밝기/엣지 분석 시뮬레이션).
        """
        # 그레이스케일 변환
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        # 엣지 검출 (캐니)
        edges = cv2.Canny(gray, 50, 150)
        edge_ratio = np.count_nonzero(edges) / edges.size

        # 밝기 균일도
        brightness_std = np.std(gray)

        # 규칙 기반 판정 (시뮬레이션)
        # 엣지 비율이 너무 높으면 균열/결함 가능성
        # 밝기 편차가 크면 표면 결함 가능성
        if edge_ratio > 0.15 or brightness_std > 80:
            confidence = min(0.95, 0.7 + edge_ratio)
            return "fail", confidence
        else:
            confidence = min(0.99, 0.85 + (1.0 - edge_ratio) * 0.1)
            return "pass", confidence

    def _on_inspection_trigger(self, msg: Bool):
        """검사 구간 도착 → 카메라 캡처 → 검사 → 결과 발행."""
        if not msg.data:
            return

        self.get_logger().info("검사 트리거 수신 — 카메라 캡처 시작")

        frame = self._capture_frame()
        if frame is None:
            self.get_logger().error("프레임 캡처 실패 — 기본 'pass' 반환")
            result_msg = String()
            result_msg.data = "pass"
            self._result_pub.publish(result_msg)
            return

        # 검사 수행
        result, confidence = self._inspect(frame)
        self.get_logger().info(f"검사 결과: {result} (신뢰도: {confidence:.2%})")

        # 이미지 저장 (선택)
        if self._save:
            import os
            from datetime import datetime
            os.makedirs(self._save_path, exist_ok=True)
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{ts}_{result}_{confidence:.2f}.jpg"
            cv2.imwrite(os.path.join(self._save_path, filename), frame)

        # 결과 발행
        result_msg = String()
        result_msg.data = result
        self._result_pub.publish(result_msg)

    def destroy_node(self):
        if self._cap:
            self._cap.release()
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = InspectorNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
