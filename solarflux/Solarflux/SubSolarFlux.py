import os
import struct
import cv2
import numpy as np
import matplotlib.pyplot as plt
import pandas as pd
import minimalmodbus
from mpl_toolkits.mplot3d import Axes3D
from sklearn.metrics import mean_squared_error, r2_score
from scipy.optimize import curve_fit
import math
from pypylon import pylon
from matplotlib import cm
import time


# 初始化参数
Width = 1000
Length = 1000
# 8位相机置0, 修改为.PixelType_Mono8
# 12位相机填充为16位，低4位填充0，置4
movebit = 4


# 输入标定距离 mm ，输出像素长宽
# 输出比例因子， 实际长宽间隔数组, 热流计中心像素坐标
def sysPara(lenghBiaoding, outWidth=Width, outLength=Length):
    f = np.float32(lenghBiaoding) / (1000 * outLength)  # 实际/像素 m/pxiel
    flux_x = 0.5 * outLength
    flux_y = 0.5 * outWidth
    real_l = np.linspace(-f * flux_x, f * flux_x, outLength, dtype=np.float32)
    real_w = np.linspace(-f * flux_y, f * flux_y, outWidth, dtype=np.float32)
    return f, real_l, real_w, flux_x, flux_y


def ReadImage(filePathName):
    try:
        # 使用np.fromfile读取文件内容，支持中文路径
        file_data = np.fromfile(filePathName, dtype=np.uint8)
        if file_data.size == 0:
            print(f"警告：文件为空或无法读取: {filePathName}")
            return None

        # 使用cv2.imdecode解码图像
        cv_img = cv2.imdecode(file_data, -1)

        # 检查是否成功解码
        if cv_img is None:
            print(f"警告：无法解码图像文件: {filePathName}")
            return None

        # imdecode读取的是bgr -1 为单通道灰度值
        # cv_img = cv2.cvtColor(cv_img, cv2.COLOR_BGR2GRAY)
        return cv_img
        
    except Exception as e:
        print(f"读取图像时出错: {filePathName}, 错误信息: {str(e)}")
        return None


def ReadImageShow(filePathName, name='原始图片'):
    # 定义支持的图像文件扩展名
    image_extensions = ('.png', '.jpg', '.jpeg', '.bmp', '.tif', '.tiff', '.gif', '.webp')
    
    try:
        # 检查文件扩展名是否为支持的图像格式
        filename = os.path.basename(filePathName)
        if not filename.lower().endswith(image_extensions):
            print(f"警告：不支持的文件类型，无法显示: {filename}")
            return

        # 尝试读取文件内容
        file_data = np.fromfile(filePathName, dtype=np.uint8)
        if file_data.size == 0:
            print(f"警告：文件为空或无法读取: {filePathName}")
            return

        # 尝试解码图像
        cv_img = cv2.imdecode(file_data, -1)
        if cv_img is None:
            print(f"警告：无法解码图像文件: {filePathName}")
            return
        
        # 处理并显示图像
        cv_img = np.uint16(cv_img) >> movebit
        plt.figure(name)
        plt.imshow(cv_img, cmap='gray')
        plt.show()
        
    except Exception as e:
        print(f"显示图像时出错: {filePathName}, 错误信息: {str(e)}")


def cv_imwrite(file_path, img):
    cv2.imencode('.png', np.uint16(img))[1].tofile(file_path)

class DaqPROHexReader:
    def __init__(self,serial_port):
        self.instrument = None  # Modbus设备对象
        self.is_collecting = False  # 采集状态标记
        self.com_port=f"{serial_port}"
        self.slave_addr = 1  # 设备默认地址

    def modbus_init(self):
        """初始化 Modbus RTU通信协议，增强错误处理和端口检测"""
        try:
            # 首先检查端口是否存在
            import serial.tools.list_ports
            available_ports = [port.device for port in serial.tools.list_ports.comports()]
            
            if self.com_port not in available_ports:
                raise Exception(f"端口 {self.com_port} 不存在。可用端口: {', '.join(available_ports)}")
            
            # 尝试连接串口
            self.instrument = minimalmodbus.Instrument(port=self.com_port, slaveaddress=self.slave_addr)
            self.instrument.serial.baudrate = 115200
            self.instrument.serial.bytesize = 8
            self.instrument.serial.parity = minimalmodbus.serial.PARITY_NONE
            self.instrument.serial.stopbits = 1
            self.instrument.serial.timeout = 1.0  # 增加超时时间
            self.instrument.mode = minimalmodbus.MODE_RTU
            self.instrument.clear_buffers_before_each_transaction = True
            
            # 设置串口独占模式（Windows）
            if hasattr(self.instrument.serial, 'exclusive'):
                self.instrument.serial.exclusive = True
            
            print(f"初始化成功，已连接至DaqPRO 800Q (端口: {self.com_port})")
            
        except PermissionError as e:
            error_msg = f"端口 {self.com_port} 被占用或权限不足。\n"
            error_msg += "请检查:\n"
            error_msg += "1. 是否有其他程序正在使用该端口\n"
            error_msg += "2. 设备管理器中端口是否正常\n"
            error_msg += "3. 尝试拔插USB设备重新连接"
            raise PermissionError(error_msg)
        except Exception as e:
            raise Exception(f"串口初始化失败: {str(e)}")


    def get_data(self):
        # 添加重试机制，最多尝试3次
        max_retries = 3
        retry_count = 0
        
        while retry_count < max_retries:
            try:
                # 从起始地址开始读取16个寄存器,读保持寄存器命令（0x03）
                registers=self.instrument.read_registers(registeraddress=0x000,number_of_registers=16,functioncode=3)
                #定义一个列表方便
                bytes_list = []
                for reg in registers:
                    # 拆分单个寄存器的高字节和低字节（符合"高位在前"的字节排序）
                    high_byte = (reg >> 8) & 0xFF  # 寄存器高8位（对应字节顺序中的高位）
                    low_byte = reg & 0xFF  # 寄存器低8位（对应字节顺序中的低位）
                    bytes_list.extend([high_byte, low_byte])

                # 转换为预期的十六进制格式（如"D8 3C D6 41"）
                hex_str = " ".join([f"{b:02X}" for b in bytes_list])
                channel1_hex=" ".join(hex_str.split()[:4])          #读取前面4个表示通道一的数据
                raw_byte = bytes.fromhex(channel1_hex.replace(' ', ''))  # 将通道一数据类型转换为字节
                signal_value = struct.unpack('>f', raw_byte)[0]
                return signal_value
            except Exception as e:
                retry_count += 1
                if retry_count >= max_retries:
                    raise  # 所有重试都失败，抛出异常
                # 重试前清空缓冲区
                if hasattr(self.instrument, 'clear_buffers_before_each_transaction'):
                    self.instrument.clear_buffers_before_each_transaction = True
                # 短暂延迟后重试
                time.sleep(0.05)


    def stop_collection(self):
        """停止数据采集并安全关闭串口"""
        self.is_collecting = False
        if self.instrument:
            try:
                # 确保串口已打开才尝试关闭
                if hasattr(self.instrument.serial, 'is_open') and self.instrument.serial.is_open:
                    self.instrument.serial.close()
                    print(f"串口 {self.com_port} 已关闭")
            except Exception as e:
                print(f"关闭串口时出错: {str(e)}")
            finally:
                self.instrument = None


# class NIPXI6363AI:
#     def __init__(self):
#         self.task = nidaqmx.Task()

#     def setNIdev(self, name="PXI1Slot6/ai16"):
#         self.task.ai_channels.add_ai_voltage_chan(name, min_val=0, max_val=0.01)
#         # task.timing.cfg_samp_clk_timing(sampleRate, sample_mode=nidaqmx.constants.AcquisitionType.CONTINUOUS)
#         self.task.start()

#     def getNIdata(self, NSamples=100):
#         # '1 Channel N Samples Read
#         data = self.task.read(number_of_samples_per_channel=NSamples)
#         return data

#     def closeNIdev(self):
#         self.task.stop()
#         self.task.close()

class BaslaeCamera:
    def __init__(self):
        self.camera = pylon.InstantCamera(pylon.TlFactory.GetInstance().CreateFirstDevice())
        self.converter = pylon.ImageFormatConverter()

    def setCamera(self):
        self.camera.Open()
        # self.camera.ExposureTimeRaw.SetValue(EXPvalue)
        # Grabing Continusely (video) with minimal delay
        self.camera.StartGrabbing(pylon.GrabStrategy_LatestImageOnly)

        # converting to opencv format
        self.converter.OutputPixelFormat = pylon.PixelType_Mono16
        self.converter.OutputBitAlignment = pylon.OutputBitAlignment_MsbAligned
    # 添加矫正功能
    def saveMultiCameraImage(self, filepath, Mmat, flag=False, outWidth=Width, outLength=Length, nImage=1):
        while self.camera.IsGrabbing():
            for i in range(int(nImage)):
                grabResult = self.camera.RetrieveResult(5000, pylon.TimeoutHandling_ThrowException)
                if grabResult.GrabSucceeded():
                    image = self.converter.Convert(grabResult)
                    frame = image.GetArray()
                    if flag:
                        frame = cv2.warpPerspective(frame, Mmat, (outLength, outWidth))
                    if nImage - 1 > 0.1:
                        filepathname = filepath.split('.')[0] + '-' + str(i) + '.' + filepath.split('.')[1]
                    else:
                        filepathname = filepath
                    # frame = cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY)
                    # frame = cv2.flip(frame, 1)
                    cv_imwrite(filepathname, frame)
                grabResult.Release()
            break

    def CameraRelease(self):
        # Releasing the resource
        self.camera.StopGrabbing()
        self.camera.Close()

class USBCamera:
    def __init__(self):
        self.cameraname = 0
        self.camera = cv2.VideoCapture(self.cameraname)

    def setCamera(self, EXPvalue=0, FPSvalue=30):
        if EXPvalue > 0.001:
            self.camera.set(cv2.CAP_PROP_EXPOSURE, EXPvalue)
            self.camera.set(cv2.CAP_PROP_FPS, FPSvalue)

    def showCamera(self):
        while self.camera.isOpened():
            ret, frame = self.camera.read()
            if ret:
                cv2.imshow('frame', frame)
                key = cv2.waitKey(25)
                if key == 27:
                    cv2.destroyAllWindows()
                    self.CameraRelease()
                    break

    # 添加矫正功能
    def saveMultiCameraImage(self, filepath, Mmat, flag=False, outWidth=Width, outLength=Length, nImage=1):
        while self.camera.isOpened():
            for i in range(int(nImage)):
                ret, frame = self.camera.read()
                if ret:
                    if flag:
                        frame = cv2.warpPerspective(frame, Mmat, (outLength, outWidth))
                    if nImage - 1 > 0.1:
                        filepathname = filepath.split('.')[0] + '-' + str(i) + '.' + filepath.split('.')[1]
                    else:
                        filepathname = filepath
                    frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
                    cv_imwrite(filepathname, frame)
            break

    def CameraRelease(self):
        cv2.destroyAllWindows()
        self.camera.release()


def getTransM(xLeftTop, yLeftTop, xRightTop, yRightTop, xLeftBottom, yLeftBottom,
              xRightBottom, yRightBottom, outWidth=Width, outLength=Length):
    p_src = np.float32([[xLeftTop, yLeftTop], [xRightTop, yRightTop],
                        [xLeftBottom, yLeftBottom], [xRightBottom, yRightBottom]])
    p_dst = np.float32([[0, 0], [outLength, 0], [0, outWidth], [outLength, outWidth]])
    M = cv2.getPerspectiveTransform(p_src, p_dst)
    return M


# 旋转边界
def rotate_bound(image, angle):
    # 获取图像的尺寸
    # 旋转中心
    (h, w) = image.shape[:2]
    (cx, cy) = (w / 2, h / 2)

    # 设置旋转矩阵
    M = cv2.getRotationMatrix2D((cx, cy), angle, 1.0)
    cos = np.abs(M[0, 0])
    sin = np.abs(M[0, 1])

    # 计算图像旋转后的新边界
    nW = int((h * sin) + (w * cos))
    nH = int((h * cos) + (w * sin))

    # 调整旋转矩阵的移动距离（t_{x}, t_{y}）
    M[0, 2] += (nW / 2) - cx
    M[1, 2] += (nH / 2) - cy

    return cv2.warpAffine(image, M, (nW, nH))


# 校订图片并保存
def transImageSave(ImageOriPath, ImageNewPath, M, outWidth=Width, outLength=Length):
    try:
        for filename in os.listdir(ImageOriPath):
            try:
                # 使用os.path.join处理路径，避免路径分隔符问题
                filepath = os.path.join(ImageOriPath, filename)
                newfilepath = os.path.join(ImageNewPath, filename)

                # 读取图片
                image = ReadImage(filepath)

                # 进行透视变换
                dstImage = cv2.warpPerspective(image, M, (outLength, outWidth))

                # 保存矫正后的图片
                cv_imwrite(newfilepath, dstImage)
                
            except Exception as e:
                print(f"处理文件 {filename} 时出错: {str(e)}")
                continue

    except Exception as e:
        print(f"矫正图片过程中发生错误: {str(e)}")
        raise  # 重新抛出异常以便上层处理


# 移动图片 提取第二张图片中间部分添加到第一张图片，保存合成图片
def mergetwoImage(FixfilePathName, MovefilePathName, NewImagePathName,
                  flux_x, flux_y, move_gray_LR_r, move_gray_UD_r, outWidth=Width, outLength=Length):
    try:                                                      #
        FixImg = ReadImage(FixfilePathName)
        MoveImg = ReadImage(MovefilePathName)
        
        # 检查并调整图片尺寸以匹配
        if FixImg.shape[:2] != MoveImg.shape[:2]:
            print(f"调整移动图片尺寸: {MoveImg.shape[:2]} -> {FixImg.shape[:2]}")
            # resize函数的参数是(width, height)，但shape返回的是(height, width)
            MoveImg = cv2.resize(MoveImg, (FixImg.shape[1], FixImg.shape[0]))
        
        # 更新outWidth和outLength以匹配实际图片尺寸
        actual_outWidth, actual_outLength = FixImg.shape[:2]
        
        leftpoint = int(flux_x - move_gray_LR_r)
        rightpoint = int(flux_x + move_gray_LR_r)
        uppoint = int(flux_y - move_gray_UD_r)
        downpoint = int(flux_y + move_gray_UD_r)
        
        # 确保坐标在有效范围内
        leftpoint = max(0, leftpoint)
        rightpoint = min(actual_outLength, rightpoint)
        uppoint = max(0, uppoint)
        downpoint = min(actual_outWidth, downpoint)
        
        if rightpoint - leftpoint > 1:
            if downpoint - uppoint > 1:
                # 进行了上下左右移动
                FixImg[uppoint:downpoint, leftpoint:rightpoint] = MoveImg[uppoint:downpoint, leftpoint:rightpoint]
            else:
                # 只进行了左右移动
                FixImg[:, leftpoint:rightpoint] = MoveImg[:, leftpoint:rightpoint]
        else:
            if downpoint - uppoint > 1:
                # 进行了上下移动
                FixImg[uppoint:downpoint, :] = MoveImg[uppoint:downpoint, :]
            else:
                # 未进行移动
                print("未进行移动，直接保存原始图片")
        
        cv_imwrite(NewImagePathName, FixImg)
        ReadImageShow(NewImagePathName, name='合成后的图片')
        
    except Exception as e:
        print(f"合并图片时出错: {str(e)}")
        # 如果发生错误，尝试保存原始固定图片
        try:
            cv_imwrite(NewImagePathName, FixImg)
            print("已保存原始固定图片作为备选")
        except:
            print("无法保存任何图片")                #


# 多张图片合成一张图片，减少误差
def mergemultiImage(filepathNames, newfilepathName, outWidth=Width, outLength=Length):
    imgSum = np.zeros((outWidth, outLength), dtype=np.uint32)
    imgN = 0   # 统计图片张数
    '''
    # 只输入路径
    for filename in os.listdir(filepath):
        imgN += 1
        filepathname = filepath + '/' + filename
        image = cv2.imread(filepathname)
        # 调整图像尺寸以匹配目标尺寸
        if image.shape[:2] != (outWidth, outLength):
            image = cv2.resize(image, (outLength, outWidth))
        imgSum += image
    '''
    for i in range(len(filepathNames)):
        imgN += 1
        #     image = ReadImage(filepathNames[i])
        #     imgSum += image
        # img = imgSum / imgN
        # cv_imwrite(newfilepathName, img)
        # ReadImageShow(newfilepathName, name='合成后的图片')
        try:               #
            image = ReadImage(filepathNames[i])
            # 检查并调整图像尺寸以匹配目标尺寸
            if image.shape[:2] != (outWidth, outLength):
                print(f"调整图片 {i+1} 尺寸: {image.shape[:2]} -> ({outWidth}, {outLength})")
                image = cv2.resize(image, (outLength, outWidth))
            imgSum += image
        except Exception as e:
            print(f"处理图片 {i+1} 时出错: {str(e)}")
    
    if imgN > 0:
        img = imgSum / imgN
        cv_imwrite(newfilepathName, img)
        ReadImageShow(newfilepathName, name='合成后的图片')
    else:
        print("没有成功处理任何图片，无法合成")             #


# 路径 热流计（x,y) 热流计灰度半径
# 返回灰度值
def getGrayValue(filePath, flux_x, flux_y, flux_gray_r, darkImg):
    gray_value = []
    # 定义支持的图像文件扩展名
    image_extensions = ('.png', '.jpg', '.jpeg', '.bmp', '.tif', '.tiff', '.gif', '.webp')

    # 首先检查darkImg是否有效
    if darkImg is None or darkImg.size == 0:
        print("错误：暗电流图像无效")
        return gray_value

    for filename in os.listdir(filePath):
        # 检查文件扩展名是否为支持的图像格式
        if not filename.lower().endswith(image_extensions):
            print(f"跳过非图像文件: {filename}")
            continue

        # 使用os.path.join处理路径，避免路径分隔符问题
        filepathname = os.path.join(filePath, filename)

        try:
            # 尝试读取图像
            grayImage = ReadImage(filepathname)

            # 检查图像是否成功读取
            if grayImage is None or grayImage.size == 0:
                print(f"跳过无法读取的图像: {filename}")
                continue

            # 检查grayImage和darkImg的尺寸是否匹配
            if grayImage.shape != darkImg.shape:
                print(f"警告：图像 {filename} 与暗电流图像尺寸不匹配，尝试调整暗电流图像尺寸")
                try:
                    darkImg_resized = cv2.resize(darkImg, (grayImage.shape[1], grayImage.shape[0]))
                    # 使用优化的灰度值计算方法
                    img_diff = np.int16(grayImage) - np.int16(darkImg_resized)
                    img_diff = np.maximum(img_diff, 0)
                    imgGray = (img_diff >> movebit).astype(np.uint16)

                    # 添加调试信息
                    print(f"位移前灰度范围: 最小={np.min(img_diff)}, 最大={np.max(img_diff)}, 平均值={np.mean(img_diff):.2f}")
                    print(f"位移后灰度范围: 最小={np.min(imgGray)}, 最大={np.max(imgGray)}, 平均值={np.mean(imgGray):.2f}")
                    print(f"使用的位移位数(movebit): {movebit}")
                    print(f"调整暗电流图像尺寸成功")
                except Exception as e:
                    print(f"调整暗电流图像尺寸失败: {str(e)}")
                    continue
            else:
                # 处理灰度值计算 - 优化版本
                # 使用np.int16避免无符号整数截断问题
                img_diff = np.int16(grayImage) - np.int16(darkImg)
                # 确保结果非负
                img_diff = np.maximum(img_diff, 0)
                # 应用位移操作
                imgGray = (img_diff >> movebit).astype(np.uint16)

                print('grayImage:',grayImage,'darkImg',darkImg)

                # 添加调试信息
                print(f"位移前灰度范围: 最小={np.min(img_diff)}, 最大={np.max(img_diff)}, 平均值={np.mean(img_diff):.2f}")
                print(f"位移后灰度范围: 最小={np.min(imgGray)}, 最大={np.max(imgGray)}, 平均值={np.mean(imgGray):.2f}")
                print(f"使用的位移位数(movebit): {movebit}")
            sum_gray = 0  # 统计圆内灰度值总和
            n_gray = 0  # 统计园内灰度数

            # 添加调试信息
            print(f"处理图像 {filename}")
            print(f"热流计位置: ({flux_x}, {flux_y}), 半径: {flux_gray_r}")
            print(f"图像尺寸: {imgGray.shape}")

            # 获取图像尺寸并添加边界检查
            img_height, img_width = imgGray.shape[:2]

            # 计算循环范围并确保在图像边界内
            y_start = max(0, int(flux_y - flux_gray_r))
            y_end = min(img_height, int(flux_y + flux_gray_r))
            x_start = max(0, int(flux_x - flux_gray_r))
            x_end = min(img_width, int(flux_x + flux_gray_r))

            print(f"有效循环范围: y[{y_start}:{y_end}], x[{x_start}:{x_end}]")

            # for循环求能流计圆内平均灰度值
            for i in range(y_start, y_end):  # y坐标 (行)
                for j in range(x_start, x_end):  # x坐标 (列)
                    # 检查是否在圆内，注意坐标顺序：(i,j)对应(imgGray的行列) = (y,x)
                    if (i - flux_y)**2 + (j - flux_x)**2 <= flux_gray_r**2:
                        # 确认索引在有效范围内
                        if i < imgGray.shape[0] and j < imgGray.shape[1]:
                            pixel_value = imgGray[i, j]
                            sum_gray += pixel_value
                            n_gray += 1
                            # 添加像素值采样调试信息
                            if n_gray <= 5 or n_gray % 1000 == 0:
                                print(f"  像素({j},{i})值: {pixel_value}")

            print(f"找到 {n_gray} 个有效像素点，总灰度值: {sum_gray}")

            if n_gray > 0:  # 确保分母不为零
                img_flux_gray_ave = np.uint16(sum_gray/n_gray)
                gray_value.append(img_flux_gray_ave)
                print(f"添加平均灰度值: {img_flux_gray_ave} 到结果列表")
            else:
                print(f"警告：在图像 {filename} 中未找到有效像素点")

        except Exception as e:
            print(f"处理图像 {filename} 时出错: {str(e)}")
            continue

    return gray_value


# 读取Excel
def readFromExcel(filepathname, sheetname=0, title=2, expected_type=None):
    """
    读取Excel文件数据，增强了对大型矩阵数据处理能力，特别是形状为(1000, 1000)的热流矩阵数据
    
    参数:
    filepathname: 文件路径
    sheetname: 工作表名称或索引
    title: 标题行配置
    expected_type: 预期数据类型，用于区分灰度数据('gray')和热流数据('flux')
    
    返回:
    读取的数据数组（对于热流数据，尽量保留原始二维矩阵结构）
    """
    try:
        print(f"读取Excel文件: {filepathname}, 预期类型: {expected_type}")
        
        # 检查文件是否存在
        if not os.path.exists(filepathname):
            print(f"错误: 文件不存在: {filepathname}")
            return np.array([])
        
        # 使用更高效的方式读取Excel文件
        # 添加engine参数以避免潜在的读取问题
        # 对于大型文件，使用dtype和usecols参数优化读取
        dataframe = pd.read_excel(filepathname, sheet_name=sheetname, engine='openpyxl')
        
        # 打印数据框的基本信息，帮助调试
        print(f"数据框列名: {list(dataframe.columns)}")
        print(f"数据框形状: {dataframe.shape}")
        
        # 检测是否为大型矩阵数据（例如1000x1000左右）
        is_large_matrix = dataframe.shape[0] >= 500 and dataframe.shape[1] >= 500
        print(f"检测到大型矩阵数据: {is_large_matrix}")
        
        # 检查是否为热流数据且需要保留二维结构
        is_flux_data = expected_type == 'flux' or (is_large_matrix and expected_type is None)
        
        # 对于大型热流矩阵数据，特殊处理并保留二维结构
        if is_large_matrix and is_flux_data:
            print("处理大型热流矩阵数据，保留二维结构...")
            
            # 智能处理Excel索引列
            # 检查第一列是否为整数索引（通常Excel导出时会有）
            first_col_is_index = False
            if len(dataframe.columns) > 0:
                first_col = dataframe.iloc[:, 0]
                first_col_is_index = (first_col.dtype == 'int64' and 
                                      len(first_col.unique()) == len(first_col) and 
                                      first_col.min() >= 0 and first_col.max() <= len(first_col))
                
            print(f"第一列是否为索引列: {first_col_is_index}")
            
            # 根据是否为索引列决定读取范围
            if first_col_is_index:
                data_matrix = dataframe.iloc[:, 1:].values.astype(np.float32)
            else:
                # 如果第一列不是索引，可能是数据的一部分
                data_matrix = dataframe.values.astype(np.float32)
                # 但仍需检查是否有全是整数的行索引列
                if data_matrix.shape[1] > 1:
                    first_col_data = data_matrix[:, 0]
                    if np.issubdtype(first_col_data.dtype, np.integer):
                        print("检测到第一列包含整数索引，跳过")
                        data_matrix = data_matrix[:, 1:]
            
            print(f"读取的矩阵形状: {data_matrix.shape}")
            
            # 特别处理-182.15这样的异常值（用户数据中的问题值）
            special_outliers = data_matrix == -182.15
            special_outliers_count = np.sum(special_outliers)
            print(f"发现特殊异常值(-182.15)数量: {special_outliers_count}")
            
            # 处理所有异常值（包括-182.15和其他可能的异常值）
            # 更严格的异常值检测，确保排除不合理的极端值
            valid_mask = (data_matrix > -100) & (data_matrix < 10000)  # 设置合理的上下限
            valid_count = np.sum(valid_mask)
            total_count = data_matrix.size
            
            print(f"有效数据点数量: {valid_count}, 异常值数量: {total_count - valid_count}")
            
            # 替换异常值为有效区域的平均值（如果有足够的有效值）
            if valid_count > 0:
                # 对于大型矩阵，先计算有效区域的中位数，更稳健
                valid_data = data_matrix[valid_mask]
                median_valid = np.median(valid_data)
                mean_valid = np.mean(valid_data)
                print(f"有效数据统计: 平均值={mean_valid:.2f}, 中位数={median_valid:.2f}")
                
                # 使用中位数替换异常值，更稳健
                data_matrix[~valid_mask] = median_valid
                print(f"已将异常值替换为中位数: {median_valid:.2f}")
                
                # 对于-182.15的特殊值，单独记录和处理
                if special_outliers_count > 0:
                    print(f"特殊异常值(-182.15)已全部处理")
            
            # 返回二维矩阵数据
            data = data_matrix
            
            # 打印矩阵数据统计信息
            print(f"矩阵数据统计: 最小值={np.min(data):.2f}, 最大值={np.max(data):.2f}, 平均值={np.mean(data):.2f}")
            print(f"矩阵数据形状: {data.shape}")
            print(f"矩阵数据类型: {data.dtype}")
        elif title is None:
            # 检查是否有特定的列名
            if 'HeatFluxValues' in dataframe.columns:
                data = dataframe['HeatFluxValues'].values
                print(f"优先读取'HeatFluxValues'列数据，长度: {len(data)}")
                # 验证数据是否有效
                non_zero_count = np.count_nonzero(~np.isnan(data) & ~np.isinf(data))
                print(f"'HeatFluxValues'列有效数据点数量: {non_zero_count}")
            elif 'flux_l' in dataframe.columns:
                data = dataframe['flux_l'].values
                print(f"读取'flux_l'列数据，长度: {len(data)}")
            elif 'flux_w' in dataframe.columns:
                data = dataframe['flux_w'].values
                print(f"读取'flux_w'列数据，长度: {len(data)}")
            elif expected_type == 'gray' and len(dataframe.columns) > 0:
                # 对于灰度数据，尝试读取第二列（假设第一列是索引或其他信息）
                if len(dataframe.columns) >= 2:
                    data = dataframe.iloc[:, 1].values
                    print(f"读取灰度数据（第二列），长度: {len(data)}")
                else:
                    data = dataframe.iloc[:, 0].values
                    print(f"读取灰度数据（唯一列），长度: {len(data)}")
            elif expected_type == 'flux' and len(dataframe.columns) > 1:
                # 对于小型热流数据，如果有多列，尽量保留二维结构
                if dataframe.shape[1] > 5:  # 如果列数较多，可能是二维数据
                    data = dataframe.iloc[:, 1:].values.astype(np.float32)
                    print(f"读取热流数据，保留二维结构，形状: {data.shape}")
                    
                    # 处理异常值
                    valid_mask = (data > -100) & (data < 10000)
                    valid_count = np.sum(valid_mask)
                    if valid_count > 0:
                        mean_valid = np.mean(data[valid_mask])
                        data[~valid_mask] = mean_valid
                else:
                    # 列数较少，可能是一维数据
                    data = dataframe.iloc[:, 1].values
                    print(f"读取热流数据（第二列），长度: {len(data)}")
            else:
                # 默认读取所有数据列
                # 跳过第一列（通常是索引）
                if len(dataframe.columns) > 1:
                    if dataframe.shape[1] > 5 and dataframe.shape[0] > 5:  # 如果行列数都较多，可能是二维数据
                        data = dataframe.iloc[:, 1:].values.astype(np.float32)
                        print(f"读取所有数据列（跳过第一列），保留二维结构，形状: {data.shape}")
                    else:
                        data = dataframe.iloc[:, 1:].values.reshape(-1)
                        print(f"读取所有数据列（跳过第一列），展平为一维，总长度: {len(data)}")
                elif len(dataframe.columns) > 0:
                    data = dataframe.iloc[:, 0].values
                    print(f"读取默认第一列数据，长度: {len(data)}")
                else:
                    data = np.array([])
                    print("警告：数据框为空，没有可读列")
        else:
            # 原有的逻辑，读取指定范围的数据列
            start_col = 1 if is_large_matrix else 2  # 大型矩阵从第2列开始
            end_col = min(title, len(dataframe.columns))
            if start_col < end_col:
                data = dataframe.iloc[:, start_col:end_col].values
                if data.ndim > 1 and data.shape[1] == 1:
                    data = data.reshape(-1)  # 对于单列数据，展平为一维
                print(f"读取指定范围列数据 ({start_col}:{end_col})，形状: {data.shape}")
            else:
                print(f"警告: 指定的列范围无效 ({start_col}:{end_col})，读取第一列后的数据")
                if len(dataframe.columns) > 1:
                    data = dataframe.iloc[:, 1:].values
                    if data.ndim > 1 and data.shape[1] == 1:
                        data = data.reshape(-1)
                else:
                    data = dataframe.iloc[:, 0].values
        
        # 确保数据类型正确
        if not isinstance(data, np.ndarray):
            data = np.array(data)
        
        # 过滤数据中的NaN和无穷大值
        if data.size > 0:
            if np.issubdtype(data.dtype, np.floating):
                valid_data_mask = ~np.isnan(data) & ~np.isinf(data)
                if np.sum(~valid_data_mask) > 0:
                    print(f"过滤掉 {np.sum(~valid_data_mask)} 个NaN或无穷大值")
                    if data.ndim == 1:
                        data = data[valid_data_mask]
                    else:
                        # 对于二维数据，将NaN和无穷大值替换为平均值
                        valid_mean = np.nanmean(data)
                        data[~valid_data_mask] = valid_mean
        
        # 打印数据统计信息
        if data.size > 0:
            if data.ndim == 1:
                print(f"数据样本: {data[:5]}...")
                print(f"数据统计: 最小值={np.min(data):.2f}, 最大值={np.max(data):.2f}, 平均值={np.mean(data):.2f}")
                print(f"数据范围: [{np.min(data):.2f}, {np.max(data):.2f}]")
            else:
                print(f"矩阵数据统计: 最小值={np.min(data):.2f}, 最大值={np.max(data):.2f}, 平均值={np.mean(data):.2f}")
        
        return data
        
    except Exception as e:
        print(f"读取Excel文件时发生错误: {str(e)}")
        import traceback
        traceback.print_exc()  # 打印详细的错误栈信息
        # 返回空数组，避免程序崩溃
        return np.array([])

# 最小二乘法拟合，返回拟合参数
def getPoly(grayfilepathName, fluxfilepathName):
    """
    灰度-热流数据拟合函数，增强了对大型矩阵数据的处理能力
    参数:
    grayfilepathName: 灰度数据Excel文件路径
    fluxfilepathName: 热流数据Excel文件路径
    返回:
    poly: 拟合系数数组
    MSE_formatted: 格式化的均方误差
    R2score_formatted: 格式化的R²分数
    """
    try:
        # 添加详细的调试信息
        print(f"正在处理拟合 - 灰度文件: {grayfilepathName}")
        print(f"正在处理拟合 - 热流文件: {fluxfilepathName}")
        
        # 读取数据，指定预期类型以区分灰度和热流数据
        dataGray = readFromExcel(grayfilepathName, title=None, expected_type='gray')
        dataFlux = readFromExcel(fluxfilepathName, title=None, expected_type='flux')
        
        # 验证数据有效性
        print(f"原始数据长度 - 灰度: {len(dataGray)}, 热流: {len(dataFlux)}")
        print(f"灰度数据样本: {dataGray[:5]}...")
        print(f"热流数据样本: {dataFlux[:5]}...")
        
        # 检查数据范围
        if len(dataGray) > 0:
            gray_min, gray_max = min(dataGray), max(dataGray)
            gray_mean = np.mean(dataGray)
            print(f"灰度数据范围: [{gray_min:.2f}, {gray_max:.2f}], 均值: {gray_mean:.2f}")
            # 计算灰度数据的标准差，用于检查数据变化
            gray_std = np.std(dataGray)
            print(f"灰度数据标准差: {gray_std:.6f}")
        else:
            print("错误: 未读取到灰度数据!")
            return None, "0.00", "0.00"
        
        if len(dataFlux) > 0:
            flux_min, flux_max = min(dataFlux), max(dataFlux)
            flux_mean = np.mean(dataFlux)
            print(f"热流数据范围: [{flux_min:.2f}, {flux_max:.2f}], 均值: {flux_mean:.2f}")
        else:
            print("错误: 未读取到热流数据!")
            return None, "0.00", "0.00"
        
        # 简单处理数据长度不匹配的情况
        if len(dataGray) != len(dataFlux):
            print(f"警告: 数据长度不匹配 - 灰度: {len(dataGray)}, 热流: {len(dataFlux)}")
            # 为了保留更多真实数据，采用截断方式
            min_length = min(len(dataGray), len(dataFlux))
            print(f"截断为最短长度: {min_length}")
            dataGray = dataGray[:min_length]
            dataFlux = dataFlux[:min_length]
        
        min_length = len(dataGray)
        # 检查是否有足够的数据点进行拟合
        if min_length < 2:
            print("错误: 数据点太少，无法进行拟合!")
            return None, "0.00", "0.00"
        
        # 最小化过滤，只去除明显无效的数据
        print("执行最小必要过滤...")
        
        # 只过滤NaN和无穷大的数据点，保留其他所有数据
        # 不进行任何基于值范围或统计特性的过滤
        valid_flux_mask = ~np.isnan(dataFlux) & ~np.isinf(dataFlux)
        valid_gray_mask = ~np.isnan(dataGray) & ~np.isinf(dataGray)
        
        # 组合有效的数据点
        valid_mask = valid_gray_mask & valid_flux_mask
        filtered_gray = dataGray[valid_mask]
        filtered_flux = dataFlux[valid_mask]
        
        print(f"过滤后的数据点数量: {len(filtered_gray)}")
        print(f"仅过滤掉的无效数据点(NaN/无穷大): {min_length - len(filtered_gray)}")
        
        # 更新数据
        if len(filtered_gray) > 0:
            dataGray, dataFlux = filtered_gray, filtered_flux
            min_length = len(dataGray)
        
        # 检查过滤后是否还有足够的数据点
        if min_length < 2:
            print("错误: 过滤后的数据点太少，无法进行拟合!")
            return None, "0.00", "0.00"
        
        # 计算统计信息，但不基于此过滤数据
        unique_grays = np.unique(dataGray)
        unique_fluxes = np.unique(dataFlux)  # 添加回这行定义
        gray_std = np.std(dataGray)
        print(f"灰度数据统计信息 - 唯一值数量: {len(unique_grays)}, 标准差: {gray_std:.6f}")
        
        # 仅在灰度数据完全不变时才使用默认参数
        # 即使变化很小，也尝试使用实际数据进行拟合
        if len(unique_grays) == 1:
            print("灰度数据完全没有变化，使用默认拟合参数")
            return np.array([10.0, 0.0]), "0.00", "0.00"
        
        # 不再进行任何额外的异常值过滤
        # 保留所有采集到的非NaN、非无穷大的真实数据
        
        if len(unique_fluxes) <= 1:
            print(f"警告: 热流数据几乎没有变化 (唯一值数量: {len(unique_fluxes)})")
        
        # 计算相关性（使用try-except避免nan情况）
        try:
            correlation = np.corrcoef(dataGray, dataFlux)[0, 1]
            print(f"灰度和热流数据相关性: {correlation:.4f}")
        except Exception as e:
            print(f"计算相关性时出错: {str(e)}")
            correlation = 0.0
        
        # 对于大型数据集，进行采样以提高性能
        sample_size = min(1000, len(dataGray))  # 最多使用1000个点进行拟合
        if len(dataGray) > sample_size:
            print(f"对大数据集进行采样，从{len(dataGray)}个点中选择{sample_size}个点")
            # 使用均匀采样
            indices = np.linspace(0, len(dataGray) - 1, sample_size, dtype=int)
            sampled_gray = dataGray[indices]
            sampled_flux = dataFlux[indices]
        else:
            sampled_gray = dataGray
            sampled_flux = dataFlux
        
        # 执行拟合，添加异常处理
        try:
            print("执行一次多项式拟合...")
            # 使用numpy的polyfit直接拟合，添加full=True获取更多信息
            with np.errstate(all='raise'):  # 捕获所有numpy警告为异常
                    # 执行直接拟合，不使用加权，以保留真实数据的原始特性
                poly = np.polyfit(sampled_gray, sampled_flux, 1)
            
            # 计算拟合值
            yvals = np.polyval(poly, sampled_gray)
            
            # 输出拟合参数详情
            print(f"拟合参数: {poly}")
            print(f"斜率: {poly[0]:.6f}, 截距: {poly[1]:.6f}")
            
            # 查看残差平方的均值(mean square error,MSE)
            MSE = mean_squared_error(sampled_flux, yvals)
            print(f"MSE (均方误差): {MSE:.6f}")
            MSE_formatted = '{:.2f}'.format(MSE)
            
            # 计算R2分数
            R2score = r2_score(sampled_flux, yvals)
            print(f"R² 分数: {R2score:.6f}")
            R2score_formatted = '{:.2f}'.format(R2score)
            
            # 拟合质量检查
            if R2score < 0.1:
                print("警告: 拟合质量较差，R²值过低")
                # 尝试使用稳健回归方法
                try:
                    from scipy import stats
                    print("尝试使用稳健线性回归...")
                    # 使用Theil-Sen估计器进行稳健回归
                    result = stats.theilslopes(sampled_flux, sampled_gray, 0.95)
                    slope, intercept = result[0], result[1]
                    robust_poly = np.array([slope, intercept])
                    print(f"稳健回归参数: 斜率={slope:.6f}, 截距={intercept:.6f}")
                    # 使用稳健回归参数
                    poly = robust_poly
                    # 重新计算拟合值和评估指标
                    yvals = np.polyval(poly, sampled_gray)
                    MSE = mean_squared_error(sampled_flux, yvals)
                    R2score = r2_score(sampled_flux, yvals)
                    MSE_formatted = '{:.2f}'.format(MSE)
                    R2score_formatted = '{:.2f}'.format(R2score)
                    print(f"稳健回归后 - MSE: {MSE:.6f}, R²: {R2score:.6f}")
                except Exception as e:
                    print(f"稳健回归失败: {str(e)}")
                    print("继续使用普通最小二乘拟合结果")
            
            # 绘制拟合图像 - 对于大数据集优化显示
            figure, ax = plt.subplots()
            
            # 如果采样数据少于1000点，显示所有点；否则只显示一部分点以便可视化
            plot_size = min(500, len(sampled_gray))
            if len(sampled_gray) > plot_size:
                plot_indices = np.linspace(0, len(sampled_gray) - 1, plot_size, dtype=int)
                plot_gray = sampled_gray[plot_indices]
                plot_flux = sampled_flux[plot_indices]
                plot_yvals = yvals[plot_indices]
                print(f"绘制图像: 使用{plot_size}个采样点")
            else:
                plot_gray, plot_flux, plot_yvals = sampled_gray, sampled_flux, yvals
            
            plt.plot(plot_gray, plot_flux, 'o', alpha=0.5, markersize=3, label='Experimental values')
            
            # 绘制拟合线时，使用更密集的点以获得平滑的线
            x_fit = np.linspace(min(sampled_gray), max(sampled_gray), 1000)
            y_fit = np.polyval(poly, x_fit)
            plt.plot(x_fit, y_fit, 'r-', linewidth=2, label='Least square fitting values')
            
            # 添加拟合方程到图像
            plt.text(min(sampled_gray) + 0.1 * (max(sampled_gray) - min(sampled_gray)), 
                     max(sampled_flux) - 0.1 * (max(sampled_flux) - min(sampled_flux)), 
                     f'y = {poly[0]:.4f}x + {poly[1]:.4f}', 
                     fontname='Times New Roman', fontsize=12)
            
            # 设置坐标刻度值的大小以及刻度值的字体
            plt.tick_params(labelsize=15)
            labels = ax.get_xticklabels() + ax.get_yticklabels()
            [label.set_fontname('Times New Roman') for label in labels]

            plt.text(np.mean(sampled_gray), np.mean(sampled_flux), 
                     'Variance score:' + R2score_formatted + '\n' + 
                     'MSE: ' + MSE_formatted + '\n' +
                     f'Data points: {len(dataGray)}',
                     fontname='Times New Roman', fontsize=12)
            plt.xlabel('gray values', fontname='Times New Roman', fontsize=15)
            plt.ylabel('Solar flux density(kW/$\mathregular{m^2}$)', fontname='Times New Roman', fontsize=15)
            plt.legend(loc='upper left', prop={'family': 'Times New Roman', 'weight': 'normal', 'size': 15})
            
            # 调整图像尺寸以适应大数据集可视化
            figure.set_size_inches(10, 8)
            plt.tight_layout()
            plt.show()
            
            return poly, MSE_formatted, R2score_formatted
            
        except ValueError as ve:
            # 处理数值错误，如除零、无穷大等
            print(f"拟合过程中出现数值错误: {str(ve)}")
            raise ValueError(f"数值计算错误: {str(ve)}")
            
        except IndexError as ie:
            # 处理数据长度不匹配错误
            print(f"拟合过程中出现索引错误: {str(ie)}")
            raise IndexError(f"数据长度不匹配: {str(ie)}")
            
        except Exception as e:
            # 处理其他未预期的错误
            print(f"拟合过程中出错: {str(e)}")
            raise RuntimeError(f"拟合计算失败: {str(e)}")
    
    except Exception as e:
        # 外层异常处理，捕获所有异常
        print(f"整个拟合过程中发生未预期错误: {str(e)}")
        # 这里不抛出异常，而是返回默认值，确保程序不会崩溃
        return np.array([10.0, 0.0]), "0.00", "0.00"


# 得到灰度最大值 饱和点数
def getGrayImagePara(OneImagePathName, outWidth=Width, outLength=Length):
    full_point_sum = 0
    # 读取1张照片像素
    # grayImage = ReadImage(OneImagePathName)
    grayImage = OneImagePathName
    gray_max = np.max(grayImage)
    if gray_max >= 255:
        # 统计饱和点数
        for j in range(outWidth):
            for k in range(outLength):
                if grayImage[j, k] >= 255:
                    full_point_sum += 1
    return full_point_sum, gray_max


# 输入图片路径名称，环境图像，拟合参数
# 返回热流值矩阵
def getOneFlux(OneImagePathName, envirImg, poly):
    """
    计算单张图像的热流值，增强了对大型矩阵数据的处理能力
    
    参数:
    OneImagePathName: 图像文件路径或图像数据
    envirImg: 环境图像
    poly: 拟合参数
    
    返回:
    热流值矩阵
    """
    try:
        print(f"开始计算热流值，处理输入: {type(OneImagePathName).__name__}")
        
        # 处理输入类型：可以是文件路径或已经加载的图像数据
        if isinstance(OneImagePathName, str):
            # 验证图像路径是否有效
            if not OneImagePathName or OneImagePathName == 'C:/':
                print(f"警告: 无效的图像路径: {OneImagePathName}")
                return None
                
            # 读取图像文件
            try:
                grayImage = ReadImage(OneImagePathName)
                print(f"成功读取图像文件: {os.path.basename(OneImagePathName)}, 形状: {grayImage.shape}")
            except Exception as e:
                print(f"读取图像文件失败: {OneImagePathName}, 错误信息: {str(e)}")
                return None
        else:
            # 直接使用已加载的图像数据
            grayImage = OneImagePathName
            print(f"使用已加载的图像数据，形状: {grayImage.shape}")
        
        # 检查图像是否成功读取或有效
        if grayImage is None or grayImage.size == 0:
            print(f"错误: 图像数据无效或为空")
            return None
        
        # 检查环境图像是否有效
        if envirImg is None or envirImg.size == 0:
            print("警告: 环境图像无效，将跳过环境校正")
            # 创建一个与目标图像相同尺寸的零矩阵作为环境图像
            envirImg = np.zeros_like(grayImage)
        
        # 检查并调整图像尺寸匹配
        if grayImage.shape != envirImg.shape:
            print(f"注意: 图像尺寸不匹配 - 目标图像{grayImage.shape}，环境图像{envirImg.shape}，将调整环境图像尺寸")
            try:
                # 调整环境图像尺寸以匹配目标图像
                envirImg = cv2.resize(envirImg, (grayImage.shape[1], grayImage.shape[0]), 
                                    interpolation=cv2.INTER_LINEAR)
                print(f"已调整环境图像尺寸为: {envirImg.shape}")
            except Exception as e:
                print(f"调整环境图像尺寸失败: {str(e)}")
                return None
        
        # 执行图像预处理和减法操作
        print("执行图像预处理和减法操作...")
        # 统一转换为float32以避免溢出和精度损失
        grayImage = grayImage.astype(np.float32)
        envirImg = envirImg.astype(np.float32)
        
        # 在减法前先进行位移操作，避免精度损失
        print(f"应用位移操作: movebit = {movebit}")
        grayImage_shifted = grayImage / (2 ** movebit)
        envirImg_shifted = envirImg / (2 ** movebit)
        
        # 执行减法操作并确保非负
        grayOneImage = np.maximum(grayImage_shifted - envirImg_shifted, 0)
        
        # 转换回整数类型以保持与原有逻辑兼容
        grayOneImage = np.uint16(grayOneImage)
        
        # 增强poly参数验证
        if poly is None or len(poly) < 2 or not all(np.isfinite(poly)):
            print("警告: 拟合参数无效，使用默认参数")
            poly = [10.0, 0.0]  # 使用默认值
        
        # 计算热流值
        print(f"使用拟合参数计算热流值: 斜率={poly[0]}, 截距={poly[1]}")
        flux = grayOneImage * poly[0] + poly[1]  # kW/m2
        
        # 异常值处理
        print("执行异常值处理...")
        # 过滤负值热流
        negative_mask = flux < 0
        if np.sum(negative_mask) > 0:
            print(f"发现并处理 {np.sum(negative_mask)} 个负值热流")
            flux[negative_mask] = 0
        
        # 过滤极端大值
        max_reasonable_flux = 10000  # 设置合理的上限
        large_value_mask = flux > max_reasonable_flux
        if np.sum(large_value_mask) > 0:
            print(f"发现并处理 {np.sum(large_value_mask)} 个极端大值热流")
            flux[large_value_mask] = max_reasonable_flux
        
        # 检查NaN和无穷大值
        invalid_mask = np.isnan(flux) | np.isinf(flux)
        if np.sum(invalid_mask) > 0:
            print(f"发现并处理 {np.sum(invalid_mask)} 个无效值(NaN或无穷大)")
            flux[invalid_mask] = 0
        
        # 计算热流统计信息
        flux_min = np.min(flux)
        flux_max = np.max(flux)
        flux_mean = np.mean(flux)
        flux_count = np.sum(flux > 0)  # 有效热流点数量
        
        print(f"热流计算完成!")
        print(f"热流统计信息:")
        print(f"  - 最小值: {flux_min:.2f} kW/m²")
        print(f"  - 最大值: {flux_max:.2f} kW/m²")
        print(f"  - 平均值: {flux_mean:.2f} kW/m²")
        print(f"  - 有效热流点数: {flux_count}")
        print(f"  - 图像总点数: {flux.size}")
        print(f"  - 数据形状: {flux.shape}")
        
        return flux
        
    except cv2.error as e:
        print(f"OpenCV操作错误: {str(e)}")
        # 尝试备选方法
        try:
            print("尝试备选方法计算热流...")
            # 统一使用float32类型处理，保持与主路径一致的位移顺序
            grayImage_float = grayImage.astype(np.float32)
            envirImg_float = envirImg.astype(np.float32)
            
            # 先位移再减法
            grayImage_shifted = grayImage_float / (2 ** movebit)
            envirImg_shifted = envirImg_float / (2 ** movebit)
            
            # 执行减法并确保非负
            grayOneImage = np.maximum(grayImage_shifted - envirImg_shifted, 0)
            
            # 使用uint16类型以保持精度
            grayOneImage = grayOneImage.astype(np.uint16)
            
            # 计算热流值
            flux = grayOneImage * poly[0] + poly[1]
            flux = np.maximum(flux, 0)  # 确保非负
            print("备选方法成功完成")
            return flux
        except Exception as alt_e:
            print(f"备选方法也失败: {str(alt_e)}")
            return None
    except Exception as e:
        print(f"计算热流值时发生错误: {str(e)}")
        import traceback
        traceback.print_exc()  # 打印详细错误栈
        return None

    except Exception as e:
        print(f"getOneFlux函数执行错误: {str(e)}")
        import traceback
        traceback.print_exc()
        return None


# 保存为Excel - 优化大数据处理
def savetoExcel(data, filepathname, sheetname):
    """
    保存数据到Excel，优化大数据处理性能
    
    参数:
    data: 字典或DataFrame格式的数据
    filepathname: 保存路径
    sheetname: 工作表名称
    """
    try:
        # 确保保存目录存在
        directory = os.path.dirname(filepathname)
        if directory and not os.path.exists(directory):
            os.makedirs(directory)
            print(f"创建保存目录: {directory}")
        
        # 转换为DataFrame
        if isinstance(data, dict):
            dataframe = pd.DataFrame(data)
        else:
            dataframe = data
        
        # 检查数据大小，对于大数据使用优化的写入方式
        data_size = dataframe.size
        print(f"准备保存数据，大小: {data_size} 个单元格")
        
        if data_size > 1000000:  # 超过100万个单元格
            print("检测到大数据集，使用优化写入模式...")
            # 使用xlsxwriter引擎，性能更好
            with pd.ExcelWriter(filepathname, engine='xlsxwriter') as writer:
                dataframe.to_excel(writer, sheet_name=sheetname, index=False)
        else:
            # 普通数据使用默认引擎
            dataframe.to_excel(filepathname, sheet_name=sheetname, index=False)
        
        print(f"文件已成功保存到: {filepathname}")
        
    except Exception as e:
        print(f"保存Excel文件时出错: {str(e)}")
        raise


# 保存两个表单到Excel
def saveTwosheettoExcel(data1, data2, filepathname, sheetname1, sheetname2):
    dataframe1 = pd.DataFrame(data1)
    dataframe2 = pd.DataFrame(data2)
    with pd.ExcelWriter(filepathname) as writer:
        dataframe1.to_excel(writer, sheet_name=sheetname1)
        dataframe2.to_excel(writer, sheet_name=sheetname2)


# 计算文件夹内所有Excel内热流值
# 返回总热流值，总热流均值
def getAllflux(filepathNames, outWidth=Width, outLength=Length):
    """
    计算多个Excel文件中的热流值总和和均值，增强了对大型矩阵数据的处理能力
    
    参数:
    filepathNames: Excel文件路径列表
    outWidth: 输出矩阵的宽度
    outLength: 输出矩阵的长度
    
    返回:
    flux_sum: 热流值总和矩阵
    flux_mean: 热流值均值矩阵
    """
    try:
        # 初始化结果矩阵
        flux_sum = np.zeros((outWidth, outLength), dtype=np.float32)
        total_n = 0
        valid_files = 0
        
        print(f"开始处理 {len(filepathNames)} 个Excel文件...")
        
        for i, filepath in enumerate(filepathNames):
            total_n += 1
            print(f"处理文件 {i+1}/{len(filepathNames)}: {os.path.basename(filepath)}")
            
            # 读取Excel文件中的数据
            try:
                df_flux = readFromExcel(filepath, title=None)
                
                # 检查数据是否有效
                if df_flux.size == 0:
                    print(f"警告: 文件 {os.path.basename(filepath)} 中没有有效数据，已跳过")
                    continue
                
                # 处理不同形状的数据
                if len(df_flux.shape) == 1:
                    print(f"注意: 文件 {os.path.basename(filepath)} 返回一维数据，尝试reshape为二维矩阵")
                    # 尝试重塑为二维矩阵
                    try:
                        # 计算最接近outWidth和outLength的重塑尺寸
                        data_size = len(df_flux)
                        
                        # 方案1: 如果数据量与目标尺寸接近，尝试直接重塑
                        if abs(data_size - outWidth*outLength) < data_size * 0.1:  # 误差小于10%
                            print(f"尝试直接重塑为 ({outWidth}, {outLength})")
                            df_flux_2d = df_flux[:outWidth*outLength].reshape(outWidth, outLength)
                        else:
                            # 方案2: 计算最接近的矩形尺寸
                            print(f"尝试计算最佳重塑尺寸")
                            # 计算最接近平方根的整数
                            rows = int(np.sqrt(data_size))
                            cols = (data_size + rows - 1) // rows  # 向上取整确保所有数据都能放下
                            
                            # 截取数据以匹配计算的尺寸
                            df_flux_trimmed = df_flux[:rows*cols]
                            df_flux_2d = df_flux_trimmed.reshape(rows, cols)
                            
                            # 如果重塑后的尺寸与目标尺寸不同，进行缩放
                            if rows != outWidth or cols != outLength:
                                print(f"重塑后尺寸 ({rows}, {cols}) 与目标尺寸 ({outWidth}, {outLength}) 不匹配，进行缩放")
                                df_flux_2d = cv2.resize(df_flux_2d, (outLength, outWidth), interpolation=cv2.INTER_LINEAR)
                    except Exception as e:
                        print(f"重塑数据失败: {str(e)}")
                        print("尝试备选方案: 创建与目标尺寸匹配的矩阵并填充数据")
                        # 备选方案: 创建目标尺寸的矩阵并尽可能填充数据
                        df_flux_2d = np.zeros((outWidth, outLength), dtype=np.float32)
                        # 计算可以填充的数据量
                        fill_size = min(len(df_flux), outWidth*outLength)
                        # 填充数据到矩阵中
                        df_flux_2d.flat[:fill_size] = df_flux[:fill_size]
                else:
                    # 已经是多维数据，确保是二维
                    if len(df_flux.shape) > 2:
                        print(f"警告: 文件 {os.path.basename(filepath)} 返回 {len(df_flux.shape)} 维数据，将使用前两维")
                        df_flux_2d = df_flux[:, :outLength]
                    else:
                        df_flux_2d = df_flux
                    
                    # 检查尺寸是否匹配，如果不匹配则调整
                    if df_flux_2d.shape[0] != outWidth or df_flux_2d.shape[1] != outLength:
                        print(f"调整数据尺寸从 {df_flux_2d.shape} 到 ({outWidth}, {outLength})")
                        df_flux_2d = cv2.resize(df_flux_2d, (outLength, outWidth), interpolation=cv2.INTER_LINEAR)
                
                # 过滤异常值（例如-182.15这样的异常值）
                valid_mask = df_flux_2d > -100  # 假设热流值不会低于-100
                valid_count = np.sum(valid_mask)
                total_count = df_flux_2d.size
                
                if valid_count < total_count:
                    print(f"过滤掉 {total_count - valid_count} 个异常值")
                    # 将异常值替换为有效区域的平均值
                    mean_valid = np.mean(df_flux_2d[valid_mask])
                    df_flux_2d[~valid_mask] = mean_valid
                
                # 累加热流值
                flux_sum += df_flux_2d
                valid_files += 1
                
                # 打印进度信息而不是整个矩阵
                print(f"  数据形状: {df_flux_2d.shape}, 数据范围: [{np.min(df_flux_2d):.2f}, {np.max(df_flux_2d):.2f}]")
                print(f"  累计处理: {valid_files} 个有效文件")
                
            except Exception as e:
                print(f"处理文件 {os.path.basename(filepath)} 时出错: {str(e)}")
                continue
        
        # 计算平均值
        if valid_files > 0:
            flux_mean = flux_sum / valid_files
            print(f"成功处理 {valid_files} 个有效文件，计算平均值")
        else:
            print("警告: 没有成功处理任何有效文件，返回零矩阵")
            flux_mean = flux_sum  # 仍然是零矩阵
        
        return flux_sum, flux_mean
        
    except Exception as e:
        print(f"getAllflux函数执行错误: {str(e)}")
        # 返回零矩阵以避免程序崩溃
        return np.zeros((outWidth, outLength), dtype=np.float32), np.zeros((outWidth, outLength), dtype=np.float32)


# 计算热流参数
# 返回热流功率，热流均值，热络最大值，热流峰值坐标
def calFluxPara(flux, f, outWidth=Width, outLength=Length):
    """
    计算热流参数，增强了对大型矩阵数据的处理能力和异常值处理
    
    参数:
    flux: 热流数据矩阵，支持一维或二维数组
    f: 比例因子
    outWidth: 输出矩阵宽度
    outLength: 输出矩阵长度
    
    返回:
    flux_power: 总热流功率 (kW)
    flux_ave: 平均热流密度 (kW/m²)
    flux_max: 最大热流密度 (kW/m²)
    x_peak: 峰值x坐标
    y_peak: 峰值y坐标
    """
    try:
        # 数据验证
        if not isinstance(flux, np.ndarray):
            print(f"警告: 输入数据不是NumPy数组，尝试转换")
            try:
                flux = np.array(flux, dtype=np.float32)
            except Exception as e:
                print(f"转换数据失败: {str(e)}")
                raise ValueError(f"无法将输入数据转换为NumPy数组: {str(e)}")
        
        # 复制数据以避免修改原始数据
        flux_copy = np.copy(flux).astype(np.float32)
        
        # 异常值处理
        # 1. 过滤极小值（如Excel中的-182.15等异常值）
        min_valid_value = -100.0  # 假设热流值不会低于-100
        invalid_mask = flux_copy < min_valid_value
        invalid_count = np.sum(invalid_mask)
        
        if invalid_count > 0:
            print(f"发现并处理 {invalid_count} 个异常极小值")
            # 将异常值替换为0
            flux_copy[invalid_mask] = 0
        
        # 2. 处理NaN和无穷大值
        nan_inf_mask = np.isnan(flux_copy) | np.isinf(flux_copy)
        nan_inf_count = np.sum(nan_inf_mask)
        
        if nan_inf_count > 0:
            print(f"发现并处理 {nan_inf_count} 个无效值(NaN或无穷大)")
            flux_copy[nan_inf_mask] = 0
        
        # 求取能流峰值与位置
        if len(flux_copy.shape) == 1:
            # 一维数组情况
            print(f"处理一维热流数据，长度: {len(flux_copy)}")
            
            # 检查是否有有效值
            valid_mask = flux_copy > 0
            if not np.any(valid_mask):
                print("警告: 一维热流数据中没有有效值")
                return 0.0, 0.0, 0.0, 0, 0
            
            flux_max = np.max(flux_copy)
            position = int(np.argmax(flux_copy))
            # 对于一维数组，设置默认峰值坐标
            x_peak = position
            y_peak = 0
            # 求取能流密度平均值（只考虑有效值）
            sum_all = np.sum(flux_copy)
            n_all = len(flux_copy)  # 统计所有像素
            flux_ave = sum_all / n_all if n_all > 0 else 0
            real_length = f * len(flux_copy)  # 实际长度
            real_width = f * 1  # 对于一维数据，宽度设为1
            # 求取朗泊靶接收总功率
            flux_power = flux_ave * real_length * real_width  # kW
            
        else:
            # 二维数组情况
            raw, column = flux_copy.shape  # 获取矩阵的行数和列数
            print(f"处理二维热流数据，形状: ({raw}, {column})")
            
            # 检查是否有有效值
            valid_mask = flux_copy > 0
            if not np.any(valid_mask):
                print("警告: 二维热流数据中没有有效值")
                return 0.0, 0.0, 0.0, 0, 0
            
            # 计算最大值和位置
            flux_max = np.max(flux_copy)
            position = int(np.argmax(flux_copy))
            y_peak, x_peak = divmod(position, column)
            
            # 求取能流密度平均值
            sum_all = np.sum(flux_copy)
            
            # 使用实际数据尺寸进行计算，而不是outWidth和outLength
            # 这避免了形状为(1000, 1000)等大型矩阵的计算错误
            n_all = raw * column  # 统计所有像素
            flux_ave = sum_all / n_all if n_all > 0 else 0
            
            # 使用实际数据尺寸计算物理尺寸
            real_length = f * column  # 实际长度
            real_width = f * raw  # 实际宽度
            
            # 求取朗泊靶接收总功率
            flux_power = flux_ave * real_length * real_width  # kW
        
        # 输出计算结果摘要
        print(f"热流参数计算完成!")
        print(f"  - 热流功率: {flux_power:.2f} kW")
        print(f"  - 平均热流密度: {flux_ave:.2f} kW/m²")
        print(f"  - 最大热流密度: {flux_max:.2f} kW/m²")
        print(f"  - 峰值位置: (x={x_peak}, y={y_peak})")
        print(f"  - 数据形状: {flux_copy.shape}")
        
        return flux_power, flux_ave, flux_max, x_peak, y_peak
        
    except Exception as e:
        print(f"计算热流参数时出错: {str(e)}")
        import traceback
        traceback.print_exc()  # 打印详细错误栈
        # 返回默认值以避免程序崩溃
        return 0.0, 0.0, 0.0, 0, 0


# 计算截断区域不均匀性
def getNonUniformity(maxIrr, minIrr):
    NonUniformity = (maxIrr - minIrr)/(maxIrr + minIrr)
    return NonUniformity

def getmaxvalue(value1, value2):
    if value1 >= value2:
        maxvalue = value1
    else:
        maxvalue = value2
    return maxvalue

def getminvalue(value1, value2):
    if value1 <= value2:
        minvalue = value1
    else:
        minvalue = value2
    return minvalue

# 计算圆形截断参数
# 输入总热流功率 热流 截断中心坐标（x_cut, y_cut） 截断直径 mm 比例因子 时间t默认为1s
# 返回截断因子，截断平均热流，截断热流功率
def calCircleCutFluxPara(flux, flux_power, x_cut, y_cut, real_tf_d, f, t=1, outWidth=Width, outLength=Length):
    # 求取能流峰值与位置
    sum_tf = 0  # 统计圆内能流密度值总和
    n_tf = 0  # 统计次数
    maxflux_tf = 0
    minflux_tf = 1000000
    real_tf_r = real_tf_d / 2000  # m
    gray_tf_r = int(real_tf_r/f)  # pixel
    warning = ''
    flag = False
    tf, fluxpower_ave_tf, fluxpower_tf = 0, 0, 0
    NonUniformity = 0

    # 根据输入数据维度创建不同形状的返回数组
    if len(flux.shape) == 1:
        fluxcir = np.zeros_like(flux, dtype=np.float32)
        cirFluxPower = np.zeros_like(flux, dtype=np.float32)
        # 一维数组处理 - 只考虑x坐标
        if (gray_tf_r - x_cut > 0) | (x_cut + gray_tf_r > len(flux)):
            warning = '请重新输入截断中心坐标和截断直径'
            flag = True
        else:
            for j in range(int(x_cut-gray_tf_r), int(x_cut + gray_tf_r)):   # x
                if (j - x_cut)**2 <= gray_tf_r**2:   # 简化为一维情况下的圆形截断
                    fluxcir[j] = flux[j]
                    sum_tf += flux[j]
                    n_tf += 1
                    maxflux_tf = getmaxvalue(maxflux_tf, flux[j])
                    minflux_tf = getminvalue(minflux_tf, flux[j])
            if n_tf > 0:
                NonUniformity = getNonUniformity(maxflux_tf, minflux_tf)
                flux_ave_tf = sum_tf / n_tf  # 图片截取内能流密度平均值 kW/m2
                flux_tf = np.pi * flux_ave_tf * real_tf_r**2  # 截断半径内总功率 kW
                tf = flux_tf / flux_power  # 截断因子

                cirFluxPower = fluxcir * t  # kJ/m2  t 时间 1s
                fluxpower_ave_tf = flux_ave_tf * t  # 图片截取内能流功率平均值 kJ/m2
                fluxpower_tf = np.pi * fluxpower_ave_tf * real_tf_r ** 2  # 截断总功率 kJ
            else:
                warning = '截断区域内无有效数据'
                flag = True
    else:
        fluxcir = np.zeros((outWidth, outLength), dtype=np.float32)
        cirFluxPower = np.zeros((outWidth, outLength), dtype=np.float32)
        if (gray_tf_r - y_cut > 0) | (gray_tf_r - x_cut > 0) | \
                (gray_tf_r + y_cut > outWidth) | (x_cut + gray_tf_r > outLength):
            warning = '请重新输入截断中心坐标和截断直径'
            flag = True
        else:
            for i in range(int(y_cut-gray_tf_r), int(y_cut + gray_tf_r)):   # y
                for j in range(int(x_cut-gray_tf_r), int(x_cut + gray_tf_r)):   # x
                    if (i - y_cut) ** 2 + (j - x_cut)**2 <= gray_tf_r**2:   # 求能流计截断效率内的平均能流
                        fluxcir[i, j] = flux[i, j]
                        sum_tf += flux[i, j]
                        n_tf += 1
                        maxflux_tf = getmaxvalue(maxflux_tf, flux[i, j])
                        minflux_tf = getminvalue(minflux_tf, flux[i, j])
            if n_tf > 0:
                NonUniformity = getNonUniformity(maxflux_tf, minflux_tf)
                flux_ave_tf = sum_tf / n_tf  # 图片截取内能流密度平均值 kW/m2
                flux_tf = np.pi * flux_ave_tf * real_tf_r**2  # 截断半径内总功率 kW
                tf = flux_tf / flux_power  # 截断因子

                cirFluxPower = fluxcir * t  # kJ/m2  t 时间 1s
                fluxpower_ave_tf = flux_ave_tf * t  # 图片截取内能流功率平均值 kJ/m2
                fluxpower_tf = np.pi * fluxpower_ave_tf * real_tf_r ** 2  # 截断总功率 kJ
            else:
                warning = '截断区域内无有效数据'
                flag = True
    return tf, fluxpower_ave_tf, fluxpower_tf, fluxcir, cirFluxPower, warning, flag, NonUniformity


# 截取矩形区域参数  比例因子f 时间t默认为1s
def calRectCutFluxPara(flux, flux_power, yLeftTop, yLeftBottom, 
                       xLeftTop, xRightTop, f, t=1, outWidth=Width, outLength=Length):
    warning = ''
    flag = False
    tf, fluxpower_ave_tf, fluxpower_tf, mark_l, mark_w = 0, 0, 0, 0, 0
    NonUniformity = 0

    # 根据输入数据维度创建不同形状的返回数组
    if len(flux.shape) == 1:
        RcctFlux = np.zeros_like(flux, dtype=np.float32)
        RectFluxPower = np.zeros_like(flux, dtype=np.float32)
        # 一维数组处理 - 只考虑x坐标
        if (xLeftTop > len(flux)-1) | (xRightTop > len(flux)-1) | (xLeftTop < 0) | (xRightTop < 0):
            warning = '请重新输入坐标参数'
            flag = True
        else:
            # 确保xLeftTop < xRightTop
            if xLeftTop > xRightTop:
                xLeftTop, xRightTop = xRightTop, xLeftTop
            
            # 检查截取区域是否为空
            if xLeftTop >= xRightTop:
                warning = '截取区域为空，请确保x坐标正确'
                flag = True
            else:
                try:
                    lengthX = int(abs(xRightTop - xLeftTop))
                    # 对于一维数据，y方向设置为1
                    lengthY = 1
                    
                    cut_flux = flux[int(xLeftTop): int(xRightTop)]
                    if cut_flux.size == 0:
                        warning = '截取区域无效'
                        flag = True
                    else:
                        RcctFlux[int(xLeftTop): int(xRightTop)] = cut_flux  # kW/m2
                        fluxMean = np.mean(cut_flux)
                        fluxMax = np.max(cut_flux)
                        fluxMin = np.min(cut_flux)
                        NonUniformity = getNonUniformity(fluxMax, fluxMin)
                        flux_tf = fluxMean * (lengthX * f) * (lengthY * f)  # kW
                        
                        if flux_power > 0:
                            tf = flux_tf / flux_power
                        else:
                            tf = 0
                            warning = '注意：总热流功率为零'
                        
                        RectFluxPower = RcctFlux * t  # kJ/m2  t 时间 1s
                        fluxpower_ave_tf = fluxMean * t  # kJ/m2
                        fluxpower_tf = flux_tf * t  # kJ
                except Exception as e:
                    warning = f'处理一维数据时出错: {str(e)}'
                    flag = True
    else:
        RcctFlux = np.zeros((outWidth, outLength), dtype=np.float32)
        RectFluxPower = np.zeros((outWidth, outLength), dtype=np.float32)
        if (xLeftTop > outLength) | (yLeftTop > outWidth) | \
                (xRightTop > outLength) | (yLeftBottom > outWidth) | \
                (xLeftTop < 0) | (yLeftTop < 0) | (xRightTop < 0) | (yLeftBottom < 0):
            warning = '坐标超出有效范围，请重新输入'
            flag = True
        else:
            # 确保坐标顺序正确
            y1, y2 = int(yLeftTop), int(yLeftBottom)
            x1, x2 = int(xLeftTop), int(xRightTop)
            
            if y1 > y2:
                y1, y2 = y2, y1
            if x1 > x2:
                x1, x2 = x2, x1
            
            # 检查截取区域是否为空
            if (y2 <= y1) | (x2 <= x1):
                warning = '截取区域为空，请确保矩形对角点坐标正确'
                flag = True
            else:
                try:
                    # 获取截取区域数据
                    cut_flux = flux[y1:y2, x1:x2]
                    
                    # 检查截取区域数据是否有效
                    if cut_flux.size == 0:
                        warning = '截取区域无效，请重新输入坐标参数'
                        flag = True
                    else:
                        lengthX = x2 - x1
                        lengthY = y2 - y1
                        
                        RcctFlux[y1:y2, x1:x2] = cut_flux     # kW/m2
                        
                        # 计算统计值
                        fluxMean = np.mean(cut_flux)
                        fluxMax = np.max(cut_flux)
                        fluxMin = np.min(cut_flux)
                        NonUniformity = getNonUniformity(fluxMax, fluxMin)
                        flux_tf = fluxMean * (lengthX * f) * (lengthY * f)  # kW
                        
                        if flux_power > 0:
                            tf = flux_tf / flux_power
                        else:
                            tf = 0
                            warning = '注意：总热流功率为零'
                        
                        RectFluxPower = RcctFlux * t  # kJ/m2  t 时间 1s
                        fluxpower_ave_tf = fluxMean * t  # kJ/m2
                        fluxpower_tf = flux_tf * t  # kJ
                except Exception as e:
                    warning = f'处理二维数据时出错: {str(e)}'
                    flag = True
    return tf, fluxpower_ave_tf, fluxpower_tf, RcctFlux, RectFluxPower, warning, flag, NonUniformity


def plot1D(flux, real_l, real_w, x_find, y_find):
    try:
        figure, ax = plt.subplots()
        
        # 检查flux是否为有效数组
        if flux is None or flux.size == 0:
            print("错误: 输入的热流数据为空或无效")
            return None, None
        
        # 检查flux数组的维度，处理一维和二维情况
        if len(flux.shape) == 1:
            # 一维数组情况
            # 确保real_l和flux有相同的长度
            if len(real_l) == len(flux):
                plt.plot(real_l, flux, 'b', label='1D Data')
            else:
                # 如果长度不匹配，创建适合flux长度的x轴
                x_axis = np.linspace(np.min(real_l), np.max(real_l), len(flux)) if len(real_l) > 0 else np.arange(len(flux))
                plt.plot(x_axis, flux, 'b', label='1D Data')
            flux_l = flux.copy()
            flux_w = flux.copy()
        else:
            # 二维数组情况
            # 添加索引边界检查，避免越界错误
            height, width = flux.shape
            
            # 确保y_find在有效范围内（注意数组索引从0开始）
            if y_find >= height or y_find < 0:
                print(f"警告: y_find={y_find}超出数组范围[0,{height-1}]，将使用边界值")
                # 使用最近的有效边界值
                y_find = max(0, min(y_find, height - 1))
            
            # 确保x_find在有效范围内（注意数组索引从0开始）
            if x_find >= width or x_find < 0:
                print(f"警告: x_find={x_find}超出数组范围[0,{width-1}]，将使用边界值")
                # 使用最近的有效边界值
                x_find = max(0, min(x_find, width - 1))
            
            flux_l = flux[y_find, :].copy()
            # 确保real_l和flux_l有相同的长度
            if len(real_l) == len(flux_l):
                plt.plot(real_l, flux_l, 'b', label='Horizontal')  # 水平
            else:
                # 如果长度不匹配，创建适合flux_l长度的x轴
                x_axis = np.linspace(np.min(real_l), np.max(real_l), len(flux_l)) if len(real_l) > 0 else np.arange(len(flux_l))
                plt.plot(x_axis, flux_l, 'b', label='Horizontal')  # 水平
                
            flux_w = flux[:, x_find].copy()
            flux_w = np.transpose(flux_w)
            # 确保real_w和flux_w有相同的长度
            if len(real_w) == len(flux_w):
                plt.plot(real_w, flux_w, 'r', label='Vertical')  # 垂直
            else:
                # 如果长度不匹配，创建适合flux_w长度的x轴
                x_axis = np.linspace(np.min(real_w), np.max(real_w), len(flux_w)) if len(real_w) > 0 else np.arange(len(flux_w))
                plt.plot(x_axis, flux_w, 'r', label='Vertical')  # 垂直
        
        # 设置坐标刻度值的大小以及刻度值的字体
        plt.tick_params(labelsize=15)
        labels = ax.get_xticklabels() + ax.get_yticklabels()
        [label.set_fontname('Times New Roman') for label in labels]

        plt.xlabel('Length(m)',  fontname='Times New Roman', fontsize=15)
        plt.ylabel('Solar flux density(kW/$\mathregular{m^2}$)',  fontname='Times New Roman', fontsize=15)
        plt.legend(loc='upper right', prop={'family': 'Times New Roman', 'weight': 'normal', 'size': 15})
        plt.title('1D')
        plt.show()
        
        return flux_l, flux_w
        
    except Exception as e:
        print(f"plot1D函数执行错误: {str(e)}")
        return None, None


def plot2D(flux, real_l, real_w, pt1=(0, 0), pt2=(0, 0), center=(0, 0),
           radius=0, flag=0, name='The map of solar flux density(kW/$\mathregular{m^2}$)'):
    # 画能流计坐标处横纵峰值图
    # 画等值云图
    #  关于x轴镜像，翻转图形
    figure, ax = plt.subplots()
    
    # 检查flux的维度，如果是1D则提示用户
    if len(flux.shape) == 1:
        print("Warning: Input flux is 1D, which may cause visualization issues. 2D data is recommended.")

    # 画矩形flag为1，画圆形flag为2
    # if flag == 1:
    #     flux = cv2.rectangle(flux, pt1, pt2, (0, 0, 0), 10)
    # elif flag == 2:
    #     flux = cv2.circle(flux, center, radius, (0, 0, 0), 10)
    # else:
    #     flux = flux

    # C = plt.contour(real_l, real_w, np.flipud(flux), colors='black', linewidths=1)
    cset = plt.contourf(real_l, real_w, np.flipud(flux), cmap=plt.cm.get_cmap('jet'))
    # plt.clabel(C, inline=True, fontsize=15, fmt='%1.0f')  # 添加等高线数值

    # 设置坐标刻度值的大小以及刻度值的字体
    plt.tick_params(labelsize=15)
    labels = ax.get_xticklabels() + ax.get_yticklabels()
    [label.set_fontname('Times New Roman') for label in labels]

    plt.title(name, fontname='Times New Roman', fontsize=15)
    plt.xlabel('Length(m)', fontname='Times New Roman', fontsize=15)
    plt.ylabel('Width(m)', fontname='Times New Roman', fontsize=15)
    # plt.xlim(-0.1, 0.1)
    # plt.ylim(-0.1, 0.1)
    cbar = plt.colorbar(cset)
    cbar.ax.tick_params(labelsize=15)  # 设置色标刻度字体大小
    cbar_labels = cbar.ax.get_yticklabels()
    [label.set_fontname('Times New Roman') for label in cbar_labels]

    # 设置colorbar的标签字体及其大小
    # cbar.set_label('Solar flux density', fontdict={'family': 'Times New Roman','color': 'darkred', 'weight': 'normal', 'size': 15})
    plt.show()


def plot3D(flux, real_l, real_w):
    try:
        # 检查输入参数有效性
        if flux is None or flux.size == 0:
            print("错误: 输入的热流数据为空或无效")
            return
        
        if real_l is None or len(real_l) == 0:
            print("错误: 长度方向坐标数据为空或无效")
            return
        
        if real_w is None or len(real_w) == 0:
            print("错误: 宽度方向坐标数据为空或无效")
            return
        
        # 处理一维数据
        if len(flux.shape) == 1:
            print("信息: 输入的热流数据为1D，正在处理为2D以进行3D绘图")
            
            # 尝试根据real_l和real_w的长度来reshape
            try:
                rows = len(real_w)
                cols = len(real_l)
                
                # 如果real_l和real_w的乘积与一维数组长度匹配，则重塑
                if rows * cols == len(flux):
                    flux = flux.reshape(rows, cols)
                # 如果长度不匹配，但real_l和一维数组长度匹配
                elif cols == len(flux):
                    # 复制数据到宽度方向，创建二维数组
                    flux = np.tile(flux, (rows, 1))
                # 如果长度不匹配，但real_w和一维数组长度匹配
                elif rows == len(flux):
                    # 复制数据到长度方向，创建二维数组
                    flux = np.tile(flux.reshape(-1, 1), (1, cols))
                else:
                    print(f"警告: 无法用给定维度重塑一维数据，原长度={len(flux)}, real_l长度={cols}, real_w长度={rows}")
                    # 使用最佳猜测创建合适的二维数组
                    # 假设一维数据是沿长度方向的，然后在宽度方向上复制
                    flux = np.tile(flux[:cols], (rows, 1))
            except Exception as e:
                print(f"重塑数据时出错: {str(e)}")
                # 创建默认的二维数组以确保绘图正常
                rows = max(1, min(10, len(real_w)))
                cols = max(1, min(10, len(real_l)))
                flux = np.zeros((rows, cols)) + np.mean(flux)
        
        # 确保flux是二维数组
        if len(flux.shape) != 2:
            print("警告: 输入数据不是二维数组，尝试转换")
            # 提取前两个维度或创建默认数组
            if len(flux.shape) > 2:
                flux = flux[:, :]
            else:
                flux = np.array([flux])
        
        # 创建网格数据
        real_l_grid, real_w_grid = np.meshgrid(real_l, real_w)

        # # 创建3D绘图
        # figure = plt.figure()
        # ax = Axes3D(figure)
        # surf = ax.plot_surface(real_l_grid, real_w_grid, flux, cmap=plt.cm.get_cmap('jet'))
        # 创建3D绘图
        plt.style.use('default')
        fig = plt.figure(figsize=(10, 7))
        ax = fig.add_subplot(111, projection='3d')

        # 绘制3D表面
        surf = ax.plot_surface(real_l_grid, real_w_grid, flux,
                               cmap=cm.jet,
                               edgecolor='k',
                               linewidth=0.5,
                               alpha=0.9)

        # 设置坐标刻度值的大小以及刻度值的字体
        plt.tick_params(labelsize=12)
        labels = ax.get_xticklabels() + ax.get_yticklabels() + ax.get_zticklabels()
        [label.set_fontname('Times New Roman') for label in labels]
        
        # 设置坐标轴标签
        ax.set_xlabel('Length(m)', fontname='Times New Roman', fontsize=12, rotation=15)
        ax.set_ylabel('Width(m)', fontname='Times New Roman', fontsize=12, rotation=-30)
        ax.set_zlabel('Solar flux density(kW/$\mathregular{m^2}$)', fontname='Times New Roman', fontsize=12)
        
        # 添加颜色条
        cbar = plt.colorbar(surf, ax=ax, shrink=0.5, aspect=5)
        cbar.ax.tick_params(labelsize=10)
        cbar_labels = cbar.ax.get_yticklabels()
        [label.set_fontname('Times New Roman') for label in cbar_labels]

        plt.title('3D Solar Flux Visualization', fontname='Times New Roman', fontsize=15)
        plt.tight_layout()
        plt.show()
        
    except Exception as e:
        print(f"plot3D函数执行错误: {str(e)}")
        # 尝试使用简化方法显示3D图，确保程序不会崩溃
        try:
            figure = plt.figure()
            ax = Axes3D(figure)
            ax.set_xlabel('Length(m)', fontname='Times New Roman', fontsize=12)
            ax.set_ylabel('Width(m)', fontname='Times New Roman', fontsize=12)
            ax.set_zlabel('Solar flux density(kW/$\mathregular{m^2}$)', fontname='Times New Roman', fontsize=12)
            plt.title('3D Solar Flux Visualization', fontname='Times New Roman', fontsize=15)
            plt.show()
        except:
            pass


# 单个高斯模型，如果曲线有多个波峰，可以分段拟合
def Gaussian(x, a, u, sig):
    return a*np.exp(-(x - u) ** 2 / (2 * sig ** 2)) / (sig * math.sqrt(2 * math.pi))


# 用n次多项式拟合，数学上可以证明，任意函数都可以表示为多项式形式
def multiFit(x, y, n):
    poly = np.polyfit(x, y, n)
    yvals = np.polyval(poly, x)
    return poly, yvals


def plotGaussian(fluxFitpathname, f):
    dataFlux = readFromExcel(fluxFitpathname,title=None).reshape(-1)
    # 检查数据是否为空
    if len(dataFlux) == 0:
        print("错误: 读取的热流数据为空! 请检查Excel文件是否包含有效数据。")
        # 返回默认值，避免程序崩溃
        return 0, 0, 1
    
    x = np.arange(-f * len(dataFlux)/2, f * len(dataFlux)/2, f)
    y = np.array(dataFlux)

    p0=[max(y), np.mean(x), np.std(y)]
    # 尝试进行高斯拟合
    try:
        popt, pcov = curve_fit(Gaussian, x, y,p0=p0,maxfev=10000)   # p0=[2, 2, 2]
    except Exception as e:
        print(f"高斯拟合失败: {str(e)}")
        # 返回默认值，避免程序崩溃
        return 0, 0, 1
    a = popt[0]
    u = popt[1]
    sig = popt[2]
    yvals = Gaussian(x, a, u, sig)  # 拟合y值
    # 绘图
    figure, ax = plt.subplots()
    plt.plot(x, y, 'g', label='Experimental values')
    plt.plot(x, yvals, 'r', label='Gaussian fitting values')
    # 设置坐标刻度值的大小以及刻度值的字体
    plt.tick_params(labelsize=15)
    labels = ax.get_xticklabels() + ax.get_yticklabels()
    [label.set_fontname('Times New Roman') for label in labels]

    plt.xlabel('Length(m)', fontname='Times New Roman', fontsize=15)
    plt.ylabel('Solar flux density(kW/$\mathregular{m^2}$)', fontname='Times New Roman', fontsize=15)
    plt.legend(loc='upper right', prop={'family': 'Times New Roman', 'weight': 'normal', 'size': 15})  # 指定legend的位置右下角
    plt.title('Gaussian fitting', fontname='Times New Roman', fontsize=15)
    plt.show()
    return a, u, sig


def plotmultiFit(fluxFitpathname, f, n=20):
    try:
        # 使用改进的readFromExcel函数读取数据
        dataFlux = readFromExcel(fluxFitpathname, title=None).reshape(-1)
        
        # 检查数据是否有效
        if len(dataFlux) == 0:
            print("错误: 无法从Excel文件中读取有效数据!")
            return None
        
        # 检查数据中是否有NaN或无穷大值
        if np.isnan(dataFlux).any() or np.isinf(dataFlux).any():
            # 过滤掉无效值
            dataFlux = dataFlux[~np.isnan(dataFlux) & ~np.isinf(dataFlux)]
            print(f"警告: 已过滤掉无效值，剩余数据长度: {len(dataFlux)}")
            
            # 如果过滤后数据太少，无法拟合
            if len(dataFlux) < 3:
                print("错误: 有效数据点太少，无法进行多项式拟合!")
                return None
        
        # 创建x坐标数组
        x = np.arange(-f * len(dataFlux)/2, f * len(dataFlux)/2, f)
        y = np.array(dataFlux)
        
        print(f"读取到的数据长度: {len(y)}, 数据范围: [{min(y):.2f}, {max(y):.2f}]")
        print(f"x坐标范围: [{min(x):.2f}, {max(x):.2f}]")
        
        # 执行多项式拟合
        poly, yvals = multiFit(x, y, n)
        
        # 绘图
        figure, ax = plt.subplots()
        plt.plot(x, y, 'g', label='Experimental values')
        plt.plot(x, yvals, 'r', label='Polynomial fitting values')
        
        # 设置坐标刻度值的大小以及刻度值的字体
        plt.tick_params(labelsize=15)
        labels = ax.get_xticklabels() + ax.get_yticklabels()
        [label.set_fontname('Times New Roman') for label in labels]

        plt.xlabel('Length(m)', fontname='Times New Roman', fontsize=15)
        plt.ylabel('Solar flux density(kW/$\mathregular{m^2}$)', fontname='Times New Roman', fontsize=15)
        plt.legend(loc='upper right', prop={'family': 'Times New Roman', 'weight': 'normal', 'size': 15})  # 指定legend的位置右下角
        plt.title('Polynomial fitting', fontname='Times New Roman', fontsize=15)
        plt.show()
        return poly
    except Exception as e:
        print(f"plotmultiFit函数执行错误: {str(e)}")
        # 提供更详细的错误信息
        import traceback
        traceback.print_exc()
        return None
