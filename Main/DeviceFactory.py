"""
Keithley 设备工厂
根据设备型号自动创建对应的设备实例
"""
import pyvisa


class KeithleyDeviceFactory:
    """
    设备工厂类
    根据设备地址自动识别型号并创建对应的设备实例
    """
    
    @staticmethod
    def detect_device_model(device_address: str) -> str:
        """
        检测设备型号
        :param device_address: 设备地址
        :return: 设备型号字符串（如 '2400', '2500'）
        """
        try:
            rm = pyvisa.ResourceManager()
            device = rm.open_resource(device_address, open_timeout=5000)
            device.write_termination = '\n'
            device.read_termination = '\n'
            device.timeout = 3000
            
            # 查询设备标识
            idn = device.query("*IDN?").strip()
            print(f"检测到设备: {idn}")
            
            # 关闭临时连接
            device.close()
            rm.close()
            
            # 解析型号
            if "2400" in idn:
                return "2400"
            elif "2500" in idn or "DMM6500" in idn:
                return "2500"
            else:
                return "UNKNOWN"
                
        except Exception as e:
            print(f"检测设备型号失败: {e}")
            return "UNKNOWN"
    
    @staticmethod
    def create_device(device_address: str):
        """
        创建设备实例
        :param device_address: 设备地址
        :return: 设备实例（Keithley2400 或 Keithley2500）
        """
        # 检测设备型号
        model = KeithleyDeviceFactory.detect_device_model(device_address)
        
        if model == "2400":
            from Main.Device2400 import Keithley2400
            print("创建 Keithley 2400 源表实例")
            return Keithley2400()
        elif model == "2500":
            from Main.Device2500 import Keithley2500
            print("创建 Keithley 2500 万用表实例")
            return Keithley2500()
        else:
            raise ValueError(f"不支持的设备型号，设备地址: {device_address}")
    
    @staticmethod
    def scan_devices() -> list:
        """
        扫描所有可用的 Keithley 设备
        :return: 设备信息列表，每个元素包含 {'address': str, 'model': str, 'idn': str}
        """
        devices = []
        try:
            rm = pyvisa.ResourceManager()
            resources = rm.list_resources()
            
            for address in resources:
                try:
                    device = rm.open_resource(address, open_timeout=2000)
                    device.write_termination = '\n'
                    device.read_termination = '\n'
                    device.timeout = 2000
                    
                    # 查询设备标识
                    idn = device.query("*IDN?").strip()
                    
                    # 判断是否为 Keithley 设备
                    if "KEITHLEY" in idn.upper() or "KEYSIGHT" in idn.upper():
                        model = "UNKNOWN"
                        if "2400" in idn:
                            model = "2400"
                        elif "2500" in idn or "DMM6500" in idn:
                            model = "2500"
                        
                        devices.append({
                            'address': address,
                            'model': model,
                            'idn': idn
                        })
                        print(f"发现设备: {model} at {address}")
                    
                    device.close()
                    
                except Exception as e:
                    # 跳过无法访问的设备
                    continue
            
            rm.close()
            
        except Exception as e:
            print(f"扫描设备失败: {e}")
        
        return devices
