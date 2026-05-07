import csv
import os
import numpy as np
from PyQt5.QtWidgets import QTableWidgetItem, QHeaderView, QApplication, QTableView
from PyQt5.QtGui import QFont, QColor, QBrush
from PyQt5.QtCore import Qt, QThread, pyqtSignal, QObject, pyqtSlot
from Main.VirtualTableModel import VirtualTableModel, StatTableModel



def _empty_stats_result():
    return {
        "最小值": "N/A",
        "最大值": "N/A",
        "平均值": "N/A",
        "标准偏差": "N/A",
        "变异系数": "N/A"
    }


def _format_table_number(val, lower_threshold=1e-3, upper_threshold=1e3, decimal_places=6, sci_decimal_places=6):
    """表格数值显示规则：仅当绝对值小于下阈值或大于等于上阈值时使用科学计数法。"""
    try:
        num = float(val)
    except (ValueError, TypeError):
        return str(val)

    if abs(num) < 1e-12:
        return "0"

    abs_num = abs(num)
    if abs_num < lower_threshold or abs_num >= upper_threshold:
        return f"{num:.{sci_decimal_places}e}"

    formatted = f"{num:.{decimal_places}f}".rstrip('0').rstrip('.')
    return formatted if formatted not in ('-0', '') else '0'



def _format_stat_value(val):
    return _format_table_number(val)


def _calculate_stats_from_values(values):
    """按手册公式计算统计值：标准偏差使用样本标准偏差，CV 由上位机按 SDEV/MEAN 计算。"""
    if not values:
        return _empty_stats_result()

    data_array = np.array(values, dtype=np.float64)
    min_val = np.min(data_array)
    max_val = np.max(data_array)
    avg_val = np.mean(data_array)

    n = len(data_array)
    if n > 1:
        sum_x = np.sum(data_array)
        sum_x2 = np.sum(np.square(data_array))
        variance = (sum_x2 - (sum_x * sum_x) / n) / (n - 1)
        variance = max(0.0, float(variance))
        std_dev = np.sqrt(variance)
    else:
        std_dev = 0.0

    if abs(float(avg_val)) <= 1e-15:
        cv_text = "N/A"
    else:
        cv = (std_dev / abs(float(avg_val))) * 100
        cv_text = f"{cv:.2f} %"

    return {
        "最小值": _format_stat_value(min_val),
        "最大值": _format_stat_value(max_val),
        "平均值": _format_stat_value(avg_val),
        "标准偏差": _format_stat_value(std_dev),
        "变异系数": cv_text
    }


def _extract_numeric_column_values(rows, col_idx):
    values = []
    for row in rows:
        value = row[col_idx]
        try:
            if value is not None:
                numeric_value = float(value)
                if np.isfinite(numeric_value):
                    values.append(numeric_value)
        except Exception:
            continue
    return values


class DataProcessWorker(QObject):
    """数据处理工作线程（耗时操作放在这里）"""
    # 定义信号：处理完成后发送整理好的数据
    data_processed = pyqtSignal(list)  # 发送finish_data
    # 定义信号：发送统计数据（列索引: 统计结果字典）
    stats_calculated = pyqtSignal(dict)
    # 定义信号：发送错误信息
    error_occurred = pyqtSignal(str)

    @pyqtSlot(list, list, list, bool, float, str)
    def process_data(self, voltage_data, current_data, resist_data, measure_resistance,
                     measure_delay, current_mode):
        """
        子线程中处理数据（耗时操作）
        :param voltage_data: 电压列表
        :param current_data: 电流列表
        :param resist_data: 电阻列表
        :param measure_resistance: 是否测量电阻
        :param measure_delay: 测量延迟
        :param current_mode: 当前模式（voltage/current）
        """
        try:
            # 1. 计算时间数据
            time_data = [measure_delay * t for t in range(1, len(voltage_data) + 1)]

            # 2. 计算功率数据
            power_data = [abs(float(v) * float(c)) for v, c in zip(voltage_data, current_data)]

            # 3. 整理最终数据
            finish_data = []
            for idx in range(len(time_data)):
                row = [
                    idx + 1,  # 索引
                    round(time_data[idx], 6),
                    voltage_data[idx],
                    current_data[idx],
                    resist_data[idx],
                    power_data[idx]
                ]
                finish_data.append(row)

            # 4. 计算各列统计数据（耗时操作）
            stats_data = {}
            # 列索引：1(时间)、2(电压/电流)、3(电流/电压)、4(电阻)、5(功率)
            for col_idx in [1, 2, 3, 4, 5]:
                stats_data[col_idx] = self.calculate_column_stats(finish_data, col_idx)

            # 5. 发送处理完成的信号
            self.data_processed.emit(finish_data)
            self.stats_calculated.emit(stats_data)

        except Exception as e:
            self.error_occurred.emit(f"数据处理出错: {str(e)}")

    def calculate_column_stats(self, finish_data, col_idx):
        """子线程中计算列统计数据（调用公共统计函数）"""
        col_data = _extract_numeric_column_values(finish_data, col_idx)
        return _calculate_stats_from_values(col_data)


class TableDataHandler(QObject):

    start_process_data = pyqtSignal(list, list, list, bool, float, str)
    # 新增信号：数据更新完成，通知主窗口可以绘图
    data_update_finished = pyqtSignal()

    def __init__(self, data_table, stat_table, import_table, parent=None):
        super(TableDataHandler,self).__init__(parent)

        # 【优化】检查是否为 QTableView（虚拟表格）
        self.use_virtual_table = isinstance(data_table, QTableView)

        self.data_table = data_table  # 原始数据表格
        self.stat_table = stat_table  # 统计信息表格
        self.import_table = import_table  # 统计列表扫描的表格
        self.current_mode = "voltage"  # 默认模式改为"电压"
        self.plot_data_cache = None  # 缓存绘图数据
        self.is_plotting = False  # 标记是否正在绘图
        # 保存复选框状态
        self.show_voltage = True
        self.show_current = True
        self.show_resist = False
        self.show_power = False

        # 【优化】如果使用虚拟表格，创建模型
        if self.use_virtual_table:
            print("【优化】使用虚拟表格模型（QTableView + QAbstractTableModel）")
            self.data_model = VirtualTableModel(parent=self)
            self.stat_model = StatTableModel(parent=self)
            self.data_table.setModel(self.data_model)
            self.stat_table.setModel(self.stat_model)

            # 设置列宽
            self.column_widths = [80, 200, 200, 200, 200, 200]
            for col_idx, width in enumerate(self.column_widths):
                self.data_table.setColumnWidth(col_idx, width)
            for col_idx, width in enumerate(self.column_widths):
                self.stat_table.setColumnWidth(col_idx, width)

            # 设置表头样式
            self.data_table.horizontalHeader().setSectionResizeMode(QHeaderView.Fixed)
            self.stat_table.horizontalHeader().setSectionResizeMode(QHeaderView.Fixed)
            # 隐藏左侧垂直表头，避免与“索引/统计项”列重复
            self.data_table.verticalHeader().hide()
            self.stat_table.verticalHeader().hide()
        else:
            print("【警告】使用传统表格（QTableWidget），性能较低")
            # 传统表格初始化
            self.data_table.setColumnCount(6)
            self.data_table.setHorizontalHeaderLabels(["索引", "时间 (s)", "电压 (V)", "电流 (A)", "电阻 (Ω)", "功率 (W)"])
            self.data_table.verticalHeader().hide()

            # 设置列宽
            self.column_widths = [80, 200, 200, 200, 200, 200]
            for col_idx, width in enumerate(self.column_widths):
                self.data_table.setColumnWidth(col_idx, width)

            # 设置表头样式
            self.data_table.horizontalHeader().setSectionResizeMode(QHeaderView.Fixed)

            # 初始化列显示状态
            self.update_columns_based_on_checkboxes(
                show_voltage=True,
                show_current=True,
                show_resist=False,
                show_power=False
            )

        self.stat_items = [  # 统计项（行顺序）
            "最小值", "最大值", "平均值", "标准偏差", "变异系数"
        ]
        self.finish_data = []  # 存储当前模式的原始数据
        self.import_data_cache = []  # 存储导入文件数据 [[index, current, voltage], ...]
        self.source_type = "VOLT"
        # 初始化导入表格样式
        self._init_import_table_style()

        # 初始化渲染表格
        self.init_worker_thread()

    def init_worker_thread(self):
        """初始化数据处理子线程（单例模式）"""
        if hasattr(self, 'worker_thread') and self.worker_thread and self.worker_thread.isRunning():
            print("线程已在运行，跳过重复创建")
            return
        self.worker_thread = QThread(parent=self)
        self.data_worker = DataProcessWorker()
        self.data_worker.moveToThread(self.worker_thread)
        self.start_process_data.connect(self.data_worker.process_data)
        self.data_worker.data_processed.connect(self.on_data_processed)
        self.data_worker.stats_calculated.connect(self.on_stats_calculated)
        self.data_worker.error_occurred.connect(self.on_worker_error)
        self.worker_thread.finished.connect(self.worker_thread.deleteLater)
        self.worker_thread.start()
        print("工作线程已启动")

    def stop_worker_thread(self):
        """停止工作线程"""
        if self.worker_thread.isRunning():
            self.worker_thread.quit()
            self.worker_thread.wait()
            print("工作线程已停止")

    def stop_all_threads(self):
        """停止所有线程"""
        self.stop_worker_thread()

    def _init_import_table_style(self):
        """初始化导入表格的样式"""
        # 隐藏左侧垂直表头，避免与 Index 列重复
        self.import_table.verticalHeader().hide()

        # 设置列宽（索引列80px，电流/电压列200px）
        self.import_table.setColumnWidth(0, 80)
        self.import_table.setColumnWidth(1, 180)
        self.import_table.setColumnWidth(2, 180)
        self.import_table.setColumnWidth(3, 180)
        self.import_table.setColumnWidth(4, 180)
        self.import_table.setColumnWidth(5, 180)

        # 表头样式
        header_brush = QBrush(QColor(180, 220, 255))
        for col_idx in range(3):
            header_item = self.import_table.horizontalHeaderItem(col_idx)
            header_item.setFont(QFont("", 10, QFont.Bold))
            header_item.setBackground(header_brush)
            header_item.setTextAlignment(Qt.AlignCenter)
        # 禁用表头拉伸
        self.import_table.horizontalHeader().setSectionResizeMode(QHeaderView.Fixed)

        # 初始化表头文本（根据当前模式）
        self._update_import_table_headers()

    def _update_import_table_headers(self):
        """根据当前模式更新导入表格的表头（表头固定，通过隐藏列来切换显示）"""
        # 表头固定为：Index | 直流 电流 | 直流 电压
        self.import_table.setHorizontalHeaderLabels(["Index", "直流 电流", "直流 电压"])

        # 重新应用表头样式
        header_brush = QBrush(QColor(180, 220, 255))
        for col_idx in range(3):
            header_item = self.import_table.horizontalHeaderItem(col_idx)
            if header_item:
                header_item.setFont(QFont("", 10, QFont.Bold))
                header_item.setBackground(header_brush)
                header_item.setTextAlignment(Qt.AlignCenter)

    def _apply_visual_column_order(self):
        """根据当前源模式调整表格的可视列顺序，不改变底层数据存储顺序。"""
        data_header = self.data_table.horizontalHeader()
        stat_header = self.stat_table.horizontalHeader()

        if self.current_mode == 'current':
            # 电流源：索引 | 时间 | 电流 | 电压 | 电阻 | 功率
            target_order = [0, 1, 3, 2, 4, 5]
        else:
            # 电压源：索引 | 时间 | 电压 | 电流 | 电阻 | 功率
            target_order = [0, 1, 2, 3, 4, 5]

        for visual_idx, logical_idx in enumerate(target_order):
            data_header.moveSection(data_header.visualIndex(logical_idx), visual_idx)
            stat_header.moveSection(stat_header.visualIndex(logical_idx), visual_idx)

    def update_columns_based_on_checkboxes(self, show_voltage, show_current, show_resist, show_power):
        """根据勾选状态显示/隐藏表格列"""
        self.show_voltage = show_voltage
        self.show_current = show_current
        self.show_resist = show_resist
        self.show_power = show_power

        # 索引列和时间列始终显示
        self.data_table.setColumnHidden(0, False)  # 索引
        self.data_table.setColumnHidden(1, False)  # 时间

        # 原始表格
        self.data_table.setColumnHidden(2, not show_voltage)  # 电压列
        self.data_table.setColumnHidden(3, not show_current)  # 电流列
        self.data_table.setColumnHidden(4, not show_resist)  # 电阻列
        self.data_table.setColumnHidden(5, not show_power)  # 功率列

        # 统计表格（逻辑列顺序不变，仅通过可视顺序调整显示）
        self.stat_table.setColumnHidden(0, False)  # 统计项列始终显示
        self.stat_table.setColumnHidden(1, False)  # 时间列始终显示
        self.stat_table.setColumnHidden(2, not show_voltage)  # 电压列
        self.stat_table.setColumnHidden(3, not show_current)  # 电流列
        self.stat_table.setColumnHidden(4, not show_resist)  # 电阻列
        self.stat_table.setColumnHidden(5, not show_power)  # 功率列

        self._apply_visual_column_order()

    def import_csv_data(self, file_path):
        """
        导入CSV文件，提取索引和电流/电压列，显示到两列表格
        :param file_path: CSV文件路径
        :return: 导入成功返回True，失败返回False
        """
        try:
            import_data = []
            with open(file_path, 'r', encoding='utf-8-sig') as f:
                reader = csv.reader(f)
                # 获取CSV表头，判断是否包含电流/电压字段
                next(reader, None)
                headers = next(reader, None)  # 读取第二行作为表头
                if not headers:
                    raise Exception("CSV文件为空")
                # 打印调试信息
                print(f"CSV表头: {headers}")
                # 查找索引列、电流列、电压列的索引
                index_col = None
                current_col = None
                voltage_col = None
                for idx, header in enumerate(headers):
                    if header == '索引':
                        index_col = idx
                    elif header == '电流 (A)':
                        current_col = idx
                    elif header == '电压 (V)':
                        voltage_col = idx

                # 【调试】打印列索引
                print(f"【调试 import_csv_data】index_col: {index_col}, current_col: {current_col}, voltage_col: {voltage_col}")
                print(f"【调试 import_csv_data】current_mode: {self.current_mode}")

                # 验证必要列（必须有索引列 + 电流/电压列至少一个）
                if index_col is None:
                    raise Exception("CSV文件未找到索引列（支持表头：索引、序号、index）")
                if current_col is None and voltage_col is None:
                    raise Exception("CSV文件未找到电流/电压列（支持表头：电流、voltage、电压、current）")

                # 读取数据行，同时保留电流列和电压列，切换模式时仅改变显示，不丢失数据
                for row_idx, row in enumerate(reader):
                    if any('统计数据' in cell for cell in row):
                        break
                    if len(row) <= max(filter(lambda x: x is not None, [index_col, current_col, voltage_col])):
                        continue  # 跳过列数不足的行

                    # 索引值（若CSV中无索引，自动生成1,2,3...）
                    index_val = row[index_col].strip() or str(row_idx + 1)

                    # 电压列
                    if voltage_col is not None:
                        voltage_val_raw = row[voltage_col].strip()
                        try:
                            voltage_val = float(voltage_val_raw)
                        except ValueError:
                            voltage_val = 0.0
                    else:
                        voltage_val = 0.0

                    # 电流列
                    if current_col is not None:
                        current_val_raw = row[current_col].strip()
                        try:
                            current_val = float(current_val_raw)
                        except ValueError:
                            current_val = 0.0
                    else:
                        current_val = 0.0

                    # 【调试】打印前3行数据
                    if row_idx < 3:
                        print(f"【调试】第 {row_idx} 行: index={index_val}, current={current_val}, voltage={voltage_val}")

                    import_data.append([index_val, current_val, voltage_val])
                # 保持当前模式不变，仅刷新显示
            if not import_data:
                raise Exception('CSV文件有无效值')

            # 根据实际导入的列设置正确的current_mode
            if current_col is not None and voltage_col is None:
                # 只有电流数据，设置电流模式
                self.current_mode = "current"
            elif voltage_col is not None and current_col is None:
                # 只有电压数据，设置电压模式
                self.current_mode = "voltage"
            # 如果两者都有，保持原有模式不变（或者根据用户选择设置）

            self.import_data_cache = import_data.copy()
            self._render_import_table(import_data)
            self._toggle_column_visibility()  # 按模式隐藏对应列
            return True

        except Exception as e:
            print(f"CSV导入失败：{str(e)}")
            return False

    def load_history_to_main(self, file_path):
        """
        从历史记录 CSV 文件加载数据到主表格
        :param file_path: CSV文件路径
        :return: 加载成功返回True，失败返回False
        """
        try:
            print(f"【加载历史记录】开始加载: {file_path}")

            # 读取 CSV 文件
            with open(file_path, 'r', encoding='utf-8-sig') as f:
                reader = csv.reader(f)
                rows = list(reader)

            # 找到表头行和数据行
            header_row = None
            data_start_idx = 0
            data_end_idx = len(rows)

            for idx, row in enumerate(rows):
                if not row:
                    continue
                row_str = ' '.join(str(cell) for cell in row)

                # 找表头行（必须同时包含"索引"和"时间"）
                if not header_row and '索引' in row_str and '时间' in row_str:
                    header_row = row
                    data_start_idx = idx + 1
                    print(f"【加载历史记录】找到表头行，索引: {idx}")
                    continue

                # 找数据结束位置
                if header_row and ('统计数据' in row_str or '统计项' in row_str):
                    data_end_idx = idx
                    print(f"【加载历史记录】找到数据结束位置，索引: {idx}")
                    break

            if not header_row:
                raise Exception("未找到有效的表头行")

            # 解析表头，确定列索引
            time_col = None
            voltage_col = None
            current_col = None
            resist_col = None
            power_col = None

            for idx, header in enumerate(header_row):
                if '时间' in header:
                    time_col = idx
                elif '电压' in header:
                    voltage_col = idx
                elif '电流' in header:
                    current_col = idx
                elif '电阻' in header:
                    resist_col = idx
                elif '功率' in header:
                    power_col = idx

            print(f"【加载历史记录】列索引 - 时间:{time_col}, 电压:{voltage_col}, 电流:{current_col}, 电阻:{resist_col}, 功率:{power_col}")

            # 提取数据行
            data_rows = rows[data_start_idx:data_end_idx]

            # 解析数据到 finish_data 格式
            # finish_data 格式：[index, time, voltage/current, current/voltage, resistance, power]
            finish_data = []
            for row_idx, row in enumerate(data_rows):
                if not row or len(row) < max(filter(None, [time_col, voltage_col, current_col])):
                    continue

                try:
                    # 索引
                    index = row_idx + 1

                    # 时间
                    time_val = float(row[time_col]) if time_col is not None else 0.0

                    # 电压
                    voltage_val = float(row[voltage_col]) if voltage_col is not None else 0.0

                    # 电流
                    current_val = float(row[current_col]) if current_col is not None else 0.0

                    # 电阻
                    resist_val = float(row[resist_col]) if resist_col is not None and row[resist_col].strip() else 0

                    # 功率
                    power_val = float(row[power_col]) if power_col is not None and row[power_col].strip() else abs(voltage_val * current_val)

                    # 【修改】统一格式：[index, time, voltage, current, resistance, power]
                    # 不再根据模式切换列顺序
                    finish_data.append([index, time_val, voltage_val, current_val, resist_val, power_val])

                except (ValueError, IndexError) as e:
                    print(f"【加载历史记录】跳过无效行 {row_idx}: {e}")
                    continue

            if not finish_data:
                raise Exception("未找到有效的数据行")

            print(f"【加载历史记录】成功解析 {len(finish_data)} 行数据")

            # 设置 finish_data
            self.finish_data = finish_data

            # 渲染主表格
            self._render_data_table()

            # 计算并渲染统计表格
            stats_data = {}
            for col_idx in [1, 2, 3, 4, 5]:
                stats_data[col_idx] = self.calculate_column_stats(col_idx)
            self._render_stat_table(stats_data)

            # 更新列显示
            self.update_columns_based_on_checkboxes(
                self.show_voltage, self.show_current, self.show_resist, self.show_power
            )

            # 发射数据更新完成信号（触发绘图）
            self.data_update_finished.emit()

            print(f"【加载历史记录】加载完成")
            return True

        except Exception as e:
            print(f"【加载历史记录】加载失败: {e}")
            import traceback
            traceback.print_exc()
            return False

    def receive_data(self, voltage=None, current=None, resistance=None,
                     measure_delay=0.2, measure_resistance=False):
        """接收数据入口（主线程调用），支持列表或单值输入"""
        self.measure_resistance = measure_resistance
        self.measure_delay = measure_delay
        self.source_type = 'CURR' if self.current_mode == 'current' else 'VOLT'

        # 兼容列表和单值两种输入
        def to_list(v):
            if v is None:
                return []
            return v if isinstance(v, list) else [v]

        voltage_list = to_list(voltage)
        current_list = to_list(current)
        resistance_list = to_list(resistance)

        self.start_process_data.emit(voltage_list, current_list, resistance_list,
                                     measure_resistance, measure_delay, self.current_mode)

    @pyqtSlot(list)
    def on_data_processed(self, finish_data):
        """主线程：数据处理完成后更新数据表格（方案A：单点追加）"""
        if not finish_data:
            return

        # 单点模式：追加到已有数据
        if len(finish_data) == 1:
            new_row = list(finish_data[0])
            new_index = len(self.finish_data) + 1
            new_row[0] = new_index
            new_row[1] = round(self.measure_delay * new_index, 6)
            self.finish_data.append(new_row)
        else:
            # 兼容全量模式：直接替换
            self.finish_data = finish_data

        print(f'数据处理完成，共{len(self.finish_data)}行')

        # 更新数据表格（主线程安全操作）
        self._render_data_table()

        # 重新计算统计数据（基于完整 finish_data）
        stats_data = {}
        for col_idx in [1, 2, 3, 4, 5]:
            stats_data[col_idx] = self.calculate_column_stats(col_idx)
        self._render_stat_table(stats_data)

        # 根据复选框状态更新列显示
        self.update_columns_based_on_checkboxes(
            self.show_voltage, self.show_current, self.show_resist, self.show_power
        )

        print(f'【调试】发射 data_update_finished 信号前，finish_data 行数: {len(self.finish_data)}')
        self.data_update_finished.emit()

    @pyqtSlot(dict)
    def on_stats_calculated(self, stats_data):
        """主线程：统计数据计算完成后更新统计表格
        注意：始终基于完整 finish_data 重新统计，避免子线程单点统计结果覆盖整表统计结果。
        """
        recalculated_stats = {}
        for col_idx in [1, 2, 3, 4, 5]:
            recalculated_stats[col_idx] = self.calculate_column_stats(col_idx)

        self._render_stat_table(recalculated_stats)
        self.update_columns_based_on_checkboxes(
            self.show_voltage, self.show_current, self.show_resist, self.show_power
        )
        # 注意：不在这里触发绘图，由 on_data_processed 统一触发

    @pyqtSlot(str)
    def on_worker_error(self, error_msg):
        """主线程：处理子线程错误"""
        print(f"子线程错误: {error_msg}")

    def _render_data_table(self):
        """主线程：渲染数据表格（虚拟表格优化：毫秒级渲染）"""
        if self.use_virtual_table:
            # 【优化】使用虚拟表格模型，直接设置数据（毫秒级完成）
            headers = ["索引", "时间 (s)", "电压 (V)", "电流 (A)", "电阻 (Ω)", "功率 (W)"]
            self.data_model.set_data(self.finish_data, headers)
            print(f"【优化】虚拟表格渲染完成，共 {len(self.finish_data)} 行数据（毫秒级）")
            return

        # 【传统方式】使用 QTableWidget（保留兼容性，但性能较低）
        # 【优化】禁用排序和更新，提升性能
        self.data_table.setSortingEnabled(False)
        self.data_table.setUpdatesEnabled(False)

        # 清空表格
        self.data_table.setRowCount(0)

        # 【优化】根据数据量动态调整批次大小
        total_rows = len(self.finish_data)
        if total_rows == 0:
            self.data_table.setUpdatesEnabled(True)
            return

        # 动态批次大小：数据量越大，批次越大
        if total_rows < 500:
            BATCH_SIZE = 50
        elif total_rows < 2000:
            BATCH_SIZE = 100
        elif total_rows < 5000:
            BATCH_SIZE = 200
        else:
            BATCH_SIZE = 500  # 超大数据量使用更大批次

        print(f"【传统表格】开始渲染：{total_rows} 行，批次大小 {BATCH_SIZE}")

        # 【优化】预分配所有行，避免频繁 insertRow
        self.data_table.setRowCount(total_rows)

        # 【优化】分批渲染，避免一次性创建大量 QTableWidgetItem
        for batch_start in range(0, total_rows, BATCH_SIZE):
            batch_end = min(batch_start + BATCH_SIZE, total_rows)

            for row_idx in range(batch_start, batch_end):
                row_data = self.finish_data[row_idx]
                bg_color = QColor(230, 240, 255) if row_idx % 2 == 0 else QColor(255, 255, 255)

                for col_idx, value in enumerate(row_data):
                    display_value = _format_table_number(value) if isinstance(value, (int, float, np.floating)) else str(value)

                    # 创建表格项
                    item = QTableWidgetItem(display_value)
                    item.setBackground(QBrush(bg_color))
                    item.setFont(QFont("", 9))
                    item.setTextAlignment(Qt.AlignCenter)
                    self.data_table.setItem(row_idx, col_idx, item)

            # 【关键】每批次后处理事件，避免 UI 冻结
            # 但不要太频繁，否则反而降低性能
            if batch_end < total_rows and (batch_end % (BATCH_SIZE * 2) == 0):
                QApplication.processEvents()

        # 【优化】渲染完成后重新启用更新
        self.data_table.setUpdatesEnabled(True)
        self.data_table.setSortingEnabled(False)  # 保持禁用排序，提升性能

        print(f"【传统表格】渲染完成，共 {len(self.finish_data)} 行数据")

    def _render_stat_table(self, stats_data):
        """主线程：渲染统计表格"""
        stat_headers = ["统计项", "时间 (s)", "电压 (V)", "电流 (A)", "电阻 (Ω)", "功率 (W)"]

        # 构建二维统计表数据，确保与上方表格一一对应
        stat_rows = []
        for stat_item in self.stat_items:
            row = [stat_item]
            for data_col_idx in [1, 2, 3, 4, 5]:
                col_stats = stats_data.get(data_col_idx, {
                    "最小值": "N/A", "最大值": "N/A", "平均值": "N/A",
                    "标准偏差": "N/A", "变异系数": "N/A"
                })
                row.append(col_stats.get(stat_item, "N/A"))
            stat_rows.append(row)

        if self.use_virtual_table:
            self.stat_model.set_data(stat_rows, stat_headers)
            # 统计表列宽与主表完全一致
            for col_idx in range(min(6, self.data_table.model().columnCount() if self.data_table.model() else 6)):
                width = self.data_table.columnWidth(col_idx)
                if width > 0:
                    self.stat_table.setColumnWidth(col_idx, width)

            # 统计表仅显示少量统计项，收紧高度避免占据过大空间
            header_height = self.stat_table.horizontalHeader().height()
            row_height = self.stat_table.verticalHeader().defaultSectionSize()
            frame_height = self.stat_table.frameWidth() * 2
            target_height = header_height + row_height * len(stat_rows) + frame_height + 6
            self.stat_table.setMinimumHeight(target_height)
            self.stat_table.setMaximumHeight(target_height)
            print(f"【优化】虚拟统计表格渲染完成（毫秒级）")
            return

        # 【传统方式】使用 QTableWidget（保留兼容性）
        self.stat_table.setColumnCount(0)
        self.stat_table.setRowCount(0)
        self.stat_table.setColumnCount(len(stat_headers))
        self.stat_table.setRowCount(len(stat_rows))
        self.stat_table.setHorizontalHeaderLabels(stat_headers)
        self.stat_table.verticalHeader().hide()

        for col_idx, width in enumerate(self.column_widths):
            self.stat_table.setColumnWidth(col_idx, width)

        for row_idx, row_data in enumerate(stat_rows):
            for col_idx, value in enumerate(row_data):
                item = QTableWidgetItem(value)
                item.setBackground(QBrush(QColor(255, 240, 200)))
                item.setFont(QFont("", 9, QFont.Bold))
                item.setTextAlignment(Qt.AlignCenter)
                if col_idx in [2, 3, 4, 5]:
                    item.setForeground(QColor(255, 0, 0))
                self.stat_table.setItem(row_idx, col_idx, item)

    def clear_data(self):
        """清空所有数据（包括 finish_data）"""
        # 清空数据（数据存储在 finish_data 中）
        self.finish_data = []

        # 清空表格
        if self.use_virtual_table:
            self.data_model.clear_data()
            self.stat_model.clear_data()
        else:
            self.data_table.setRowCount(0)
            self.stat_table.setRowCount(0)

    def clear_display(self):
        """只清空表格显示，不清空 finish_data"""
        # 只清空表格显示
        if self.use_virtual_table:
            self.data_model.clear_data()
            self.stat_model.clear_data()
        else:
            self.data_table.setRowCount(0)
            self.stat_table.setRowCount(0)

    def get_source_list(self):
        """
        根据当前模式和import_table中未隐藏的列，提取源列表数据
        :return: 源值列表（float类型），若提取失败返回空列表
        """
        source_list = []
        row_count = self.import_table.rowCount()
        if row_count == 0:
            print("警告：导入表格为空，无法获取源列表")
            return source_list

        if self.current_mode == 'voltage':
            target_col = 2
        else:
            target_col = 1

        # 检查列是否有效（存在且未隐藏）
        if target_col >= self.import_table.columnCount():
            print(f"警告：目标列{target_col}超出表格列数，无法获取源列表")
            return source_list

        if self.import_table.isColumnHidden(target_col):
            print(f"警告：目标列{target_col}已隐藏，无法获取源列表")
            return source_list

        # 提取数据
        valid_count = 0
        for row_idx in range(row_count):
            item = self.import_table.item(row_idx, target_col)
            if not item or not item.text().strip():
                continue  # 跳过空单元格
            try:
                value = float(item.text().strip())
                source_list.append(value)
                valid_count += 1
                if row_idx < 3:
                    print(f"【调试 get_source_list】第 {row_idx} 行，列 {target_col}，值: '{item.text().strip()}' -> {value}")
            except ValueError:
                print(f"警告：第{row_idx + 1}行数据 '{item.text().strip()}' 不是有效数字，已跳过")
                continue

        if len(source_list) < 2:
            print(f"警告：源列表数据不足（当前{len(source_list)}个点），至少需要2个点")
        else:
            print(f"成功获取源列表，共{len(source_list)}个数据点")

        return source_list

    def _toggle_column_visibility(self):
        """按当前模式隐藏对应列：电压模式隐藏电流列，电流模式隐藏电压列"""
        if self.current_mode == 'current':
            # 电流模式：显示电流列（索引1），隐藏电压列（索引2）
            self.import_table.setColumnHidden(1, False)  # 电流列显示
            self.import_table.setColumnHidden(2, True)  # 电压列隐藏
        else:
            # 电压模式：隐藏电流列（索引1），显示电压列（索引2）
            self.import_table.setColumnHidden(1, True)  # 电流列隐藏
            self.import_table.setColumnHidden(2, False)  # 电压列显示

    def _render_import_table(self, import_data):
        """将导入的数据渲染到两列表格"""
        # 【调试】打印接收到的数据
        if import_data:
            print(f"【调试 _render_import_table】接收到 {len(import_data)} 行数据")
            if len(import_data) > 0:
                print(f"【调试 _render_import_table】第一行: {import_data[0]}")
            if len(import_data) > 1:
                print(f"【调试 _render_import_table】第二行: {import_data[1]}")

        # 清空表格原有数据
        print(f"【调试 _render_import_table】清空前行数: {self.import_table.rowCount()}")
        self.import_table.setRowCount(0)
        print(f"【调试 _render_import_table】清空后行数: {self.import_table.rowCount()}")

        # 插入数据，设置样式
        for row_idx, (index_val, current_val, voltage_val) in enumerate(import_data):
            self.import_table.insertRow(row_idx)
            # 交替行背景色（增强可读性）
            bg_color = QColor(230, 240, 255) if row_idx % 2 == 0 else QColor(255, 255, 255)
            # 索引列（第0列）
            index_item = QTableWidgetItem(str(index_val))
            index_item.setBackground(QBrush(bg_color))
            index_item.setFont(QFont("", 9))
            index_item.setTextAlignment(Qt.AlignCenter)
            self.import_table.setItem(row_idx, 0, index_item)
            # 电流列（第1列）
            target_item = QTableWidgetItem(str(current_val))
            target_item.setBackground(QBrush(bg_color))
            target_item.setFont(QFont("", 9))
            target_item.setTextAlignment(Qt.AlignCenter)
            self.import_table.setItem(row_idx, 1, target_item)
            # 电压列（第2列）
            voltage_item = QTableWidgetItem(str(voltage_val))
            voltage_item.setBackground(QBrush(bg_color))
            voltage_item.setFont(QFont("", 9))
            voltage_item.setTextAlignment(Qt.AlignCenter)
            self.import_table.setItem(row_idx, 2, voltage_item)

        # 【调试】验证表格内容
        print(f"【调试 _render_import_table】填充完成，最终行数: {self.import_table.rowCount()}")
        if self.import_table.rowCount() > 0:
            item_0_1 = self.import_table.item(0, 1)
            item_0_2 = self.import_table.item(0, 2)
            print(f"【调试 _render_import_table】第0行，列1（电流）: {item_0_1.text() if item_0_1 else 'None'}")
            print(f"【调试 _render_import_table】第0行，列2（电压）: {item_0_2.text() if item_0_2 else 'None'}")

    # -------------------------- 图表数据映射（修正为目标列索引）--------------------------
    def get_plot_data(self):
        """默认状态下获取电流电压的数据（线程安全：返回数据副本）"""
        if not self.finish_data:
            return [], [], "", ""

        try:
            if self.current_mode == "current":
                x_data = [row[3] for row in self.finish_data]  # X轴：电流（A）
                y_data = [row[2] for row in self.finish_data]  # Y轴：电压（V）
                x_label = "电流（A）"
                y_label = "电压（V）"
            else:
                x_data = [row[2] for row in self.finish_data]  # X轴：电压（V）
                y_data = [row[3] for row in self.finish_data]  # Y轴：电流（A）
                x_label = "电压（V）"
                y_label = "电流（A）"

            # 返回数据副本，避免绘图时数据被修改
            return list(x_data), list(y_data), x_label, y_label
        except Exception as e:
            print(f"获取绘图数据时出错: {e}")
            return [], [], "", ""

    def get_time_series_data(self):
        """获取单选时的时间列数据和其他数据（线程安全：返回数据副本）"""
        if not self.finish_data:
            return [], {}

        try:
            data_map = {
                'voltage': [],
                'current': [],
                'resistance': [],
                'power': []
            }
            time_data = [row[1] for row in self.finish_data]

            data_map['voltage'] = [row[2] for row in self.finish_data]
            data_map['current'] = [row[3] for row in self.finish_data]
            data_map['resistance'] = [row[4] for row in self.finish_data]
            data_map['power'] = [row[5] for row in self.finish_data]

            # 返回数据副本
            return list(time_data), {k: list(v) for k, v in data_map.items()}
        except Exception as e:
            print(f"获取时间序列数据时出错: {e}")
            return [], {}

    def calculate_column_stats(self, col_idx):
        """基于完整 finish_data 计算列统计数据（调用公共统计函数）"""
        col_data = _extract_numeric_column_values(self.finish_data, col_idx)
        return _calculate_stats_from_values(col_data)

    def switch_to_current_mode(self):
        self.current_mode = "current"
        self._update_import_table_headers()  # 更新表头
        self._toggle_column_visibility()  # 切换电流电压列
        self._apply_visual_column_order()  # 同步主表/统计表可视列顺序

    def switch_to_voltage_mode(self):
        self.current_mode = "voltage"
        self._update_import_table_headers()  # 更新表头
        self._toggle_column_visibility()  # 切换电流电压列
        self._apply_visual_column_order()  # 同步主表/统计表可视列顺序

    def _export_table_to_csv(self, csv_path, show_voltage, show_current, show_resist, show_power):
        """导出表格全部内容到CSV：第一部分原始数据，第二部分统计数据"""
        # 【调试】检查 finish_data
        print(f"【调试 _export_table_to_csv】finish_data 行数: {len(self.finish_data)}")
        if self.finish_data:
            print(f"【调试 _export_table_to_csv】第一行数据: {self.finish_data[0]}")
        else:
            print("【调试 _export_table_to_csv】警告：finish_data 为空！")

        with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)

            columns_map = {
                0: "索引",
                1: "时间 (s)",
                2: "电压 (V)",
                3: "电流 (A)",
                4: "电阻 (Ω)",
                5: "功率 (W)"
            }

            selected_cols = [0, 1]  # 索引和时间列始终包含
            selected_col_names = [columns_map[0], columns_map[1]]
            if show_voltage:
                selected_cols.append(2)
                selected_col_names.append(columns_map[2])
            if show_current:
                selected_cols.append(3)  # 修复：应该是 3 而不是 2
                selected_col_names.append(columns_map[3])  # 修复：应该是 3 而不是 2
            if show_resist:
                selected_cols.append(4)
                selected_col_names.append(columns_map[4])
            if show_power:
                selected_cols.append(5)
                selected_col_names.append(columns_map[5])

            stat_cols = selected_cols[1:]
            stat_col_names = selected_col_names[1:]

            # -------------------------- 3. 导出原始数据 --------------------------
            # 写入原始数据表头
            if self.current_mode == "current":
                writer.writerow([f"原始数据（电流模式）"])
            else:
                writer.writerow([f"原始数据（电压模式）"])
            writer.writerow(selected_col_names)  # 动态表头

            # 写入原始数据行（仅保留选中的列）
            print(f"【调试 _export_table_to_csv】准备写入 {len(self.finish_data)} 行数据")
            for row in self.finish_data:
                filtered_row = [row[col_idx] for col_idx in selected_cols]
                writer.writerow(filtered_row)
            print(f"【调试 _export_table_to_csv】数据写入完成")

            # 写入空行分隔
            writer.writerow([])

            # 写入统计数据表头
            if self.current_mode == "current":
                writer.writerow([f"统计数据（电流模式）"])
            else:
                writer.writerow([f"统计数据（电压模式）"])

            # 统计表格表头：统计项 + 选中的列（不包含索引）
            stat_col_names = ["统计项"] + stat_col_names
            writer.writerow(stat_col_names)

            # 写入统计数据行（仅计算选中列的统计值，不包含索引列）
            for stat_item in self.stat_items:
                stat_row = [stat_item]  # 第一列是统计项（如"最小值"）
                # 遍历选中的列（跳过索引列）
                for col_idx in stat_cols:
                    col_stats = self.calculate_column_stats(col_idx)
                    stat_row.append(col_stats[stat_item])
                writer.writerow(stat_row)

    def get_list_min_max(self):
        """获取导入列表扫描数据的最小值和最大值（用于左上角范围标签）"""
        if not self.current_mode:
            return 0, 10, 'V'

        if not self.import_data_cache:
            return 0, 10, 'A' if self.current_mode == 'current' else 'V'

        try:
            if self.current_mode == 'voltage':
                values = [float(row[2]) for row in self.import_data_cache if len(row) > 2]
                unit = 'V'
            else:
                values = [float(row[1]) for row in self.import_data_cache if len(row) > 1]
                unit = 'A'

            if not values:
                return 0, 10, unit

            min_val = round(min(values), 2)
            max_val = round(max(values), 2)
            return min_val, max_val, unit
        except Exception as e:
            print(f"获取列表扫描最值失败: {e}")
            return 0, 10, 'A' if self.current_mode == 'current' else 'V'
