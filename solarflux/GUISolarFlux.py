from threading import Thread, Lock
from PySide2.QtCore import QTimer, Signal, QObject
from PySide2.QtWidgets import QApplication, QFileDialog, QMessageBox, QLineEdit, QMainWindow
from PySide2.QtUiTools import QUiLoader
from PySide2.QtGui import QIcon
from pypylon import pylon
import pyqtgraph as pg
import Solarflux.SubSolarFlux as sf
import numpy as np
import math
import cv2
import time
import serial.tools.list_ports
import pandas as pd
import gc  # 垃圾回收




# 自定义信号源对象类型，一定要继承自 QObject
class MySignals(QObject):
    # 定义一种信号，两个参数 类型分别是： QLineEdit 和 字符串
    text_print = Signal(QLineEdit, str)
    warning_print = Signal(str, str)
    # 新增进度信号
    progress_update = Signal(str, int)  # 消息, 进度百分比
    task_finished = Signal(bool, str)  # 成功/失败, 消息


# 采集热流计信号
class HeatValues:
    def __init__(self):
        self.heatfluxtimer = QTimer()
        self.heatfluxtimer.timeout.connect(self.displayHeatValue)
        self.heatvaluespathname = 'D:/'
        self.timeprint = []
        self.timeprintall = []
        self.saveheat = []
        self.showheat = []
        self.saveshowheat = []
        self.sample = 1000
        self.Daqpro = None  # 初始化为None
        self.error_count = 0  # 添加错误计数
        self.max_retry_count = 3  # 最大重试次数
        self.data_lock = Lock()  # 线程安全锁
        self.is_running = False  # 运行状态标志

    def showHeatValue(self):
        try:
            # 获取串口名称并检查是否为空
            com_port = window.ui.serial_port.text().strip().upper()
            if not com_port:
                QMessageBox.warning(window.ui, '错误', '请输入COM端口号')
                return
            
            # 如果用户只输入数字，自动添加COM前缀
            if com_port.isdigit():
                com_port = f"COM{com_port}"
                window.ui.serial_port.setText(com_port)
            
            # 检查是否已有连接，如果有则先关闭
            if self.Daqpro is not None:
                try:
                    self.Daqpro.stop_collection()
                    print("已关闭之前的串口连接")
                except:
                    pass
                self.Daqpro = None
            
            # 获取所有可用的COM端口
            available_ports = list(serial.tools.list_ports.comports())
            available_port_names = [port.device for port in available_ports]
            
            # 检查端口是否存在
            if com_port not in available_port_names:
                ports_info = "\n".join([f"- {port.device} ({port.description})" for port in available_ports])
                error_msg = f"端口 {com_port} 不存在！\n\n可用的COM端口：\n{ports_info}"
                QMessageBox.warning(window.ui, '端口错误', error_msg)
                return
            
            # 尝试初始化串口
            self.Daqpro = sf.DaqPROHexReader(com_port)
            self.Daqpro.modbus_init()  # 这里可能会抛出异常
            
            # 确保instrument已正确初始化
            if self.Daqpro.instrument is None:
                raise Exception('串口初始化失败，instrument为None')
            
            # 测试读取一次数据，确保通信正常
            try:
                test_data = self.Daqpro.get_data()
                print(f"测试读取成功，数据: {test_data}")
            except Exception as test_e:
                raise Exception(f"串口通信测试失败: {str(test_e)}")
                
            # 重置错误计数
            self.error_count = 0
            # 启动定时器
            self.heatfluxtimer.start(1000)
            QMessageBox.information(window.ui, '成功', f'成功连接到 {com_port}，开始采集数据')
            
        except PermissionError as pe:
            # 处理端口被占用的情况
            available_ports = list(serial.tools.list_ports.comports())
            ports_info = "\n".join([f"- {port.device} ({port.description})" for port in available_ports])
            
            error_msg = f"端口 {com_port} 被占用或权限不足！\n\n"
            error_msg += "可能的原因：\n"
            error_msg += "1. 该端口正被其他程序使用（如串口调试工具、其他软件等）\n"
            error_msg += "2. 上次连接未正常关闭\n"
            error_msg += "3. 需要管理员权限\n\n"
            error_msg += "解决方法：\n"
            error_msg += "1. 关闭所有可能占用该端口的程序\n"
            error_msg += "2. 拔掉USB设备，等待5秒后重新插入\n"
            error_msg += "3. 以管理员身份运行本程序\n"
            error_msg += "4. 重启计算机\n\n"
            error_msg += f"可用的COM端口：\n{ports_info}"
            
            QMessageBox.critical(window.ui, '端口被占用', error_msg)
            
            # 清理资源
            if self.Daqpro is not None:
                try:
                    self.Daqpro.stop_collection()
                except:
                    pass
                self.Daqpro = None
            return
            
        except Exception as e:
            # 获取所有可用的COM端口
            available_ports = list(serial.tools.list_ports.comports())
            ports_info = "\n".join([f"- {port.device} ({port.description})" for port in available_ports])
            
            # 显示错误消息和可用端口列表
            error_msg = f"无法连接到 {com_port}\n\n错误信息: {str(e)}\n\n可用的COM端口：\n{ports_info}"
            QMessageBox.warning(window.ui, '连接错误', error_msg)
            
            # 清理资源
            if self.Daqpro is not None:
                try:
                    self.Daqpro.stop_collection()
                except:
                    pass
                self.Daqpro = None
            return

    def displayHeatValue(self):
        try:
            # 检查Daqpro和instrument是否存在且有效
            if self.Daqpro is None:
                QMessageBox.warning(window.ui, '连接错误', '热流计未初始化，请先点击开始按钮')
                self.heatfluxtimer.stop()
                self.is_running = False
                return
            
            if self.Daqpro.instrument is None:
                QMessageBox.warning(window.ui, '连接错误', '串口连接未成功建立，请重新输入正确的COM端口号')
                self.heatfluxtimer.stop()
                self.is_running = False
                return
            
            # 使用线程锁保护数据访问
            with self.data_lock:
                HeatTransFactor = abs(eval(window.ui.HeatTransFactor.text()))
                data = self.Daqpro.get_data()  # 采集串口传来的数据
                heatflux = [HeatTransFactor * data]

                # 保存采集的所有数据 - 完整保存，不丢弃任何数据点
                timenowall = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())
                self.timeprintall.append(timenowall)
                self.saveheat.append(heatflux)
                
                # 显示数据 - 也保存完整数据
                self.showheat.append(heatflux)
                self.saveshowheat.append(heatflux)
                timenow = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())
                self.timeprint.append(timenow)
                
                # 优化图表显示性能：只显示最近的数据点，但不删除原始数据
                # 这样既保证数据完整性，又避免图表渲染过慢
                max_display_points = 2000  # 增加显示点数到2000
                if len(self.showheat) > max_display_points:
                    # 只在图表上显示最近的数据，但self.showheat保持完整
                    display_data = self.showheat[-max_display_points:]
                else:
                    display_data = self.showheat
                
                # 刷新图表
                window.ui.HeatFluxgraphicsView.clear()
                window.ui.HeatFluxgraphicsView.plot(np.array(display_data).flatten())
            
            # 重置错误计数，因为成功采集了数据
            self.error_count = 0
            
        except Exception as e:
            # 捕获所有异常，包括串口读取错误
            self.error_count += 1
            print(f"读取数据错误 ({self.error_count}/{self.max_retry_count}): {str(e)}")
            
            # 保存错误时间点，但不添加数据点
            error_time = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())
            self.timeprint.append(error_time)
            self.timeprintall.append(error_time)
            
            # 尝试重新初始化串口连接
            try:
                # 关闭当前连接
                if self.Daqpro and hasattr(self.Daqpro, 'instrument') and self.Daqpro.instrument:
                    self.Daqpro.stop_collection()
                
                # 重新初始化连接
                com_port = window.ui.serial_port.text()
                self.Daqpro = sf.DaqPROHexReader(com_port)
                self.Daqpro.modbus_init()
                
                print(f"尝试恢复串口连接成功")
                
                # 不停止计时器，继续尝试采集
                # 不显示错误消息框，避免频繁弹窗影响用户体验
                
            except Exception as re:
                print(f"恢复连接失败: {str(re)}")
                
                # 只有在达到最大重试次数后才停止采集
                if self.error_count >= self.max_retry_count:
                    self.heatfluxtimer.stop()
                    QMessageBox.warning(window.ui, '读取错误', 
                                        f'多次尝试恢复连接失败，请检查COM端口连接\n错误信息: {str(re)}\n点击开始采集按钮可继续使用已有数据')
                    # 不清空数据，保持历史数据
                else:
                    # 继续尝试，不停止计时器
                    pass


    def stopshowheat(self):
        """停止热流采集并清理资源"""
        self.is_running = False
        self.heatfluxtimer.stop()
        
        if self.Daqpro is not None:
            try:
                self.Daqpro.stop_collection()
            except Exception as e:
                print(f"停止采集时出错: {str(e)}")
            finally:
                self.Daqpro = None
        
        # 触发垃圾回收
        gc.collect()

    def saveHeatValue(self):
        """保存热流值到Excel，使用线程避免阻塞UI
        注意：保存的是完整的数据，不会丢失任何采集点
        """
        try:
            self.heatvaluespathname = window.getfilesavePathName(
                name="输入要保存热流值文件名称", 
                startRoute=self.heatvaluespathname, 
                filetype="文件类型 (*.xlsx *.xls)")
            
            if not self.heatvaluespathname:
                return
            
            # 显示数据点数量信息
            with self.data_lock:
                total_points = len(self.saveheat)
                display_points = len(self.saveshowheat)
            
            print(f"准备保存数据: 显示数据点={display_points}, 全部数据点={total_points}")
            
            # 使用线程保存，避免阻塞UI
            def save_thread():
                try:
                    with self.data_lock:
                        # 保存完整的数据，确保数据完整性
                        heatvalues = {
                            'time': self.timeprint.copy(), 
                            'HeatFluxValues': np.array(self.saveshowheat).flatten()
                        }
                        allheatvalues = {
                            'time': self.timeprintall.copy(), 
                            'HeatFluxValues': np.array(self.saveheat).flatten()
                        }
                    
                    print(f"开始保存Excel文件，数据点数: {len(allheatvalues['time'])}")
                    
                    sf.saveTwosheettoExcel(heatvalues, allheatvalues, 
                                          self.heatvaluespathname, 
                                          'heatfluxvalues', 'allheatfluxvalues')
                    
                    window.ms.warning_print.emit('成功', 
                        f'热流值已保存到:\n{self.heatvaluespathname}\n\n' +
                        f'显示数据点: {len(heatvalues["time"])}\n' +
                        f'全部数据点: {len(allheatvalues["time"])}')
                except Exception as e:
                    window.ms.warning_print.emit('保存失败', f'保存热流值时出错: {str(e)}')
            
            thread = Thread(target=save_thread)
            thread.daemon = True
            thread.start()
            
        except Exception as e:
            QMessageBox.warning(window.ui, '错误', f'保存热流值时出错: {str(e)}')

    def clearshowheat(self):
        """清除热流数据 - 会清除所有采集的数据"""
        # 显示当前数据点数量
        with self.data_lock:
            total_points = len(self.saveheat)
        
        choice = QMessageBox.question(
            window.ui,
            '确认清除数据',
            f'当前共有 {total_points} 个数据点\n\n确定要清除所有数据吗？\n（此操作不可恢复）')
        
        if choice == QMessageBox.Yes:
            with self.data_lock:
                # 清除所有数据
                self.saveheat = []
                self.saveshowheat = []
                self.timeprint = []
                self.timeprintall = []
                self.showheat = []
            window.ui.HeatFluxgraphicsView.clear()
            print(f"已清除 {total_points} 个数据点")
            # 触发垃圾回收
            gc.collect()


# camera
class Camera:
    def __init__(self):
        self.captimer = QTimer()
        self.captimer.timeout.connect(self.display_video_stream)
        self.flag = False
        self.M = []
        self.showframe = [[]]
        self.filepathname = 'C:/'  # 初始化相机图片保存路径
        # 8位相机置0,
        # 12位相机填充为16位，低4位填充0，置4
        self.movebit = 4
        self.camera = None  # 相机对象
        self.is_camera_running = False  # 相机运行状态

    # 正常按钮
    def chooseNormalCapButton(self):
        self.flag = False

    # 矫正按钮
    def chooseFixCapButton(self):
        self.flag = True

    # 初始化相机参数
    def setCap(self):
        self.camera = sf.BaslaeCamera()
        self.camera.setCamera()

    def imageHoverEvent(self, event):
        """Show the position, pixel, and value under the mouse cursor.
        """
        if event.isExit():
            window.p1.setTitle("")
            return
        pos = event.pos()
        i, j = pos.y(), pos.x()
        img = sf.rotate_bound(self.showframe, angle=-90)
        i = int(np.clip(i, 0, img.shape[0] - 1))
        j = int(np.clip(j, 0, img.shape[1] - 1))
        img = cv2.flip(img, 1)
        val = img[i, j]
        # ppos = self.img.mapToParent(pos)
        # x, y = ppos.x(), ppos.y()
        grayMax = np.max(img)
        window.p1.setTitle("pixel:({:.0f},{:.0f}), value: {:.0f}, maxvalue: {:.0f}".format(j, i, val, grayMax))

    # View 显示相机图像
    def ShowCapView(self):
        # self.setCap()
        # self.captimer.start(25)
        try:
            self.setCap()
            # 简单检查相机是否成功初始化
            if hasattr(self.camera, 'camera') and self.camera.camera is not None:

                    # 获取相机模型信息作为连接测试
                    self.camera.camera.GetDeviceInfo()
                    # 连接成功，启动计时器
                    self.captimer.start(25)
            else:
                # 相机对象不存在，显示错误
                QMessageBox.warning(window.ui, '警告', '未检测到相机设备连接！')
        except:
            # 捕获所有初始化错误
            QMessageBox.warning(window.ui, '警告', '未检测到相机设备连接！')

    def display_video_stream(self):
        # USB相机
        # ret, frame = self.camera.camera.read()
        # frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
        # if ret:

        # Basler
        # 加曝光时间
        EXPvalue = abs(window.ui.exposeTime.value())
        self.camera.camera.ExposureTimeRaw.SetValue(EXPvalue)
        grabResult = self.camera.camera.RetrieveResult(5000, pylon.TimeoutHandling_ThrowException)
        image = self.camera.converter.Convert(grabResult)
        frame = image.GetArray() >> self.movebit
        if grabResult.GrabSucceeded():

            if self.flag:  # 进行相机矫正
                xLeftTop = abs(window.ui.xLeftTop.value())
                yLeftTop = abs(window.ui.yLeftTop.value())
                xRightTop = abs(window.ui.xRightTop.value())
                yRightTop = abs(window.ui.yRightTop.value())
                xLeftBottom = abs(window.ui.xLeftBottom.value())
                yLeftBottom = abs(window.ui.yLeftBottom.value())
                xRightBottom = abs(window.ui.xRightBottom.value())
                yRightBottom = abs(window.ui.yRightBottom.value())
                self.M = sf.getTransM(xLeftTop, yLeftTop, xRightTop, yRightTop, xLeftBottom, yLeftBottom, xRightBottom,
                                      yRightBottom, outWidth=window.outWidth, outLength=window.outLength)
                frame = cv2.warpPerspective(frame, self.M, (window.outLength, window.outWidth))
            # frame = cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY)
            self.showframe = sf.rotate_bound(cv2.flip(frame, 1), angle=90)

            #  # 保留灰度最大值
            # grayMax = np.max(self.showframe)
            # self.ms.text_print.emit(self.ui.grayMax, '{:.0f}'.format(grayMax))
            # def getCapGrayPara(OneImagePathName, Width, Length):
            #     full_point_sum, gray_max = sf.getGrayImagePara(OneImagePathName, Width, Length)
            #     self.ms.text_print.emit(self.ui.poly0, '{:.0f}'.format(full_point_sum))
            #     self.ms.text_print.emit(self.ui.poly1, '{:.0f}'.format(gray_max))
            # thread = Thread(target=getCapGrayPara, args=(frame, frame.shape[0], frame.shape[1]))
            # thread.start()

            # image = QImage(frame, frame.shape[1], frame.shape[0],
            #                frame.strides[0], QImage.Format_Grayscale8)
            #
            # # self.ui.CapgraphicsView.scene.setSceneRect(0, 0, 600, 600)
            # self.ui.CapgraphicsView.scene.addPixmap(QPixmap.fromImage(image))
            # self.ui.CapgraphicsView.setScene(self.ui.CapgraphicsView.scene)

            window.img.setImage(self.showframe)
            # Monkey-patch the image to use our custom hover function.
            # This is generally discouraged (you should subclass ImageItem instead),
            # but it works for a very simple use like this.
            window.img.hoverEvent = self.imageHoverEvent
        grabResult.Release()

    # def getmousePara(self):
    # self.ms.text_print.emit(self.ui.mouseXY, '({:.0f},{:.0f})'.format(mouseX, mouseY))
    # self.ms.text_print.emit(self.ui.mouseValue, '{:.0f}'.format(mouseValue))

    # 保存多张相机图片
    def saveMultiCapImage(self):
        self.filepathname = window.getfilesavePathName(name="输入要保存图片的名称", startRoute=self.filepathname)
        nImage = abs(window.ui.nImage.value())
        self.camera.saveMultiCameraImage(self.filepathname, self.M, flag=self.flag, outWidth=window.outWidth,
                                         outLength=window.outLength, nImage=nImage)

    # 释放相机
    def capRelease(self):
        """安全释放相机资源"""
        self.is_camera_running = False
        self.captimer.stop()
        
        if self.camera is not None:
            try:
                self.camera.CameraRelease()
            except Exception as e:
                print(f"释放相机时出错: {str(e)}")
            finally:
                self.camera = None
        
        # 清理图像数据
        self.showframe = [[]]
        gc.collect()

# class GraphicsView(QGraphicsView):
#     def mousePressEvent(self, event):
#         p = event.pos()  # relative to widget
#         gp = self.mapToGlobal(p)  # relative to screen
#         rw = self.window().mapFromGlobal(gp)  # relative to window
#
#         print("position relative to window: ", rw)


import sys
import os

# 添加查找UI文件的辅助函数
def find_ui_file(filename):
    # 首先尝试当前目录
    if os.path.exists(filename):
        return filename
    
    # 尝试在PyInstaller临时目录中查找
    if hasattr(sys, '_MEIPASS'):
        meipass_path = os.path.join(sys._MEIPASS, filename)
        if os.path.exists(meipass_path):
            return meipass_path
    
    # 尝试在可执行文件所在目录
    if getattr(sys, 'frozen', False):
        exe_dir = os.path.dirname(sys.executable)
        exe_dir_path = os.path.join(exe_dir, filename)
        if os.path.exists(exe_dir_path):
            return exe_dir_path
    
    # 尝试向上两级目录查找（针对原始开发环境）
    parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    parent_dir_path = os.path.join(parent_dir, filename)
    if os.path.exists(parent_dir_path):
        return parent_dir_path
    
    # 如果都找不到，返回原始文件名，让加载器尝试
    return filename

# ... 其他代码保持不变 ...

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        # 从文件中加载UI定义
        # 从 UI 定义中动态 创建一个相应的窗口对象
        # 注意：里面的控件对象也成为窗口对象的属性了
        # 比如 self.ui.button , self.ui.textEdit
        loader = QUiLoader()
        # pyside2 一定要 使用registerCustomWidget
        # 来注册 ui文件中的第三方控件，这样加载的时候
        # loader才知道第三方控件对应的类，才能实例化对象
        loader.registerCustomWidget(pg.GraphicsLayoutWidget)
        loader.registerCustomWidget(pg.PlotWidget)
        
        # 使用增强的路径查找函数加载UI文件
        ui_file_path = find_ui_file('SolarFluxGUI_z.ui')
        self.ui = loader.load(ui_file_path)
        
        # 通过控件名称 ，找到Qt designer设计的 控件
        # A plot area (ViewBox + axes) for displaying the image
        self.p1 = self.ui.CapgraphicsView.addPlot(title="")
        # Item for displaying image data
        self.img = pg.ImageItem()
        self.p1.addItem(self.img)
        self.img.getViewBox().invertY(True)  # 翻转Y轴
        # self.ui.CapgraphicsView.scene = QGraphicsScene(self)  # 相机场景
        # heatvalues

        self.heatvalues = HeatValues()
        self.ui.showHeatValuepushButton.clicked.connect(self.heatvalues.showHeatValue)
        self.ui.saveHeatValuepushButton.clicked.connect(self.heatvalues.saveHeatValue)
        self.ui.stopHeatValuepushButton.clicked.connect(self.heatvalues.stopshowheat)
        self.ui.clearHeatValuepushButton.clicked.connect(self.heatvalues.clearshowheat)
        # camera
        self.cam = Camera()
        self.ui.normalradioButton.clicked.connect(self.cam.chooseNormalCapButton)
        self.ui.fixradioButton.clicked.connect(self.cam.chooseFixCapButton)
        self.ui.CappushButton.clicked.connect(self.cam.ShowCapView)
        self.ui.saveMultiCappushButton.clicked.connect(self.cam.saveMultiCapImage)
        self.ui.EXITCappushButton.clicked.connect(self.cam.capRelease)

        # self.poly = []  # 初始化拟合值
        # self.fluxSum, self.flux_mean = [], []  # 初始化所有热流值和热流面均值
        # self.flux_power = 0  # 初始化热流功率
        self.poly = np.array([])  # 初始化拟合值
        self.fluxSum, self.flux_mean = np.array([]), np.array([])  # 初始化所有热流值和热流面均值
        self.flux_power = 0  # 初始化热流功率

        self.biaodingImagePathName = 'C:/'  # 初始化标定图片路径
        self.darkImage_PathName = 'C:/'
        self.envirImagePathName = 'C:/'
        self.FixImagePathName = 'C:/'  # 初始化固定图片保存路径
        self.multiImgPathNames = 'C:/'  # 初始化多张图片保存路径
        self.grayfilePathName = 'C:/'  # 初始化灰度值文件路径
        self.oneImagePathName = 'C:/'  # 初始化一张图片路径
        self.fluxExcelpathName = 'C:/'  # 初始化保存热流值文件路径
        self.fluxcutpathLName = 'C:/'  # 初始化拟合热流值文件路径

        self.ui.InitializeButton.clicked.connect(self.InitializeSystemPara)
        self.ui.showImgpushButton.clicked.connect(self.ShowBiaodingImg)
        self.ui.correctpushButton.clicked.connect(self.correctImg)

        self.ui.mergepushButton.clicked.connect(self.mergetwoImg)

        self.ui.mergemultiImgpushButton.clicked.connect(self.mergemultiImg)

        self.ui.darkenvirpushButton.clicked.connect(self.choosedarkenvir)
        self.ui.savegrayvaluespushButton.clicked.connect(self.savegrayvalues)
        self.ui.fixpushButton.clicked.connect(self.fixImg)
        self.ui.saveOneFluxpushButton.clicked.connect(self.saveOneFlux)

        self.ui.calAllFluxpushButton.clicked.connect(self.calAllFlux)
        self.ui.calCutFluxpushButton.clicked.connect(self.calCircleCutFlux)
        self.ui.plot1DpushButton.clicked.connect(self.plot1D)
        self.ui.plot2DpushButton.clicked.connect(self.plot2D)
        self.ui.plot3DpushButton.clicked.connect(self.plot3D)
        self.ui.GaussianpushButton.clicked.connect(self.plotGaussian)
        self.ui.MultifitDpushButton.clicked.connect(self.plotMultifit)

        self.ui.tpushButton.clicked.connect(self.calRectCutFlux)


        # 初始化转换后图片尺寸默认1000*1000
        self.outLength = abs(self.ui.OutLengthBox.value())
        self.outWidth = abs(self.ui.OutWidthBox.value())

        try:
            self.lenghBiaoding = abs(eval(self.ui.lenghBiaoding.text()))
            self.f, self.real_l, self.real_w, self.flux_x, self.flux_y = sf.sysPara(
                self.lenghBiaoding, outWidth=self.outWidth, outLength=self.outLength)
        except NameError:
            QMessageBox.warning(self.ui, '输入类型错误', '请在标定距离处输入数字')
        try:
            self.flux_d = abs(eval(self.ui.flux_d.text()))
            # 转换为m 能流计实际直径转换为图片灰度像素长度
            flux_gray_d = np.float32(self.flux_d) / (1000 * self.f)
            self.flux_gray_r = flux_gray_d // 2  # 能流计灰度像素半径
        except NameError:
            QMessageBox.warning(self.ui, '输入类型错误', '请在热流计直径处输入数字')

        # 实例化
        self.ms = MySignals()
        # 自定义信号的处理函数
        self.ms.text_print.connect(self.printToGui)
        self.ms.warning_print.connect(self.warningToGui)

    #初始化系统参数
    def InitializeSystemPara(self):
        # 初始化转换后图片尺寸默认1000*1000
        self.outLength = abs(self.ui.OutLengthBox.value())
        self.outWidth = abs(self.ui.OutWidthBox.value())
        try:
            self.lenghBiaoding = abs(eval(self.ui.lenghBiaoding.text()))
            self.f, self.real_l, self.real_w, self.flux_x, self.flux_y = sf.sysPara(
                self.lenghBiaoding, outWidth=self.outWidth, outLength=self.outLength)
        except NameError:
            QMessageBox.warning(self.ui, '输入类型错误', '请在标定距离处输入数字')
        try:
            self.flux_d = abs(eval(self.ui.flux_d.text()))
            # 转换为m 能流计实际直径转换为图片灰度像素长度
            flux_gray_d = np.float32(self.flux_d) / (1000 * self.f)
            self.flux_gray_r = flux_gray_d // 2  # 能流计灰度像素半径
        except NameError:
            QMessageBox.warning(self.ui, '输入类型错误', '请在热流计直径处输入数字')


    def printToGui(self, fb, text):
        fb.setText(str(text))

    def warningToGui(self, title, message):
        QMessageBox.warning(self.ui, title, message)

    def getfilePath(self, name="选择文件路径"):
        filePath = QFileDialog.getExistingDirectory(self.ui, name)
        # 解析路径中的环境变量
        if filePath:
            filePath = os.path.expandvars(filePath)
        return filePath

    def getfilePathName(self, name="选择要上传的一张图片",
                        startRoute=r"C:/", filetype="文件类型 (*.png *.jpg *.bmp)"):
        # 解析路径中的环境变量
        if startRoute:
            startRoute = os.path.expandvars(startRoute)
        
        filePathName, _ = QFileDialog.getOpenFileName(
            self.ui,  # 父窗口对象
            name,  # 标题
            startRoute,  # 起始目录
            filetype  # 选择类型过滤项，过滤内容在括号中
        )
        
        # 解析返回的文件路径中的环境变量
        if filePathName:
            filePathName = os.path.expandvars(filePathName)
        
        return filePathName

    def getfilePathNames(self, name="选择要上传的一张图片",
                         startRoute=r"C:/", filetype="文件类型 (*.png *.jpg *.bmp)"):
        # 解析路径中的环境变量
        if startRoute:
            startRoute = os.path.expandvars(startRoute)
        
        filePathNames, _ = QFileDialog.getOpenFileNames(
            self.ui,  # 父窗口对象
            name,  # 标题
            startRoute,  # 起始目录
            filetype  # 选择类型过滤项，过滤内容在括号中
        )
        
        # 解析返回的文件路径列表中的环境变量
        if filePathNames:
            filePathNames = [os.path.expandvars(path) for path in filePathNames]
        
        return filePathNames

    def getfilesavePathName(self, name="选择要保存的图片路径名称",
                            startRoute=r"C:/", filetype="文件类型 (*.png *.jpg *.bmp)"):
        # 解析路径中的环境变量
        if startRoute:
            startRoute = os.path.expandvars(startRoute)
        
        filePathName, _ = QFileDialog.getSaveFileName(
            self.ui,  # 父窗口对象
            name,  # 标题
            startRoute,  # 起始目录
            filetype  # 选择类型过滤项，过滤内容在括号中
        )
        
        # 解析返回的文件路径中的环境变量
        if filePathName:
            filePathName = os.path.expandvars(filePathName)
        
        return filePathName

    # 矫正图片
    def ShowBiaodingImg(self):
        self.biaodingImagePathName = self.getfilePathName(name='选择标定图片', startRoute=self.biaodingImagePathName)
        sf.ReadImageShow(self.biaodingImagePathName, name='标定图片')

    def correctImg(self):
        try:
            ImageOriPath = self.getfilePath(name='选择待矫正图片路径')
            # 检查选择的路径是否为空
            if not ImageOriPath:
                QMessageBox.information(self.ui, '提示', '未选择待矫正图片路径')
                return
            
            ImageNewPath = self.getfilePath(name='选择矫正后图片路径')
            # 检查选择的路径是否为空
            if not ImageNewPath:
                QMessageBox.information(self.ui, '提示', '未选择矫正后图片路径')
                return
            
            # 检查两个路径是否相同
            if ImageOriPath == ImageNewPath:
                QMessageBox.warning(self.ui, '警告', '源路径和目标路径不能相同，可能会覆盖源文件')
                return
            
            # 获取四个角点坐标
            xLeftTop = abs(self.ui.xLeftTop.value())
            yLeftTop = abs(self.ui.yLeftTop.value())
            xRightTop = abs(self.ui.xRightTop.value())
            yRightTop = abs(self.ui.yRightTop.value())
            xLeftBottom = abs(self.ui.xLeftBottom.value())
            yLeftBottom = abs(self.ui.yLeftBottom.value())
            xRightBottom = abs(self.ui.xRightBottom.value())
            yRightBottom = abs(self.ui.yRightBottom.value())
            
            # 检查坐标是否有效
            if xLeftTop == xRightTop or yLeftTop == yLeftBottom:
                QMessageBox.warning(self.ui, '警告', '请输入有效的四个角点坐标')
                return
            
            # 计算透视变换矩阵
            M = sf.getTransM(xLeftTop, yLeftTop, xRightTop, yRightTop, xLeftBottom, yLeftBottom, xRightBottom, yRightBottom,
                             outWidth=self.outWidth, outLength=self.outLength)
            
            # 执行图片矫正
            sf.transImageSave(ImageOriPath, ImageNewPath, M, outWidth=self.outWidth, outLength=self.outLength)
            
            # 显示成功消息
            QMessageBox.information(self.ui, '成功', f'图片矫正完成！\n\n源路径: {ImageOriPath}\n目标路径: {ImageNewPath}')
            
        except Exception as e:
            # 显示错误消息
            QMessageBox.warning(self.ui, '错误', f'图片矫正过程中发生错误:\n{str(e)}')

    # 合并两张图片
    def mergetwoImg(self):
        try:
            move_LR_d = abs(eval(self.ui.move_LR_d.text()))
            move_gray_LR_d = move_LR_d / (1000 * self.f)  # 转换为m 移动实际距离转换为图片灰度像素长度
            move_gray_LR_r = move_gray_LR_d // 2  # 移动灰度像素半径

            move_UD_d = abs(eval(self.ui.move_UD_d.text()))
            move_gray_UD_d = move_UD_d / (1000 * self.f)  # 转换为m 移动实际距离转换为图片灰度像素长度
            move_gray_UD_r = move_gray_UD_d // 2  # 移动灰度像素半径

            self.FixImagePathName = self.getfilePathName(name='选择移动前图片', startRoute=self.FixImagePathName)
            MoveImagePathName = self.getfilePathName(name='选择移动后图片', startRoute=self.FixImagePathName)
            self.oneImagePathName = self.getfilesavePathName(name="保存合成的图片", startRoute=MoveImagePathName)
            sf.mergetwoImage(self.FixImagePathName, MoveImagePathName, self.oneImagePathName,
                             self.flux_x, self.flux_y, move_gray_LR_r, move_gray_UD_r, outWidth=self.outWidth,
                             outLength=self.outLength)
        except NameError:
            QMessageBox.warning(self.ui, '输入类型错误', '请在移动距离处输入数字')
        except FileNotFoundError:
            QMessageBox.warning(self.ui, '路径错误', '请选择要合并的图片')

    def mergemultiImg(self):
        try:
            # 检查self.multiImgPathNames是否存在且不为空
            start_route = None
            if hasattr(self, 'multiImgPathNames') and self.multiImgPathNames:
                start_route = self.multiImgPathNames[0]
            
            # 获取用户选择的文件列表
            self.multiImgPathNames = self.getfilePathNames(
                name="选择要合成的多张图片", startRoute=start_route)
            
            # 检查是否选择了图片
            if not self.multiImgPathNames:
                QMessageBox.warning(self.ui, '提示', '未选择任何图片文件')
                return
            
            # 保存合成图片的路径
            self.oneImagePathName = self.getfilesavePathName(
                name="保存合成的图片", startRoute=self.multiImgPathNames[0])
            
            # 检查是否指定了保存路径
            if not self.oneImagePathName:
                QMessageBox.warning(self.ui, '提示', '未指定保存路径')
                return
            
            # 执行图片合并
            sf.mergemultiImage(self.multiImgPathNames, self.oneImagePathName, outWidth=self.outWidth,
                               outLength=self.outLength)
        except FileNotFoundError:
            QMessageBox.warning(self.ui, '路径错误', '请选择有效的图片文件')
        except Exception as e:
            QMessageBox.warning(self.ui, '错误', f'合并图片时发生错误: {str(e)}')

    def choosedarkenvir(self):
        try:
            # 确保self.darkImagePathName已经初始化，避免首次调用时的AttributeError
            start_route = getattr(self, 'darkImagePathName', None)
            self.darkImagePathName = self.getfilePathName(
                name="选择矫正后暗电流图片", startRoute=start_route)
            
            # 检查用户是否选择了文件
            if not self.darkImagePathName or not os.path.exists(self.darkImagePathName):
                QMessageBox.warning(self.ui, '文件错误', '请选择有效的暗电流图片')
                return
                
            self.envirImagePathName = self.getfilePathName(
                name="选择矫正后环境光图片", startRoute=self.darkImagePathName)
            
            # 检查用户是否选择了文件
            if not self.envirImagePathName or not os.path.exists(self.envirImagePathName):
                QMessageBox.warning(self.ui, '文件错误', '请选择有效的环境光图片')
                # 重置darkImagePathName，确保两个文件都有效
                if hasattr(self, 'darkImagePathName'):
                    self.darkImagePathName = None
                return
        except Exception as e:
            QMessageBox.warning(self.ui, '选择错误', f'选择修正图片时出现错误: {str(e)}')

    def savegrayvalues(self):
        global fixImgPath, darkImg
        try:
            fixImgPath = self.getfilePath(name='选取要拟合的图片文件夹')
            self.grayfilePathName = self.getfilesavePathName(
                name='保存拟合的灰度值', startRoute=fixImgPath, filetype="文件类型 (*.xlsx *.xls)")
        except:
            QMessageBox.warning(self.ui, '路径错误', '请选择正确的路径')
        try:
            darkImg = sf.ReadImage(self.darkImagePathName)
        except:
            QMessageBox.warning(self.ui, '步骤错误', '请先选择修正图片')
        try:
            gray_value = sf.getGrayValue(fixImgPath, self.flux_x, self.flux_y, self.flux_gray_r, darkImg)
            gray_value = {'grayvalues': gray_value}
            sf.savetoExcel(gray_value, self.grayfilePathName, 'grayvalues')
        except:
            pass

    # 拟合保存热流值
    def fixImg(self):
        try:
            self.grayfilePathName = self.getfilePathName(
                name='选取拟合的灰度值文件', startRoute=self.grayfilePathName, filetype="文件类型 (*.xlsx *.xls)")
            if not self.grayfilePathName or not os.path.exists(self.grayfilePathName):
                QMessageBox.warning(self.ui, '文件错误', '请选择有效的灰度值文件!')
                return
                
            fluxfilePathName = self.getfilePathName(
                name='选取测量的热流值文件', startRoute=self.grayfilePathName, filetype="文件类型 (*.xlsx *.xls)")
            if not fluxfilePathName or not os.path.exists(fluxfilePathName):
                QMessageBox.warning(self.ui, '文件错误', '请选择有效的热流值文件!')
                return
                
            # 添加日志显示，提示开始拟合
            print("开始进行灰度值与热流值拟合...")
            
            # 调用getPoly函数进行拟合
            self.poly, MSE, R2score = sf.getPoly(self.grayfilePathName, fluxfilePathName)
            
            # 检查拟合结果是否合理
            if self.poly[0] < 0:
                QMessageBox.warning(self.ui, '拟合警告', '拟合结果斜率为负值，可能数据存在异常，请检查数据!')
            
            # 更新UI显示
            self.ui.poly0.setText('{:.2f}'.format(self.poly[0]))
            self.ui.poly1.setText('{:.2f}'.format(self.poly[1]))
            
            # 显示拟合成功信息
            QMessageBox.information(self.ui, '拟合成功', f'拟合完成!\n均方误差(MSE): {MSE}\nR²评分: {R2score}')
            
        except ValueError as ve:
            # 处理数值相关错误
            error_msg = f'数据格式错误: {str(ve)}\n请检查Excel文件中的数据格式是否正确，是否包含非数值数据。'
            QMessageBox.critical(self.ui, '拟合错误', error_msg)
            print(f"拟合过程中出现数值错误: {str(ve)}")
            
        except IndexError as ie:
            # 处理数据长度不匹配错误
            error_msg = f'数据长度不匹配: {str(ie)}\n请确保灰度值和热流值的数据点数相同。'
            QMessageBox.critical(self.ui, '拟合错误', error_msg)
            print(f"拟合过程中出现索引错误: {str(ie)}")
            
        except Exception as e:
            # 处理其他未预期的错误
            error_msg = f'拟合过程中出现错误: {str(e)}\n请检查文件格式和数据完整性。'
            QMessageBox.critical(self.ui, '拟合错误', error_msg)
            print(f"拟合过程中出现未预期错误: {str(e)}")

    def saveOneFlux(self):
        """计算并保存单张图片的热流值，使用线程避免阻塞UI"""
        global envirImg
        try:
            # 检查环境图片是否已选择
            if not hasattr(self, 'envirImagePathName') or not self.envirImagePathName or self.envirImagePathName == 'C:/':
                QMessageBox.warning(self.ui, '步骤错误', '请先选择修正图片')
                return
                
            # 检查环境图像路径是否有效
            if not os.path.exists(self.envirImagePathName):
                QMessageBox.warning(self.ui, '文件错误', f'环境图像文件不存在: {self.envirImagePathName}')
                return
                
            # 读取环境图像并检查是否成功
            envirImg = sf.ReadImage(self.envirImagePathName)
            if envirImg is None:
                QMessageBox.warning(self.ui, '读取错误', f'无法读取环境图像文件: {self.envirImagePathName}')
                return
                
            # 检查拟合参数是否已计算
            if not hasattr(self, 'poly') or self.poly is None or len(self.poly) == 0:
                QMessageBox.warning(self.ui, '步骤错误', '请先进行拟合操作')
                return
                
            self.oneImagePathName = self.getfilePathName(
                name='选择一张要计算的图片', startRoute=self.oneImagePathName)
            if not self.oneImagePathName or not os.path.exists(self.oneImagePathName):
                QMessageBox.warning(self.ui, '文件错误', '请选择有效的图片文件')
                return
                
            # 读取目标图像并检查是否成功
            targetImg = sf.ReadImage(self.oneImagePathName)
            if targetImg is None:
                QMessageBox.warning(self.ui, '读取错误', f'无法读取目标图像文件: {self.oneImagePathName}')
                return
                
            # 检查图像尺寸是否匹配
            if targetImg.shape != envirImg.shape:
                QMessageBox.warning(self.ui, '尺寸错误', 
                                    f'图像尺寸不匹配: 目标图像{targetImg.shape}，环境图像{envirImg.shape}')
                return
                
            self.fluxExcelpathName = self.getfilesavePathName(
                name='保存热流值文件', startRoute=self.oneImagePathName, filetype="文件类型 (*.xlsx *.xls)")
                
            if not self.fluxExcelpathName:
                QMessageBox.warning(self.ui, '保存取消', '未选择热流值保存路径')
                return
            
            # 显示进度提示
            QMessageBox.information(self.ui, '处理中', '正在计算热流值，请稍候...')
                
            # 定义线程函数来执行耗时操作
            def export_excel_thread():
                error_msg = None
                try:
                    # 计算热流值
                    print(f"开始计算热流值...")
                    fluxOne = sf.getOneFlux(self.oneImagePathName, envirImg, self.poly)
                    
                    if fluxOne is None or fluxOne.size == 0:
                        raise ValueError("计算得到的热流值为空")
                    
                    print(f"热流值计算完成，形状: {fluxOne.shape}")
                    
                    # 保存到Excel
                    print(f"保存热流值到: {self.fluxExcelpathName}")
                    sf.savetoExcel({'flux2D': fluxOne}, self.fluxExcelpathName, 'flux2D')
                    
                    # 使用信号在主线程显示成功消息
                    self.ms.warning_print.emit('成功', f'热流值已成功保存到:\n{self.fluxExcelpathName}')
                    
                    # 触发垃圾回收
                    gc.collect()
                    
                except Exception as inner_e:
                    if 'shape' in str(inner_e).lower() or 'NoneType' in str(inner_e):
                        error_msg = f'计算热流值时出现图像尺寸错误:\n{str(inner_e)}'
                    else:
                        error_msg = f'计算热流值时出错:\n{str(inner_e)}'
                    # 使用信号在主线程显示错误消息
                    self.ms.warning_print.emit('计算错误', error_msg)
                    print(f"错误详情: {error_msg}")
            
            # 创建并启动线程
            thread = Thread(target=export_excel_thread)
            thread.daemon = True  # 设置为守护线程，程序关闭时自动终止
            thread.start()
            
        except PermissionError as e:
            if 'Permission denied' in str(e) and 'C:/' in str(e):
                QMessageBox.warning(self.ui, '权限错误', '无法直接访问C盘根目录，请选择具体文件路径')
            else:
                QMessageBox.warning(self.ui, '权限错误', f'访问文件时权限不足: {str(e)}')
        except FileNotFoundError as e:
            QMessageBox.warning(self.ui, '文件错误', f'找不到指定文件: {str(e)}')
        except Exception as e:
            if '步骤错误' in str(e):
                QMessageBox.warning(self.ui, '步骤错误', str(e))
            elif '尺寸' in str(e).lower() or 'shape' in str(e).lower() or 'NoneType' in str(e):
                QMessageBox.warning(self.ui, '尺寸错误', f'图像尺寸不匹配或无效: {str(e)}')
            elif '无法读取图像文件' in str(e):
                QMessageBox.warning(self.ui, '读取错误', f'{str(e)}')
            elif '环境图像无效' in str(e):
                QMessageBox.warning(self.ui, '环境图像错误', f'{str(e)}')
            else:
                print(f'计算单张图片热流值时出错: {str(e)}')
                QMessageBox.warning(self.ui, '计算错误', f'计算单张图片热流值时出错: {str(e)}')

    # 计算热流参数
    def calAllFlux(self):
        """计算所有热流参数，使用线程避免阻塞UI"""
        allfluxExcelpath = self.getfilePathNames(
            name='选取要计算的热流值文件', startRoute=self.fluxExcelpathName, filetype="文件类型 (*.xlsx *.xls)")
        
        if not allfluxExcelpath or len(allfluxExcelpath) == 0:
            QMessageBox.warning(self.ui, '提示', '未选择任何文件')
            return
        
        # 显示进度提示
        QMessageBox.information(self.ui, '处理中', f'正在计算 {len(allfluxExcelpath)} 个文件的热流参数，请稍候...')

        def calAllFluxthread():
            try:
                # 获取最新的outWidth和outLength值
                current_outWidth = abs(self.ui.OutWidthBox.value())
                current_outLength = abs(self.ui.OutLengthBox.value())
                
                # 更新实例变量
                self.outWidth = current_outWidth
                self.outLength = current_outLength

                print(f"开始计算热流参数，图像尺寸: ({self.outWidth}, {self.outLength})")
                
                self.fluxSum, self.flux_mean = sf.getAllflux(allfluxExcelpath, outWidth=self.outWidth,
                                                             outLength=self.outLength)
                
                if self.fluxSum is None or self.fluxSum.size == 0:
                    raise ValueError("计算得到的热流总和为空")
                
                print(f"热流总和计算完成，形状: {self.fluxSum.shape}")
                
                self.flux_power, flux_ave, flux_max, x_peak, y_peak = sf.calFluxPara(
                    self.fluxSum, self.f, outWidth=self.outWidth, outLength=self.outLength)
                
                print(f"热流参数计算完成: 功率={self.flux_power:.2f}kW, 平均={flux_ave:.2f}kW/m², 最大={flux_max:.2f}kW/m²")
                
            except ValueError as e:
                # 尝试获取Excel数据长度信息
                excel_info = ""
                try:
                    for file_path in allfluxExcelpath:
                        if os.path.exists(file_path):
                            df = pd.read_excel(file_path)
                            excel_shape = df.shape
                            excel_info += f"文件: {os.path.basename(file_path)}\n"
                            excel_info += f"数据形状: ({excel_shape[0]}, 列数={excel_shape[1]})\n\n"
                        else:
                            excel_info += f"文件: {os.path.basename(file_path)} (不存在)\n\n"
                except Exception as ex:
                    excel_info = f"无法读取Excel文件: {str(ex)}"
                
                if 'size mismatch' in str(e).lower() or 'shape' in str(e).lower():
                    # 使用信号在主线程显示错误消息，并包含Excel数据长度信息
                    error_msg = f"图片像素尺寸与数据不匹配:\n"
                    error_msg += f"期望尺寸: ({self.outWidth},{self.outLength})\n\n"
                    error_msg += "Excel数据信息:\n" + excel_info
                    self.ms.warning_print.emit('数据尺寸不匹配', error_msg)
                    return
                else:
                    self.ms.warning_print.emit('计算错误', f'计算热流值时发生错误:\n{str(e)}')
                    return
            except Exception as e:
                # 使用信号在主线程显示错误消息
                error_msg = f"计算热流值时发生错误:\n{str(e)}"
                self.ms.warning_print.emit('错误', error_msg)
                print(f"错误详情: {error_msg}")
                return

            # 通过Signal 的 emit 触发执行 主线程里面的处理函数
            # emit参数和定义Signal的数量、类型必须一致
            self.ms.text_print.emit(self.ui.flux_power, '{:.2f}'.format(self.flux_power))
            self.ms.text_print.emit(self.ui.flux_ave, '{:.2f}'.format(flux_ave))
            self.ms.text_print.emit(self.ui.flux_max, '{:.2f}'.format(flux_max))
            self.ms.text_print.emit(self.ui.xy_peak, '({:.0f},{:.0f})'.format(x_peak, y_peak))
            
            # 显示完成消息
            self.ms.warning_print.emit('成功', '热流参数计算完成！')
            
            # 触发垃圾回收
            gc.collect()

        thread = Thread(target=calAllFluxthread)
        thread.daemon = True
        thread.start()

    def calCircleCutFlux(self):
        try:
            real_tf_d = abs(eval(self.ui.real_tf_d .text()))
            if real_tf_d > self.lenghBiaoding:
                QMessageBox.warning(self.ui, '输入范围超限', '请输入0~200mm范围的数字')
                real_tf_d = self.lenghBiaoding
            tf_x = abs(self.ui.tf_x.value())
            tf_y = abs(self.ui.tf_y.value())
            t = abs(eval(self.ui.t.text()))

            tf, fluxpower_ave_tf, fluxpower_tf, fluxcir, cirFluxPower, warning, flag, NonUniformity = \
                sf.calCircleCutFluxPara(self.fluxSum, self.flux_power, tf_x, tf_y, real_tf_d, self.f, t,
                                        outWidth=self.outWidth, outLength=self.outLength)
            if flag:
                QMessageBox.warning(self.ui, '输入范围超限', warning)
            else:
                self.ui.tf.setText('{:.2f}'.format(tf))
                self.ui.flux_ave_tf.setText('{:.2f}'.format(fluxpower_ave_tf))  # kJ/m2
                self.ui.flux_power_tf.setText('{:.2f}'.format(fluxpower_tf))  # kJ
                self.ui.NonUniformity.setText('{:.2f}'.format(NonUniformity))
                markFluxPower = cirFluxPower * 0.1  # J/cm2

                real_tf_r = real_tf_d / 2000  # m
                gray_tf_r = int(real_tf_r / self.f)  # pixel
                sf.plot2D(fluxcir, self.real_l, self.real_w, center=(tf_x, tf_y), radius=gray_tf_r, flag=2)
                sf.plot2D(markFluxPower, self.real_l, self.real_w, center=(tf_x, tf_y),
                          radius=gray_tf_r, flag=2, name=r'The map of solar flux power(J/$\mathregular{cm^2}$)')
        except NameError:
            QMessageBox.warning(self.ui, '输入类型错误', '请在输入数字')

    def calRectCutFlux(self):
        xLeftTop = int(abs(self.ui.xLeftTop.value()))
        yLeftTop = int(abs(self.ui.yLeftTop.value()))
        xRightTop = int(abs(self.ui.xRightTop.value()))
        # yRightTop = int(abs(self.ui.yRightTop.value()))
        # xLeftBottom = int(abs(self.ui.xLeftBottom.value()))
        yLeftBottom = int(abs(self.ui.yLeftBottom.value()))
        t = abs(eval(self.ui.t.text()))

        # 修复：检查fluxSum是否为空
        if self.fluxSum is None or self.fluxSum.size == 0:
            QMessageBox.warning(self.ui, '数据错误', '热流数据为空，请先计算或加载热流数据')
            return

        # 如果是一维，尝试reshape
        fluxSum = self.fluxSum
        if fluxSum.ndim == 1:
            try:
                fluxSum = fluxSum.reshape(self.outWidth, self.outLength)
            except Exception as e:
                QMessageBox.warning(self.ui, '数据错误', f'热流数据尺寸不匹配，无法reshape：{e}')
                return

        tf, fluxpower_ave_tf, fluxpower_tf, RcctFlux, RectFluxPower, warning, flag, NonUniformity = \
            sf.calRectCutFluxPara(fluxSum, self.flux_power, yLeftTop, yLeftBottom, xLeftTop, xRightTop, self.f, t,
                                  outWidth=self.outWidth, outLength=self.outLength)  # kJ/m2
        if flag:
            QMessageBox.warning(self.ui, '输入范围超限', warning)
        else:
            self.ui.tf.setText('{:.2f}'.format(tf))
            self.ui.flux_ave_tf.setText('{:.2f}'.format(fluxpower_ave_tf))  # kJ/m2
            self.ui.flux_power_tf.setText('{:.2f}'.format(fluxpower_tf))  # kJ
            self.ui.NonUniformity.setText('{:.2f}'.format(NonUniformity))
            pt1 = (xLeftTop, yLeftTop)
            pt2 = (xRightTop, yLeftBottom)

            markFluxPower = RectFluxPower * 0.1  # J/cm2
            sf.plot2D(RcctFlux, self.real_l, self.real_w, pt1=pt1, pt2=pt2, flag=1)
            sf.plot2D(markFluxPower, self.real_l, self.real_w,
                      pt1=pt1, pt2=pt2, flag=1, name=r'The map of solar flux power(J/$\mathregular{cm^2}$)')

    def plot1D(self):
        """绘制1D热流分布图并保存数据"""
        try:
            # 检查热流数据是否存在
            if not hasattr(self, 'fluxSum') or self.fluxSum is None or self.fluxSum.size == 0:
                QMessageBox.warning(self.ui, '数据错误', '请先计算热流数据')
                return
            
            # 获取保存路径
            self.fluxcutpathLName = self.getfilesavePathName(
                name='保存横向截取热流值', startRoute=self.fluxcutpathLName, filetype="文件类型 (*.xlsx *.xls)")
            
            # 检查是否选择了有效路径
            if not self.fluxcutpathLName:
                QMessageBox.warning(self.ui, '保存取消', '未选择横向热流值保存路径')
                return
            
            fluxcutpathWName = self.getfilesavePathName(
                name='保存纵向截取热流值', startRoute=self.fluxcutpathLName, filetype="文件类型 (*.xlsx *.xls)")
            
            # 检查是否选择了有效路径
            if not fluxcutpathWName:
                QMessageBox.warning(self.ui, '保存取消', '未选择纵向热流值保存路径')
                return
            
            # 获取截取位置
            tf_x = abs(self.ui.tf_x.value())
            tf_y = abs(self.ui.tf_y.value())
            
            # 使用线程处理，避免阻塞UI
            def plot_thread():
                try:
                    # 计算热流值
                    flux_l, flux_w = sf.plot1D(self.fluxSum, self.real_l, self.real_w, tf_x, tf_y)
                    
                    if flux_l is None or flux_w is None:
                        self.ms.warning_print.emit('错误', '绘制1D图失败')
                        return

                    # 准备数据并保存 - 确保每个值都是一维数组
                    flux_l_data = {'flux_l': flux_l}
                    flux_w_data = {'flux_w': flux_w}
                    
                    # 保存横向热流值
                    sf.savetoExcel(flux_l_data, self.fluxcutpathLName, 'flux_l')
                    
                    # 保存纵向热流值
                    sf.savetoExcel(flux_w_data, fluxcutpathWName, 'flux_w')
                    
                    self.ms.warning_print.emit('成功', '1D热流数据已保存')
                    
                    # 触发垃圾回收
                    gc.collect()
                    
                except Exception as e:
                    # 显示详细错误消息
                    error_msg = f'保存热流值文件时发生错误:\n{str(e)}'
                    self.ms.warning_print.emit('保存错误', error_msg)
                    print(f"错误详情: {error_msg}")
            
            thread = Thread(target=plot_thread)
            thread.daemon = True
            thread.start()

        except Exception as e:
            QMessageBox.warning(self.ui, '错误', f'绘制1D图时出错:\n{str(e)}')

    def plot2D(self):
        sf.plot2D(self.fluxSum, self.real_l, self.real_w)

    def plot3D(self):
        sf.plot3D(self.fluxSum, self.real_l, self.real_w)

    def plotGaussian(self):
        fluxcutpathName = self.getfilePathName(
            name='选择要拟合的热流值文件', startRoute=self.fluxcutpathLName, filetype="文件类型 (*.xlsx *.xls)")
        
        # 检查是否选择了有效文件
        if not fluxcutpathName or not os.path.exists(fluxcutpathName):
            QMessageBox.warning(self.ui, '文件错误', '请选择有效的热流值文件!')
            return
        
        try:
            a, u, sig = sf.plotGaussian(fluxcutpathName, self.f)
            
            # 检查返回值是否有效
            if sig == 0:
                QMessageBox.warning(self.ui, '拟合错误', '拟合结果无效，请检查数据质量!')
                return
                
            self.ui.a.setText('{:.2f}'.format(a / (sig * math.sqrt(2 * math.pi))))
            self.ui.u.setText('{:.2f}'.format(u))
            self.ui.sig.setText('{:.2f}'.format(sig))
        except Exception as e:
            QMessageBox.warning(self.ui, '拟合异常', f'高斯拟合过程中出现错误: {str(e)}')

    def plotMultifit(self):
        try:
            fluxcutpathName = self.getfilePathName(
                name='选择要拟合的热流值文件', startRoute=self.fluxcutpathLName, filetype="文件类型 (*.xlsx *.xls)")
            
            # 检查是否选择了有效文件
            if not fluxcutpathName or not os.path.exists(fluxcutpathName):
                QMessageBox.warning(self.ui, '文件错误', '请选择有效的热流值文件!')
                return
                
            n = abs(self.ui.n.value())
            if n <= 0:
                QMessageBox.warning(self.ui, '参数错误', '多项式阶数必须大于0!')
                return
                
            mulpoly = sf.plotmultiFit(fluxcutpathName, self.f, n)
            self.ui.mulpoly.setText(str(mulpoly))
        except Exception as e:
            QMessageBox.warning(self.ui, '拟合错误', f'多项式拟合过程中出现错误: {str(e)}')


if __name__ == '__main__':
    # 创建应用程序实例
    app = QApplication(sys.argv)
    
    # 设置应用程序信息
    app.setApplicationName("太阳能热流密度测量系统")
    app.setApplicationVersion("2.0")
    app.setOrganizationName("Solar Research Lab")
    
    # 创建主窗口
    window = MainWindow()
    
    # 设置窗口图标
    icon_file_path = find_ui_file('logo.ico')
    if os.path.exists(icon_file_path):
        window.ui.setWindowIcon(QIcon(icon_file_path))
    
    # 显示主窗口
    window.ui.show()
    
    # 进入事件循环
    sys.exit(app.exec_())

