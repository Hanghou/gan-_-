"""
Keithley 2400 源表设备类
从 Function.py 重构而来，继承 DeviceBase
"""
import time
import random
from PyQt5.QtCore import QObject, pyqtSignal, QThread
from Main.DeviceBase import KeithleyDevice


class Keithley2400(KeithleyDevice):
    """
    Keithley 2400 源表类
    支持通过 USB 连接，可在电压源和电流源模式下进行扫描测量
    """
    SCAN_CHUNK_MAX = 50  # 每段最大点数（分段硬件扫描用）
    MODEL_SOURCE_LIMITS = {
        'VOLT': 20.0,   # 标准 Keithley 2400 安全源电压上限
        'CURR': 1.0     # 标准 Keithley 2400 安全源电流上限
    }
    MODEL_COMPLIANCE_LIMITS = {
        'VOLT': 1.0,    # 电压源模式下的限流上限
        'CURR': 20.0    # 电流源模式下的限压上限
    }
    VALID_NPLC_RANGE = (0.01, 10.0)


    def __init__(self):
        super().__init__()
        self.device_type = '2400'
        self.current_mode = None  # 电流模式 或者电压模式
        self.scan_mode_linear = 'LIN'
        self.scan_mode_log = 'LOG'
        self._scan_buffer = {  # 用于保存断点数据
            'source_data': [],
            'measure_data': [],
            'timestamps': []
        }
        self.measure_delay = 0.02  # 测量延迟时间（秒）
        self.measure_resistance = False  # 是否测量电阻
        self.bias_list_ranges = {
            "VOLT": {  # 电压模式量程（单位：V）
                "自动": "自动",
                "最佳适配": "最佳适配",
                "200 mV": 0.2,
                "2 V": 2,
                "20 V": 20,
                "200 V": 200
            },
            "CURR": {  # 电流模式量程（单位：A）
                "自动": "自动",
                "最佳适配": "最佳适配",
                "1 μA": 1e-6,
                "10 μA": 1e-5,
                "100 μA": 1e-4,
                "1 mA": 1e-3,
                "10 mA": 0.01,
                "100 mA": 0.1,
                "1 A": 1
            }
        }
        self.Out_off_stat = {
            '正常': 'NORM',
            '零': 'ZERO',
            '高阻抗': 'HIMP',
            '保护输出': 'GUAR'
        }
        self.panel_str = {
            '前面板': 'FRON',
            '后面板': 'REAR'
        }

    def _verify_device(self, idn: str) -> bool:
        """
        验证设备是否为 Keithley 2400
        """
        if "2400" not in idn:
            print(f"警告：连接的设备不是Keithley 2400，设备信息：{idn}")
            return False
        return True

    def disconnect(self):
        """
        断开与设备的连接（重写以重置 2400 特有状态）
        """
        super().disconnect()
        # 重置 2400 特有状态
        self.current_mode = None


    def _format_scpi_value(self, value):
        """SCPI 数值格式化：0~10 内尽量用普通小数，其余使用科学计数法"""
        value = float(value)
        if value == 0:
            return '0'
        if 0 < abs(value) <= 10:
            text = f"{value:.12f}".rstrip('0').rstrip('.')
            return text if text else '0'
        return f"{value:.6e}"

    def _fmt(self, value):
        return self._format_scpi_value(value)


    def _clamp(self, value, min_value, max_value, name):
        value = float(value)
        if value < min_value:
            print(f"警告：{name}={value} 小于下限 {min_value}，已自动修正")
            return min_value
        if value > max_value:
            print(f"警告：{name}={value} 大于上限 {max_value}，已自动修正")
            return max_value
        return value

    def _validate_scan_parameters(self, source_type, start, stop, level, compliance, nplc, num_points, mode_type):
        """校验并修正 2400 关键参数，避免 -222 Parameter data out of range"""
        max_source = self.MODEL_SOURCE_LIMITS[source_type]
        max_compliance = self.MODEL_COMPLIANCE_LIMITS[source_type]

        start = self._clamp(start, -max_source, max_source, 'start')
        stop = self._clamp(stop, -max_source, max_source, 'stop')
        level = self._clamp(level, -max_source, max_source, 'level')
        compliance = self._clamp(compliance, 1e-9, max_compliance, 'compliance')
        nplc = self._clamp(nplc, self.VALID_NPLC_RANGE[0], self.VALID_NPLC_RANGE[1], 'nplc')

        if mode_type == 'SCAN':
            num_points = int(num_points)
            if num_points < 2:
                print(f"警告：扫描点数 {num_points} 非法，扫描模式下已自动修正为 2")
                num_points = 2
            elif num_points > 2500:
                print(f"警告：扫描点数 {num_points} 超出 2400 上限，已自动修正为 2500")
                num_points = 2500

            if stop <= start:
                raise ValueError(f"扫描参数非法：stop({stop}) 必须大于 start({start})")

        return start, stop, level, compliance, nplc, num_points

    def configure_mode(self, mode_type, source_type, range_yuan_text, range_ce_text, zero_mode, compliance, nplc, num_points, dire_scan,
                       two_four_ways, panel, outoff, repeat_count, measure_delay, scan_mode, start, stop, step, level, source_list=None, measure_resistance=False):
        """
        配置扫描或列表模式
        """
        self.measure_delay = measure_delay
        self.measure_resistance = measure_resistance

        start, stop, level, compliance, nplc, num_points = self._validate_scan_parameters(
            source_type=source_type,
            start=start,
            stop=stop,
            level=level,
            compliance=compliance,
            nplc=nplc,
            num_points=num_points,
            mode_type=mode_type
        )

        # 保存扫描参数供 measure_start 使用
        self._scan_params = {
            'source_type': source_type,
            'start': start,
            'stop': stop,
            'scan_mode': scan_mode,
            'source_list': source_list,
            'dire_scan': dire_scan
        }

        if not self.is_connected:
            raise Exception('设备未连接')

        # 设置合理的超时时间（逐点测量，每次 READ? 命令的超时）
        timeout_ms = max(20000, int((measure_delay + 1) * 1000))  # 至少 5 秒
        self.smu.timeout = timeout_ms
        print(f"设置设备超时时间: {timeout_ms} ms（每点测量超时）")

        # 重置设备并配置基础参数
        self.smu.write("*RST")
        self.smu.write("*CLS")
        self.smu.write(":SENS:FUNC:CONC OFF")
        self.smu.write(f":SOUR:FUNC {source_type}")

        # 设置测量功能和保护阈值
        if source_type == 'CURR':
            self.smu.write(f":SENS:FUNC 'VOLT:DC'")
            self.smu.write(f":SENS:VOLT:PROT {self._fmt(compliance)}")
        else:
            self.smu.write(f":SENS:FUNC 'CURR:DC'")
            self.smu.write(f":SENS:CURR:PROT {self._fmt(compliance)}")

        # 根据模式类型进行不同的配置
        if mode_type == 'SCAN':
            print('scan_mode', scan_mode, 'source_type', source_type, "range_yuan_text", range_yuan_text, start, stop, step, compliance, 'range_ce_text', range_ce_text, zero_mode, nplc, repeat_count, measure_delay, num_points)
            print('-------------------配置扫描模式（分段硬件扫描）-----------------------------')
            self.smu.write(f":SOUR:{source_type}:MODE SWE")
            self.smu.write(f":SOUR:SWE:SPAC {scan_mode}")
            print(f'源模式：SWE（扫描模式），间隔：{scan_mode}')

        elif mode_type == 'LIST':
            print('列表模式：逐点测量')
            self.smu.write(f":SOUR:{source_type}:MODE FIXED")
            print(f'源模式：FIXED（固定模式，逐点手动设置）')

        elif mode_type == 'BIAS':
            self.smu.write(f":SOUR:{source_type}:MODE FIXED")
            self.smu.write(f":SOUR:{source_type}:LEV {self._fmt(level)}")
            print("Level", level)

        # 源设置量程
        yuan_value = self.bias_list_ranges[source_type].get(range_yuan_text)
        if yuan_value == '自动':
            self.smu.write(f":SOUR:SWE:RANG AUTO")
            print('自动量程')
        elif yuan_value == '最佳适配':
            self.smu.write(f":SOUR:SWE:RANG BEST")
            print('最佳适配量程')
        else:
            if source_type == 'VOLT':
                self.smu.write(f":SOUR:VOLT:RANG {yuan_value}")
            else:
                self.smu.write(f":SOUR:CURR:RANG {yuan_value}")
            print(f'手动量程 {yuan_value}')

        # 测量设置量程
        if source_type == 'VOLT':
            range_curr_value = self.bias_list_ranges['CURR'].get(range_ce_text)
            if range_curr_value in ["自动", "最佳适配"]:
                self.smu.write(f":SENS:CURR:RANG:AUTO ON")
            else:
                self.smu.write(f":SENS:CURR:RANG:AUTO OFF")
                if isinstance(range_curr_value, (int, float)):
                    self.smu.write(f":SENS:CURR:RANG {range_curr_value:.2e}")
                else:
                    self.smu.write(f":SENS:CURR:RANG {range_curr_value}")
        else:
            range_volt_value = self.bias_list_ranges['VOLT'].get(range_ce_text)
            if range_volt_value in ["自动", "最佳适配"]:
                self.smu.write(f":SENS:VOLT:RANG:AUTO ON")
            else:
                self.smu.write(f":SENS:VOLT:RANG:AUTO OFF")
                self.smu.write(f":SENS:VOLT:RANG {range_volt_value}")

        # 设置NPLC
        if source_type == 'VOLT':
            self.smu.write(f":SENS:CURR:NPLC {nplc}")
            print('电流nplc', nplc)
        else:
            self.smu.write(f":SENS:VOLT:NPLC {nplc}")
            print('电压nplc', nplc)

        # 配置自动零值、延迟等参数
        self.smu.write(f":SYST:AZER:STAT {zero_mode}")
        print('自动零值', zero_mode)
        self.smu.write(f":TRIG:DEL {measure_delay}")
        print(f'触发延迟 {measure_delay}')
        self.smu.write(f":SOUR:DEL {measure_delay}")
        print(f'源延迟 {measure_delay}')
        self.smu.write(f":SYST:TIME:RES:AUTO ON")
        print('自动时间分辨率')
        self.smu.write(f":TRAC:TST:FORM ABS")
        print('绝对时间戳')

        # 其他设置
        out_off = self.Out_off_stat[outoff]
        panel = self.panel_str[panel]
        self.smu.write(f':OUTP:SMOD {out_off}')
        self.smu.write(f':ROUT:TERM {panel}')

        if measure_resistance:
            self.resistance_measurement(two_four_ways=two_four_ways)
            self.smu.write(f":FORM:ELEM VOLT,CURR,RES")
            print('电压电流电阻')
        else:
            self.smu.write(f":FORM:ELEM VOLT,CURR")
            print('电压电流')

    def measure_start(self, mode_type, measure_delay, measure_resistance, num_points, callback):
        """
        开始测量
        """
        self._measurement_running = True
        self._stop_requested = False
        self.smu.write(f":OUTP ON")

        try:
            volt_value = []
            curr_value = []
            res_value = []

            if mode_type == "SCAN":
                num_points = int(num_points)
                self._run_segmented_sweep(
                    num_points=num_points,
                    measure_delay=measure_delay,
                    measure_resistance=measure_resistance,
                    callback=callback
                )

            elif mode_type == "LIST":
                num_points = int(num_points)
                source_type = self._scan_params.get('source_type', 'VOLT')
                source_list = self._scan_params.get('source_list', None)
                scan_values = source_list if source_list else []

                print(f"列表模式逐点测量：总点数 {len(scan_values)}")

                for point_idx, source_value in enumerate(scan_values):
                    if self._stop_requested:
                        print(f"检测到停止请求，已完成 {point_idx}/{len(scan_values)} 个点")
                        self.smu.write(":OUTP OFF")
                        return

                    if source_type == 'VOLT':
                        self.smu.write(f":SOUR:VOLT:LEV {self._fmt(source_value)}")
                    else:
                        self.smu.write(f":SOUR:CURR:LEV {self._fmt(source_value)}")

                    if measure_delay > 0:
                        time.sleep(measure_delay)

                    data_str = self.smu.query(":READ?").strip()
                    data = [float(x) for x in data_str.split(',')]

                    if measure_resistance:
                        volt_value.append(data[0])
                        curr_value.append(data[1])
                        res_value.append(data[2])
                        callback([data[0]], [data[1]], [data[2]])
                    else:
                        volt_value.append(data[0])
                        curr_value.append(data[1])
                        res_value.append(0)
                        callback([data[0]], [data[1]], [0])

                    if (point_idx + 1) % 10 == 0 or (point_idx + 1) == len(scan_values):
                        print(f"测量进度：{point_idx + 1}/{len(scan_values)} 个点完成")

                print(f'列表模式测量完成，共采集 {len(volt_value)} 个数据点')

            else:
                # 偏置模式：连续测量
                if measure_resistance:
                    while self._measurement_running:
                        if self._stop_requested:
                            print("检测到停止请求，退出测量循环")
                            break
                        data_str = self.smu.query(":READ?").strip()
                        data = [float(x) for x in data_str.split(',')]
                        volt_value.extend([data[0]])
                        curr_value.extend([data[1]])
                        res_value.extend([data[2]])
                        time.sleep(measure_delay)
                        callback([data[0]], [data[1]], [data[2]])
                else:
                    while self._measurement_running:
                        if self._stop_requested:
                            print("检测到停止请求，退出测量循环")
                            break
                        data_str = self.smu.query(":READ?").strip()
                        data = [float(x) for x in data_str.split(',')]
                        volt_value.extend([data[0]])
                        curr_value.extend([data[1]])
                        res_value.extend([0])
                        time.sleep(measure_delay)
                        callback([data[0]], [data[1]], [0])

            print('------------------------测量完成-------------------------------')

        except Exception as e:
            print(f"测量过程中发生错误: {e}，请重新设置测量延迟或nplc")
            try:
                self._measurement_running = False
                self.smu.write(":ABORT")
                self.smu.write(":OUTP OFF")
            except:
                pass
            return
        finally:
            self._measurement_running = False
            self._stop_requested = False

    def _run_segmented_sweep(self, num_points, measure_delay, measure_resistance, callback):
        """
        SCAN 模式：分段硬件扫描（SWE + FETCh?），每段随机 50 点。
        全局步长保证整体严格等步长线性，无重复点。
        """
        source_type = self._scan_params.get('source_type', 'VOLT')
        start_value = self._scan_params.get('start', 0)
        stop_value  = self._scan_params.get('stop', 0)
        scan_mode   = self._scan_params.get('scan_mode', 'LIN')

        # 全局步长（方式 B：连续无重复）
        if num_points > 1:
            step = (stop_value - start_value) / (num_points - 1)
        else:
            step = 0

        elem_count = 3 if measure_resistance else 2  # 每个点的数据元素数

        point_done = 0  # 已完成点数
        seg_idx = 0

        print(f"SCAN 分段扫描开始：总点数={num_points}，start={start_value}，stop={stop_value}，间隔={scan_mode}")

        while point_done < num_points:
            if self._stop_requested:
                print(f"检测到停止请求，已完成 {point_done}/{num_points} 个点")
                self.smu.write(":OUTP OFF")
                return

            # 分段点数必须满足 2400 扫描模式要求：2~2500，且避免最后剩 1 点
            remaining = num_points - point_done
            if remaining == 1:
                # 理论上通过前面的修正不应发生，做兜底保护
                print("警告：剩余点数为 1，不再启动非法单点扫描")
                self.smu.write(":OUTP OFF")
                return

            if remaining <= self.SCAN_CHUNK_MAX:
                chunk = remaining
            else:
                # 保证不会留下 1 个点给下一段
                max_chunk = min(self.SCAN_CHUNK_MAX, remaining - 2)
                chunk = random.randint(2, max_chunk)

            # 本段起止电压（方式 B：严格等步长，无重复）
            seg_start = start_value + point_done * step
            seg_stop  = start_value + (point_done + chunk - 1) * step

            seg_idx += 1
            print(f"  段 {seg_idx}：点 {point_done+1}~{point_done+chunk}，"
                  f"STAR={self._fmt(seg_start)}，STOP={self._fmt(seg_stop)}，chunk={chunk}")

            # 配置并触发本段扫描
            self.smu.write(f":SOUR:{source_type}:STAR {self._fmt(seg_start)}")
            self.smu.write(f":SOUR:{source_type}:STOP {self._fmt(seg_stop)}")
            self.smu.write(f":SOUR:SWE:POIN {chunk}")
            self.smu.write(f":TRIG:COUN {chunk}")
            self.smu.write(":INIT")

            # 读取本段数据（FETCh? 等待仪器完成后返回）
            data_str = self.smu.query(":FETCh?").strip()
            raw = [float(x) for x in data_str.split(',')]

            # 按 elem_count 步长解析，逐点 emit
            for i in range(chunk):
                base = i * elem_count
                v = raw[base]
                c = raw[base + 1]
                r = raw[base + 2] if measure_resistance else 0
                callback([v], [c], [r])

            point_done += chunk

            # 段间休息：measure_delay × chunk（可中断）
            rest = measure_delay * chunk
            while rest > 0:
                if self._stop_requested:
                    print(f"扫描休眠阶段检测到停止请求，已完成 {point_done}/{num_points} 个点")
                    self.smu.write(":OUTP OFF")
                    return
                sleep_slice = min(0.1, rest)
                time.sleep(sleep_slice)
                rest -= sleep_slice

            if point_done % 50 == 0 or point_done == num_points:
                print(f"  扫描进度：{point_done}/{num_points} 个点完成")

        print(f"SCAN 分段扫描完成，共 {seg_idx} 段，{point_done} 个点")

    def _cleanup_measurement_state(self):
        """清理测量残留状态"""
        super()._cleanup_measurement_state()
        self._scan_buffer['source_data'] = []
        self._scan_buffer['measure_data'] = []
        self._scan_buffer['timestamps'] = []
        self.scan_values = None
        print("2400 测量状态已清理")

    def resistance_measurement(self, two_four_ways):
        """
        电阻测量模式
        :param two_four_ways: 2线模式-OFF/4线模式-ON
        """
        try:
            self.smu.write(":SENS:FUNC 'RES'")
            self.smu.write(f":SENS:RES:RANG:AUTO ON")
            self.smu.write(f":SENSe:RES:MODE AUTO")
            self.smu.write(f":SYST:RSEN {two_four_ways}")
        except Exception as e:
            raise RuntimeError(f"配置电阻测量失败：{str(e)}")


class MeasurementSignals2400(QObject):
    """2400 测量信号类"""
    data_received = pyqtSignal(list, list, list)  # 电压、电流、电阻信号
    measurement_finished = pyqtSignal()


class MeasurementThread2400(QThread):
    """2400 测量线程类（QThread 版本，避免阻塞主界面）"""
    def __init__(self, keithley, mode_type, measure_delay, measure_resistance, num_points, signals):
        super().__init__()
        self.keithley = keithley
        self.mode_type = mode_type
        self.measure_delay = measure_delay
        self.measure_resistance = measure_resistance
        self.num_points = num_points
        self.signals = signals

    def run(self):
        """线程执行函数"""
        def data_callback(voltage, current, resistance):
            self.signals.data_received.emit(voltage, current, resistance)

        self.keithley.measure_start(
            mode_type=self.mode_type,
            measure_delay=self.measure_delay,
            measure_resistance=self.measure_resistance,
            num_points=self.num_points,
            callback=data_callback
        )

        self.signals.measurement_finished.emit()

    def stop(self):
        """请求停止线程对应的测量任务（段末安全停止）"""
        try:
            self.keithley.request_stop()
        except Exception as e:
            print(f"停止测量线程时出错: {e}")

    def is_alive(self):
        """兼容主窗口原有 is_alive() 调用"""
        return self.isRunning()
