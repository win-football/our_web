#!/usr/bin/env python
# -*- coding: utf-8 -*-

import rospy
from sensor_msgs.msg import JointState

class ParallelogramSolver:
    def __init__(self):
        rospy.init_node('kinematic_solver_node')
        
        # 1. 订阅带滑块的 GUI 发布的假话题（接收你的控制指令）
        rospy.Subscriber('/gui_joints', JointState, self.callback)
        
        # 2. 发布真实的 joint_states 给 RViz 里的机器人数模
        self.pub = rospy.Publisher('/joint_states', JointState, queue_size=10)
        rospy.loginfo("平行四边形运动学解算节点已启动！")

    def callback(self, msg):
        # 创建一个新的消息对象准备发送
        new_msg = JointState()
        new_msg.header = msg.header
        new_msg.name = list(msg.name)
        positions = list(msg.position)

        # === 核心逻辑：获取主动杆的角度 ===
        try:
            driver_idx = new_msg.name.index('p1l1joint')
            theta_driver = positions[driver_idx]
            
            
            
        except ValueError:
            return  # 如果没找到主动杆，说明数据不对，直接跳过
            
        try:
            
            
            driver_idx2 = new_msg.name.index('p2l1joint')
            theta_driver2 = positions[driver_idx2]
            
        except ValueError:
            return  # 如果没找到主动杆，说明数据不对，直接跳过

        # === 开始进行 Python 运动学解算 ===
        
        # 1. 算从动杆 (joint_follower)：永远等于主动杆角度
        if 'p1l3joint' in new_msg.name:
            idx = new_msg.name.index('p1l3joint')
            positions[idx] = -theta_driver  # Python里的正 1.0

        # 2. 算顶部连杆 (joint_coupler)：永远等于负的主动杆角度 (抵消旋转)
        if 'p1l2joint' in new_msg.name:
            idx = new_msg.name.index('p1l2joint')
            positions[idx] = theta_driver # Python里的负 1.0
            
        
            
        if 'p2l2joint' in new_msg.name:
            idx = new_msg.name.index('p2l2joint')
            positions[idx] = theta_driver-theta_driver2
            
            
        if 'p3l2joint' in new_msg.name:
            idx = new_msg.name.index('p3l2joint')
            positions[idx] = -theta_driver2
            
        if 'p3l1joint' in new_msg.name:
            idx = new_msg.name.index('p3l1joint')
            positions[idx] = theta_driver2
            
        if 'p2l3joint' in new_msg.name:
            idx = new_msg.name.index('p2l3joint')
            positions[idx] = theta_driver2-theta_driver
            

        # 把算好的新角度装回去，打包发布！
        new_msg.position = positions
        self.pub.publish(new_msg)

if __name__ == '__main__':
    try:
        ParallelogramSolver()
        rospy.spin()
    except rospy.ROSInterruptException:
        pass
