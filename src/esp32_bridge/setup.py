from setuptools import find_packages, setup

package_name = "esp32_bridge"

setup(
    name=package_name,
    version="0.1.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
        ("share/" + package_name + "/config", ["config/bridge_params.yaml"]),
    ],
    install_requires=["setuptools", "pyserial"],
    zip_safe=True,
    maintainer="kisoo",
    maintainer_email="kiminbean@gmail.com",
    description="ESP32 시리얼 ↔ ROS2 토픽 브릿지",
    license="MIT",
    tests_require=["pytest"],
    entry_points={
        "console_scripts": [
            "serial_bridge = esp32_bridge.serial_bridge:main",
        ],
    },
)
