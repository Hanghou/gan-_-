"""
Keithley 2500 万用表设备类
实现万用表的所有测量功能
"""
import time
import threading
from PyQt5.QtCore import QObject, pyqtSignal
from Main.DeviceBase import KeithleyDevice


class Keithley2500(KeithleyDevice):
    """
    Keithley 2500 万用表类
    支持多种测量功能：DC/AC电压、DC/AC电流、电阻、电容、频率等
    """
    def __init__(self):
        super().__init__()
        self.device_type = '2500'
        self.measurement_functions = {
            'VOLT:DC': 'DC 电压',
            'VOLT:AC': 'AC 电压',
            'CURR:DC': 'DC 电流',
            'CURR:AC': 'AC 电流',
            'RES': '2线电阻',
            'FRES': '4线电阻',
            'CAP': '电容',
            'FREQ': '频率',
            'PER': '周期',
            'DIODE': '二极管',
            'CONT': '连续性'
        }
        self.measurement_settings = {
            'function': 'VOLT:DC',
            'range_auto': True,
            'nplc': 1,
            'delay': 0.0,
            'count': 1
        }

    def _verify_device(self, idn: str) -> bool:
        """
        验证设备是否为 Keithley 2500 系列
        """
        if "2500" not in idn and "DMM6500" not in idn:
            print(f"警告：连接的设备不是Keithley 2500，设备信息：{idn}")
            return False
        return True

    def configure_measurement(self, function, range_auto=True, range_value=None, nplc=1, delay=0.0, count=1, **kwargs):
        """
        配置测量参数
        :param function: 测量功能（如 'VOLT:DC', 'CURR:DC', 'RES' 等）
        :param range_auto: 是否自动量程
        :param range_value: 手动量程值（当 range_auto=False 时使用）
        :param nplc: 积分时间（电源线周期数）
        :param delay: 测量延迟时间（秒）
        :param count: 测量次数
        :param kwargs: 其他特殊参数（如二极管电压、连续性阈值等）
        """
        if not self.is_connected:
            raise Exception('设备未连接')
        
        self.measurement_settings = {
            'function': function,
            'range_auto': range_auto,
            'range_value': range_value,
            'nplc': nplc,
            'delay': delay,
            'count': count,
            **kwargs
        }
        
        print(f"配置测量功能: {self.measurement_functions.get(function, function)}")
        print(f"量程: {'自动' if range_auto else range_value}, NPLC: {nplc}, 延迟: {delay}s, 次数: {count}")

    def measure_voltage_dc(self, range_auto=True, range_value=None, nplc=1):
        """
        测量直流电压
        :param range_auto: 是否自动量程
        :param range_value: 手动量程值（如 '10 V'）
        :param nplc: 积分时间
        :return: 电压值（V）
        """
        if not self.is_connected:
            raise Exception('设备未连接')
        
        try:
            if range_auto:
                self.send_command('SENS:VOLT:DC:RANGE:AUTO ON')
            else:
                # 解析量程值（如 '10 V' -> 10）
                range_num = self._parse_range_value(range_value)
                self.send_command('SENS:VOLT:DC:RANGE:AUTO OFF')
                self.send_command(f'SENS:VOLT:DC:RANGE {range_num}')
            self.send_command(f'SENS:VOLT:DC:NPLC {nplc}')
            result = self.query_command('MEAS:VOLT:DC?')
            return float(result)
        except Exception as e:
            print(f"测量 DC 电压失败: {e}")
            raise

    def measure_voltage_ac(self, range_auto=True, range_value=None, nplc=1):
        """
        测量交流电压
        :param range_auto: 是否自动量程
        :param range_value: 手动量程值
        :param nplc: 积分时间
        :return: 电压值（V）
        """
        if not self.is_connected:
            raise Exception('设备未连接')
        
        try:
            if range_auto:
                self.send_command('SENS:VOLT:AC:RANGE:AUTO ON')
            else:
                range_num = self._parse_range_value(range_value)
                self.send_command('SENS:VOLT:AC:RANGE:AUTO OFF')
                self.send_command(f'SENS:VOLT:AC:RANGE {range_num}')
            self.send_command(f'SENS:VOLT:AC:NPLC {nplc}')
            result = self.query_command('MEAS:VOLT:AC?')
            return float(result)
        except Exception as e:
            print(f"测量 AC 电压失败: {e}")
            raise

    def measure_current_dc(self, range_auto=True, range_value=None, nplc=1):
        """
        测量直流电流
        :param range_auto: 是否自动量程
        :param range_value: 手动量程值
        :param nplc: 积分时间
        :return: 电流值（A）
        """
        if not self.is_connected:
            raise Exception('设备未连接')
        
        try:
            if range_auto:
                self.send_command('SENS:CURR:DC:RANGE:AUTO ON')
            else:
                range_num = self._parse_range_value(range_value)
                self.send_command('SENS:CURR:DC:RANGE:AUTO OFF')
                self.send_command(f'SENS:CURR:DC:RANGE {range_num}')
            self.send_command(f'SENS:CURR:DC:NPLC {nplc}')
            result = self.query_command('MEAS:CURR:DC?')
            return float(result)
        except Exception as e:
            print(f"测量 DC 电流失败: {e}")
            raise

    def measure_current_ac(self, range_auto=True, range_value=None, nplc=1):
        """
        测量交流电流
        :param range_auto: 是否自动量程
        :param range_value: 手动量程值
        :param nplc: 积分时间
        :return: 电流值（A）
        """
        if not self.is_connected:
            raise Exception('设备未连接')
        
        try:
            if range_auto:
                self.send_command('SENS:CURR:AC:RANGE:AUTO ON')
            else:
                range_num = self._parse_range_value(range_value)
                self.send_command('SENS:CURR:AC:RANGE:AUTO OFF')
                self.send_command(f'SENS:CURR:AC:RANGE {range_num}')
            self.send_command(f'SENS:CURR:AC:NPLC {nplc}')
            result = self.query_command('MEAS:CURR:AC?')
            return float(result)
        except Exception as e:
            print(f"测量 AC 电流失败: {e}")
            raise

    def measure_resistance(self, range_auto=True, range_value=None, nplc=1):
        """
        测量电阻（2线）
        :param range_auto: 是否自动量程
        :param range_value: 手动量程值
        :param nplc: 积分时间
        :return: 电阻值（Ω）
        """
        if not self.is_connected:
            raise Exception('设备未连接')
        
        try:
            if range_auto:
                self.send_command('SENS:RES:RANGE:AUTO ON')
            else:
                range_num = self._parse_range_value(range_value)
                self.send_command('SENS:RES:RANGE:AUTO OFF')
                self.send_command(f'SENS:RES:RANGE {range_num}')
            self.send_command(f'SENS:RES:NPLC {nplc}')
            result = self.query_command('MEAS:RES?')
            return float(result)
        except Exception as e:
            print(f"测量电阻失败: {e}")
            raise

    def measure_four_wire_resistance(self, range_auto=True, range_value=None, nplc=1):
        """
        测量4线电阻
        :param range_auto: 是否自动量程
        :param range_value: 手动量程值
        :param nplc: 积分时间
        :return: 电阻值（Ω）
        """
        if not self.is_connected:
            raise Exception('设备未连接')
        
        try:
            if range_auto:
                self.send_command('SENS:FRES:RANGE:AUTO ON')
            else:
                range_num = self._parse_range_value(range_value)
                self.send_command('SENS:FRES:RANGE:AUTO OFF')
                self.send_command(f'SENS:FRES:RANGE {range_num}')
            self.send_command(f'SENS:FRES:NPLC {nplc}')
            result = self.query_command('MEAS:FRES?')
            return float(result)
        except Exception as e:
            print(f"测量4线电阻失败: {e}")
            raise

    def measure_capacitance(self, range_auto=True, range_value=None, nplc=1):
        """
        测量电容
        :param range_auto: 是否自动量程
        :param range_value: 手动量程值
        :param nplc: 积分时间
        :return: 电容值（F）
        """
        if not self.is_connected:
            raise Exception('设备未连接')
        
        try:
            if range_auto:
                self.send_command('SENS:CAP:RANGE:AUTO ON')
            else:
                range_num = self._parse_range_value(range_value)
                self.send_command('SENS:CAP:RANGE:AUTO OFF')
                self.send_command(f'SENS:CAP:RANGE {range_num}')
            self.send_command(f'SENS:CAP:NPLC {nplc}')
            result = self.query_command('MEAS:CAP?')
            return float(result)
        except Exception as e:
            print(f"测量电容失败: {e}")
            raise

    def measure_frequency(self, range_auto=True, range_value=None, nplc=1):
        """
        测量频率
        :param range_auto: 是否自动量程
        :param range_value: 手动量程值
        :param nplc: 积分时间
        :return: 频率值（Hz）
        """
        if not self.is_connected:
            raise Exception('设备未连接')
        
        try:
            if range_auto:
                self.send_command('SENS:FREQ:RANGE:AUTO ON')
            else:
                range_num = self._parse_range_value(range_value)
                self.send_command('SENS:FREQ:RANGE:AUTO OFF')
                self.send_command(f'SENS:FREQ:RANGE {range_num}')
            self.send_command(f'SENS:FREQ:NPLC {nplc}')
            result = self.query_command('MEAS:FREQ?')
            return float(result)
        except Exception as e:
            print(f"测量频率失败: {e}")
            raise

    def measure_period(self, range_auto=True, range_value=None, nplc=1):
        """
        测量周期
        :param range_auto: 是否自动量程
        :param range_value: 手动量程值
        :param nplc: 积分时间
        :return: 周期值（s）
        """
        if not self.is_connected:
            raise Exception('设备未连接')
        
        try:
            if range_auto:
                self.send_command('SENS:PER:RANGE:AUTO ON')
            else:
                range_num = self._parse_range_value(range_value)
                self.send_command('SENS:PER:RANGE:AUTO OFF')
                self.send_command(f'SENS:PER:RANGE {range_num}')
            self.send_command(f'SENS:PER:NPLC {nplc}')
            result = self.query_command('MEAS:PER?')
            return float(result)
        except Exception as e:
            print(f"测量周期失败: {e}")
            raise

    def measure_diode(self, voltage_level=2.5):
        """
        二极管测试
        :param voltage_level: 测试电压（V）
        :return: 电压降（V）
        """
        if not self.is_connected:
            raise Exception('设备未连接')
        
        try:
            self.send_command(f'SENS:DIODE:VOLT {voltage_level}')
            result = self.query_command('MEAS:DIODE?')
            return float(result)
        except Exception as e:
            print(f"二极管测试失败: {e}")
            raise

    def measure_continuity(self, threshold=20):
        """
        连续性测试
        :param threshold: 阈值（Ω）
        :return: 电阻值（Ω）
        """
        if not self.is_connected:
            raise Exception('设备未连接')
        
        try:
            self.send_command(f'SENS:CONT:THRESH {threshold}')
            result = self.query_command('MEAS:CONT?')
            return float(result)
        except Exception as e:
            print(f"连续性测试失败: {e}")
            raise

    def perform_measurement(self):
        """
        执行测量（根据当前配置）
        :return: 测量结果列表
        """
        if not self.is_connected:
            raise Exception('设备未连接')
        
        function = self.measurement_settings['function']
        range_auto = self.measurement_settings['range_auto']
        range_value = self.measurement_settings.get('range_value')
        nplc = self.measurement_settings['nplc']
        delay = self.measurement_settings['delay']
        count = self.measurement_settings['count']
        
        results = []
        
        for i in range(count):
            if delay > 0 and i > 0:
                time.sleep(delay)
            
            try:
                if function == 'VOLT:DC':
                    value = self.measure_voltage_dc(range_auto, range_value, nplc)
                elif function == 'VOLT:AC':
                    value = self.measure_voltage_ac(range_auto, range_value, nplc)
                elif function == 'CURR:DC':
                    value = self.measure_current_dc(range_auto, range_value, nplc)
                elif function == 'CURR:AC':
                    value = self.measure_current_ac(range_auto, range_value, nplc)
                elif function == 'RES':
                    value = self.measure_resistance(range_auto, range_value, nplc)
                elif function == 'FRES':
                    value = self.measure_four_wire_resistance(range_auto, range_value, nplc)
                elif function == 'CAP':
                    value = self.measure_capacitance(range_auto, range_value, nplc)
                elif function == 'FREQ':
                    value = self.measure_frequency(range_auto, range_value, nplc)
                elif function == 'PER':
                    value = self.measure_period(range_auto, range_value, nplc)
                elif function == 'DIODE':
                    voltage_level = self.measurement_settings.get('diode_voltage', 2.5)
                    value = self.measure_diode(voltage_level)
                elif function == 'CONT':
                    threshold = self.measurement_settings.get('continuity_threshold', 20)
                    value = self.measure_continuity(threshold)
                else:
                    raise ValueError(f'未知的测量功能: {function}')
                
                results.append({
                    'timestamp': time.time(),
                    'value': value,
                    'function': function,
                    'unit': self._get_unit(function)
                })
                
                print(f"测量 {i+1}/{count}: {value} {self._get_unit(function)}")
                
            except Exception as e:
                print(f"测量失败: {e}")
                results.append({
                    'timestamp': time.time(),
                    'value': None,
                    'function': function,
                    'unit': self._get_unit(function),
                    'error': str(e)
                })
        
        return results
    
    def stop_measurement(self):
        """停止测量（用于连续模式）"""
        # 设置停止标志，测量线程会检查这个标志
        if hasattr(self, '_stop_flag'):
            self._stop_flag = True

    def _parse_range_value(self, range_str):
        """
        解析量程字符串为数值
        例如：'10 V' -> 10, '1 kΩ' -> 1000, '100 μA' -> 0.0001
        """
        if not range_str:
            return None
        
        # 单位转换映射
        unit_multipliers = {
            'μ': 1e-6,
            'u': 1e-6,
            'm': 1e-3,
            'k': 1e3,
            'K': 1e3,
            'M': 1e6,
            'G': 1e9
        }
        
        # 提取数字部分
        import re
        match = re.match(r'([\d.]+)\s*([μumkKMG]?)', range_str)
        if match:
            number = float(match.group(1))
            prefix = match.group(2)
            multiplier = unit_multipliers.get(prefix, 1)
            return number * multiplier
        
        return None

    def _get_unit(self, function):
        """
        获取测量单位
        """
        units = {
            'VOLT:DC': 'V',
            'VOLT:AC': 'V',
            'CURR:DC': 'A',
            'CURR:AC': 'A',
            'RES': 'Ω',
            'FRES': 'Ω',
            'CAP': 'F',
            'FREQ': 'Hz',
            'PER': 's',
            'DIODE': 'V',
            'CONT': 'Ω'
        }
        return units.get(function, '')

    def set_display_text(self, text):
        """
        设置显示文本
        :param text: 要显示的文本
        """
        if not self.is_connected:
            raise Exception('设备未连接')
        self.send_command(f'DISP:TEXT "{text}"')

    def clear_display_text(self):
        """
        清除显示文本
        """
        if not self.is_connected:
            raise Exception('设备未连接')
        self.send_command('DISP:TEXT:CLEAR')


class MeasurementSignals2500(QObject):
    """2500 测量信号类"""
    data_received = pyqtSignal(list)  # 测量数据信号
    measurement_finished = pyqtSignal(list)  # 测量完成信号
    measurement_error = pyqtSignal(str)  # 测量错误信号


class MeasurementThread2500(threading.Thread):
    """2500 测量线程类（支持连续模式）"""
    def __init__(self, keithley, signals, continuous_mode=False):
        super().__init__()
        self.keithley = keithley
        self.signals = signals
        self.continuous_mode = continuous_mode
        self.daemon = True
        self.running = False
        self._stop_requested = False

    def run(self):
        """线程执行的函数"""
        self.running = True
        self._stop_requested = False
        
        try:
            if self.continuous_mode:
                # 连续模式：无限循环直到停止
                self._run_continuous()
            else:
                # 固定次数模式
                self._run_fixed_count()
        except Exception as e:
            error_msg = f"测量失败: {str(e)}"
            print(error_msg)
            self.signals.measurement_error.emit(error_msg)
        finally:
            self.running = False
    
    def _run_fixed_count(self):
        """固定次数测量模式"""
        results = self.keithley.perform_measurement()
        self.signals.data_received.emit(results)
        self.signals.measurement_finished.emit(results)
    
    def _run_continuous(self):
        """连续测量模式（无限循环）"""
        function = self.keithley.measurement_settings['function']
        range_auto = self.keithley.measurement_settings['range_auto']
        range_value = self.keithley.measurement_settings.get('range_value')
        nplc = self.keithley.measurement_settings['nplc']
        delay = self.keithley.measurement_settings['delay']
        
        results = []
        measurement_count = 0
        
        print("【连续模式】开始无限测量，点击停止按钮结束")
        
        while not self._stop_requested:
            try:
                # 执行单次测量
                if function == 'VOLT:DC':
                    value = self.keithley.measure_voltage_dc(range_auto, range_value, nplc)
                elif function == 'VOLT:AC':
                    value = self.keithley.measure_voltage_ac(range_auto, range_value, nplc)
                elif function == 'CURR:DC':
                    value = self.keithley.measure_current_dc(range_auto, range_value, nplc)
                elif function == 'CURR:AC':
                    value = self.keithley.measure_current_ac(range_auto, range_value, nplc)
                elif function == 'RES':
                    value = self.keithley.measure_resistance(range_auto, range_value, nplc)
                elif function == 'FRES':
                    value = self.keithley.measure_four_wire_resistance(range_auto, range_value, nplc)
                elif function == 'CAP':
                    value = self.keithley.measure_capacitance(range_auto, range_value, nplc)
                elif function == 'FREQ':
                    value = self.keithley.measure_frequency(range_auto, range_value, nplc)
                elif function == 'PER':
                    value = self.keithley.measure_period(range_auto, range_value, nplc)
                elif function == 'DIODE':
                    voltage_level = self.keithley.measurement_settings.get('diode_voltage', 2.5)
                    value = self.keithley.measure_diode(voltage_level)
                elif function == 'CONT':
                    threshold = self.keithley.measurement_settings.get('continuity_threshold', 20)
                    value = self.keithley.measure_continuity(threshold)
                else:
                    raise ValueError(f'未知的测量功能: {function}')
                
                measurement_count += 1
                
                result_item = {
                    'timestamp': time.time(),
                    'value': value,
                    'function': function,
                    'unit': self.keithley._get_unit(function)
                }
                
                results.append(result_item)
                
                # 每次测量后发送数据更新信号
                self.signals.data_received.emit(results.copy())
                
                print(f"【连续模式】测量 {measurement_count}: {value} {self.keithley._get_unit(function)}")
                
                # 延迟（如果设置了）
                if delay > 0 and not self._stop_requested:
                    time.sleep(delay)
                
            except Exception as e:
                print(f"【连续模式】测量失败: {e}")
                # 继续测量，不中断
                if delay > 0:
                    time.sleep(delay)
        
        print(f"【连续模式】测量停止，共完成 {measurement_count} 次测量")
        self.signals.measurement_finished.emit(results)

    def stop(self):
        """停止线程"""
        self._stop_requested = True
        self.running = False
        print("【测量线程】收到停止请求")
