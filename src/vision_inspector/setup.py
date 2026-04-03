from setuptools import find_packages, setup

package_name = "vision_inspector"

setup(
    name=package_name,
    version="0.1.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
        ("share/" + package_name + "/config", ["config/inspector_params.yaml"]),
    ],
    install_requires=["setuptools", "opencv-python", "numpy"],
    zip_safe=True,
    maintainer="kisoo",
    maintainer_email="kiminbean@gmail.com",
    description="카메라 기반 주물 양품/불량 검사",
    license="MIT",
    tests_require=["pytest"],
    entry_points={
        "console_scripts": [
            "inspector_node = vision_inspector.inspector_node:main",
        ],
    },
)
