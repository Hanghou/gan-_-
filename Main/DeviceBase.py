"""
Keithley 设备基类
提供所有 Keithley 设备的通用功能
"""
import pyvisa
import time


class KeithleyDevice:
    """
    Keithley 设备基类
    所有 Keithley 设备类都应继承此基类
    """
    def __init__(self):
        self.rm = None
        self.smu = None
        self.is_connected = False
        self.device_type = None  # 设备型号（如 '2400', '2500'）
        self.connected_device = None  # 存储当前连接的设备地址
        self._measurement_running = False  # 标记测量是否运行
        self._stop_requested = False  # 停止请求标志

    def _enable_command_logging(self):
        """为当前 VISA 设备开启 SCPI 命令日志打印"""
        if not self.smu:
            return

        # 避免重复包装
        if getattr(self.smu, '_scpi_logging_enabled', False):
            return

        original_write = self.smu.write
        original_query = self.smu.query
        query_in_progress = {'active': False}

        def logged_write(command, *args, **kwargs):
            if not query_in_progress['active']:
                print(f"[SCPI WRITE] {command}")
            return original_write(command, *args, **kwargs)

        def logged_query(command, *args, **kwargs):
            print(f"[SCPI QUERY] {command}")
            query_in_progress['active'] = True
            try:
                result = original_query(command, *args, **kwargs)
            finally:
                query_in_progress['active'] = False
            try:
                preview = result.strip()
            except Exception:
                preview = result
            if isinstance(preview, str) and len(preview) > 200:
                preview = preview[:200] + ' ...'
            print(f"[SCPI RESP ] {preview}")
            return result

        self.smu.write = logged_write
        self.smu.query = logged_query
        self.smu._scpi_logging_enabled = True

    def connected(self, device_address: str) -> bool:
        """
        通过 USB/GPIB 连接到 Keithley 设备
        :param device_address: 设备地址
        :return: 如果连接成功则返回 True，否则返回 False
        """
        try:
            # 如果已连接，先断开
            if self.is_connected:
                self.disconnect()
            
            self.rm = pyvisa.ResourceManager()
            # 直接使用传入的设备地址连接
            self.smu = self.rm.open_resource(device_address, open_timeout=10000)
            self.smu.write_termination = '\n'
            self.smu.read_termination = '\n'
            # 开启 SCPI 命令日志
            self._enable_command_logging()
            # 设置读写超时
            self.smu.timeout = 5000  # 5秒超时
            
            # 验证设备
            idn = self.smu.query("*IDN?").strip()
            print(f"设备信息：{idn}")
            
            # 子类应该验证设备型号
            if not self._verify_device(idn):
                raise Exception(f"设备型号不匹配，期望 {self.device_type}，实际 {idn}")
            
            # 初始化设备
            self.smu.write("*RST")  # 重置设备
            time.sleep(0.5)
            
            self.is_connected = True
            self.connected_device = device_address
            print(f"成功连接到设备：{device_address}")
            return True
            
        except Exception as e:
            print(f"连接设备时发生错误: {e}")
            self.is_connected = False
            # 确保资源被正确关闭
            try:
                if hasattr(self, 'smu') and self.smu:
                    self.smu.close()
                if hasattr(self, 'rm') and self.rm:
                    self.rm.close()
            except Exception as close_e:
                print(f"关闭资源时发生错误: {close_e}")
            return False

    def disconnect(self):
        """
        断开与设备的连接
        """
        try:
            if hasattr(self, 'smu') and self.smu:
                if self.is_connected:
                    try:
                        self.smu.write(":OUTP OFF")
                    except Exception as e:
                        print(f"关闭输出时发生错误: {e}")
                self.smu.close()
                print("设备连接已断开。")
        except Exception as e:
            print(f"关闭SMU时发生错误: {e}")

        try:
            if hasattr(self, 'rm') and self.rm:
                self.rm.close()
        except Exception as e:
            print(f"关闭资源管理器时发生错误: {e}")

        # 重置状态
        self.is_connected = False
        self.connected_device = None
        self.smu = None
        self.rm = None

    def send_command(self, command: str):
        """
        发送命令到设备
        :param command: SCPI 命令
        """
        if not self.is_connected:
            raise Exception('设备未连接')
        try:
            self.smu.write(command)
        except Exception as e:
            print(f"发送命令失败: {command}, 错误: {e}")
            raise

    def query_command(self, command: str) -> str:
        """
        发送查询命令并返回结果
        :param command: SCPI 查询命令
        :return: 设备响应
        """
        if not self.is_connected:
            raise Exception('设备未连接')
        try:
            return self.smu.query(command).strip()
        except Exception as e:
            print(f"查询命令失败: {command}, 错误: {e}")
            raise

    def get_device_id(self) -> str:
        """
        获取设备标识信息
        :return: 设备 ID 字符串
        """
        return self.query_command("*IDN?")

    def reset_device(self):
        """
        重置设备到默认状态
        """
        self.send_command("*RST")
        time.sleep(0.5)

    def get_error(self) -> str:
        """
        获取设备错误信息
        :return: 错误信息字符串
        """
        return self.query_command("SYST:ERR?")

    def clear_error(self):
        """
        清除设备错误队列
        """
        self.send_command("*CLS")

    def stop_measurement(self):
        """
        强制停止当前测量（硬停止）
        """
        self._measurement_running = False
        self._stop_requested = True
        if self.is_connected and self.smu:
            try:
                self.smu.write(":ABORT")
                self.smu.write(":OUTP OFF")
                print("设备已强制终止测量并关闭输出")
            except Exception as e:
                print(f"发送停止命令失败: {e}")

    def request_stop(self):
        """请求在当前段/当前次读取完成后安全停止（软停止）"""
        self._stop_requested = True
        print("已请求安全停止：等待当前段/当前次测量完成后退出")

    def _verify_device(self, idn: str) -> bool:
        """
        验证设备型号（子类应重写此方法）
        :param idn: 设备 ID 字符串
        :return: 如果设备型号匹配返回 True
        """
        # 基类默认返回 True，子类应该实现具体的验证逻辑
        return True

    def _cleanup_measurement_state(self):
        """
        清理测量残留状态，为下次测量做准备
        """
        self._measurement_running = False
        self._stop_requested = False
        print("测量状态已清理，准备下次测量")
