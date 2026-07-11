from setuptools import setup

package_name = 'rdk_http_bridge'

setup(
    name=package_name,
    version='1.0.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages',
         ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='user',
    maintainer_email='user@example.com',
    description='RDK HTTP 网桥',
    license='MIT',
    tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            'rdk_http_server = rdk_http_bridge.rdk_http_server:main',
        ],
    },
)
