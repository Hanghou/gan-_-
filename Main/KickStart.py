import os.path
import re
import sys
# 添加项目根目录到搜索路径
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
import pyqtgraph as pg
import pyvisa
import threading
from datetime import datetime
from PyQt5.QtCore import Qt, pyqtSignal, QDir, QTimer
from PyQt5.QtWidgets import (QApplication, QMainWindow, QMessageBox, QButtonGroup, QLineEdit, QTableWidgetItem,
                             QFileDialog, QDialog, QDialogButtonBox, QLabel, QTableView)
from PyQt5.QtGui import QFont, QDoubleValidator
from GUI.KickStartGUI import Ui_MainWindow
from Main.DeviceFactory import KeithleyDeviceFactory
from Main.Device2400 import Keithley2400, MeasurementSignals2400, MeasurementThread2400
from Main.Device2500 import Keithley2500, MeasurementSignals2500, MeasurementThread2500
from Main.DataHandler import TableDataHandler
from GUI.connect_dev import Ui_Form1
from GUI.Widget2500 import Widget2500  # 导入 2500 界面
from Main.HistoryManager import HistoryManager

# 辅助函数：从 QLineEdit 读取数字
def get_float_value(lineedit):
    """从 QLineEdit 读取浮点数（优先 text，其次 placeholderText）"""
    try:
        text = lineedit.text().strip()
        if not text:
            text = lineedit.placeholderText().strip()
        if not text:
            return 0.0
        # 提取数字部分（支持科学计数法）
        match = re.search(r'[-+]?[0-9]*\.?[0-9]+([eE][-+]?[0-9]+)?', text)
        if match:
            return float(match.group())
        return 0.0
    except (ValueError, AttributeError):
        return 0.0

# 从字符串中提取数值（简化版）
def re_value(string):
    """从字符串中提取数值"""
    try:
        if not string or not string.strip():
            return 0.0
        # 提取数字部分（支持科学计数法）
        match = re.search(r'[-+]?[0-9]*\.?[0-9]+([eE][-+]?[0-9]+)?', str(string))
        if match:
            return float(match.group())
        return 0.0
    except (ValueError, TypeError):
        return 0.0

# 有效数字格式化（保留）
def format_num(value):
    str_value=str(value)
    if '.' in str_value:
        int_num,decimal_num=str_value.split('.',1)
        if len(decimal_num)>6:
            decimal_num=decimal_num[:6]
         # 移除小数部分末尾多余的零
        decimal_num=decimal_num.rstrip('0')
        if not decimal_num:
            return int_num
        return f'{int_num}.{decimal_num}'
    return str_value

# 智能格式化数值（根据大小自动选择格式）
def smart_format_number(value):
    """
    智能格式化数值：
    - 整数：显示为整数（如 1, 10, 100）
    - 很小的数（< 0.001）：使用科学计数法（如 1.0e-4）
    - 普通小数：显示为小数，最多保留三位小数（如 0.5, 1.234）
    """
    try:
        num = float(value)

        # 检查是否为整数
        if num == int(num):
            return str(int(num))

        # 检查是否为很小的数（绝对值 < 0.001）
        if abs(num) < 0.001 and num != 0:
            return f"{num:.1e}"

        # 普通小数：最多保留三位小数，去除末尾的零
        formatted = f"{num:.3f}"
        # 去除末尾的零和小数点
        formatted = formatted.rstrip('0').rstrip('.')
        return formatted

    except (ValueError, TypeError):
        return str(value)

# 单位换算配置（内部统一使用基础单位：V / A）
UNIT_FACTORS = {
    'V': 1.0,
    'mV': 1e-3,
    'μV': 1e-6,
    'A': 1.0,
    'mA': 1e-3,
    'μA': 1e-6,
}

SOURCE_UNIT_OPTIONS = {
    'voltage': ['V', 'mV', 'μV'],
    'current': ['A', 'mA', 'μA']
}

LIMIT_UNIT_OPTIONS = {
    'voltage': ['A', 'mA', 'μA'],
    'current': ['V', 'mV', 'μV']
}

DEFAULT_BASE_VALUES = {
    'voltage': {'start': 0.0, 'stop': 5.0, 'level': 5.0, 'limit': 0.1},
    'current': {'start': 0.0, 'stop': 0.1, 'level': 0.1, 'limit': 5.0}
}

# 添加设备子窗体
class DeviceConnectDialog(QDialog,Ui_Form1):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setupUi(self)
        self.setWindowTitle('连接设备')
        self.setModal(True)     #拟态窗口，阻止主窗口操作

        # 设置窗口图标（继承主窗口图标）
        if parent and hasattr(parent, 'windowIcon'):
            self.setWindowIcon(parent.windowIcon())

        # 绑定按钮事件
        self.buttonBox.accepted.connect(self.accept)
        self.buttonBox.rejected.connect(self.reject)

        # 初始化状态：显示加载提示
        self.comboBox.addItem('正在扫描设备，请稍候...')
        self.buttonBox.button(QDialogButtonBox.Ok).setEnabled(False)

        # 使用QTimer延迟加载，让窗口先显示（100ms后开始加载）
        QTimer.singleShot(100, self.load_devices_async_parallel)

    def load_devices_async_parallel(self):
        """异步 + 并行加载设备列表（不阻塞UI）"""
        from PyQt5.QtCore import QThread, pyqtSignal
        from concurrent.futures import ThreadPoolExecutor, as_completed

        class DeviceLoaderThread(QThread):
            """设备加载线程（在后台执行，不阻塞主线程）"""
            devices_loaded = pyqtSignal(list)  # 信号：设备列表加载完成
            error_occurred = pyqtSignal(str)   # 信号：加载出错

            def run(self):
                """线程执行的主方法"""
                try:
                    # 初始化VISA资源管理器
                    rm = pyvisa.ResourceManager()
                    devices = rm.list_resources()

                    if not devices:
                        self.devices_loaded.emit([])
                        return

                    def query_device(dev):
                        """查询单个设备信息（并行执行）"""
                        try:
                            device = rm.open_resource(dev)
                            device.timeout = 1000  # 减少超时时间到1秒
                            idn = device.query("*IDN?").strip()
                            device.close()
                            print(f'设备 {dev} 查询成功: {idn}')
                            return (dev, idn)
                        except Exception as e:
                            print(f'设备 {dev} 查询失败: {e}')
                            return (dev, None)

                    # 使用线程池并行查询设备（最多5个线程同时工作）
                    device_list = []
                    with ThreadPoolExecutor(max_workers=5) as executor:
                        # 提交所有查询任务
                        futures = {executor.submit(query_device, dev): dev for dev in devices}
                        # 按完成顺序收集结果
                        for future in as_completed(futures):
                            device_list.append(future.result())

                    # 发送结果到主线程
                    self.devices_loaded.emit(device_list)

                except Exception as e:
                    # 发送错误信息到主线程
                    self.error_occurred.emit(str(e))

        # 创建并启动加载线程
        self.loader_thread = DeviceLoaderThread()
        self.loader_thread.devices_loaded.connect(self.on_devices_loaded)
        self.loader_thread.error_occurred.connect(self.on_load_error)
        self.loader_thread.start()

    def on_devices_loaded(self, device_list):
        """设备列表加载完成的回调（主线程中执行）"""
        self.comboBox.clear()

        if not device_list:
            self.comboBox.addItem('未发现任何VISA设备')
            self.buttonBox.button(QDialogButtonBox.Ok).setEnabled(False)
            return

        # 填充设备列表，显示设备型号
        for dev, idn in device_list:
            if idn:
                # 检测设备型号
                model = "未知型号"
                if "2400" in idn:
                    model = "2400 源表"
                elif "2500" in idn or "DMM6500" in idn:
                    model = "2500 万用表"

                self.comboBox.addItem(f"{dev} - {model}")
            else:
                self.comboBox.addItem(dev)

        # 启用OK按钮
        self.buttonBox.button(QDialogButtonBox.Ok).setEnabled(True)
        print(f'设备列表加载完成，共 {len(device_list)} 个设备')

    def on_load_error(self, error_msg):
        """加载出错的回调（主线程中执行）"""
        self.comboBox.clear()
        self.comboBox.addItem(f"加载失败: {error_msg}")
        self.buttonBox.button(QDialogButtonBox.Ok).setEnabled(False)
        print(f'设备加载失败: {error_msg}')

    def get_selected_device(self):
        """获取用户选择的设备地址"""
        selected_text = self.comboBox.currentText()
        # comboBox 格式为 "USB0::...::INSTR - 2400 源表"，用 " - " 分隔
        if " - " in selected_text:
            return selected_text.split(" - ")[0].strip()
        return selected_text


# 历史记录功能辅助类
class HistoryWidget:
    """历史记录功能辅助类（不继承 QWidget，直接操作主窗口中的 UI 控件）"""
    def __init__(self, history_manager, table_handler, parent_window):
        self.history_manager = history_manager
        self.table_handler = table_handler
        self.parent_window = parent_window
        self.init_ui()

    def init_ui(self):
        """初始化界面（绑定信号）"""
        # 绑定历史记录列表的点击事件
        self.parent_window.listWidget_history.itemClicked.connect(self.on_history_selected)

        # 绑定按钮事件
        self.parent_window.pushButton_refresh_history.clicked.connect(self.refresh_history_list)
        self.parent_window.pushButton_clear_all_history.clicked.connect(self.clear_all_history)
        self.parent_window.pushButton_load_history.clicked.connect(self.load_to_main)
        self.parent_window.pushButton_delete_history.clicked.connect(self.delete_history)
        self.parent_window.pushButton_export_history.clicked.connect(self.export_history)

        # 初始加载历史列表
        self.refresh_history_list()

    def refresh_history_list(self):
        """刷新历史记录列表"""
        self.parent_window.listWidget_history.clear()
        history_list = self.history_manager.load_history_list()

        if not history_list:
            self.parent_window.listWidget_history.addItem("暂无历史记录")
            return

        for item in history_list:
            display_text = f"{item['filename']}\n{item['mtime_str']}"
            self.parent_window.listWidget_history.addItem(display_text)
            # 存储完整信息
            list_item = self.parent_window.listWidget_history.item(
                self.parent_window.listWidget_history.count() - 1
            )
            list_item.setData(Qt.UserRole, item)

    def on_history_selected(self, item):
        """历史记录选中事件"""
        item_data = item.data(Qt.UserRole)
        if not item_data:
            return

        filename = item_data['filename']

        try:
            data_rows, metadata = self.history_manager.load_history_data(filename)

            # 更新扫描信息（使用 QLineEdit 控件）
            self.parent_window.lineEdit_scan_mode.setText(metadata.get('scan_mode', '未知'))
            self.parent_window.lineEdit_range_info.setText(metadata.get('range_info', '未知'))
            self.parent_window.lineEdit_scan_time.setText(item_data['mtime_str'])
            self.parent_window.lineEdit_file_size.setText(f"{item_data['size']} 字节")

            # 显示预览（前20行）
            self._display_preview(data_rows)

        except Exception as e:
            QMessageBox.warning(self.parent_window, "错误", f"加载数据失败: {e}")


    def _display_preview(self, data_rows):
        """显示数据预览"""
        if not data_rows:
            return

        # 【调试】打印前 10 行数据，看看实际内容
        print("=" * 50)
        print(f"总行数: {len(data_rows)}")
        print("前 10 行数据:")
        for idx, row in enumerate(data_rows[:10]):
            print(f"第 {idx} 行: {row}")
        print("=" * 50)

        # 找到原始数据的表头行和数据结束位置
        header_row = None
        data_start_idx = 0
        data_end_idx = len(data_rows)

        for idx, row in enumerate(data_rows):
            # 跳过空行
            if not row or all(not str(cell).strip() for cell in row):
                continue

            # 找表头行（必须同时包含"索引"和"时间"，避免误识别标题行）
            if not header_row:
                row_str = ' '.join(str(cell) for cell in row)
                print(f"检查第 {idx} 行: {row_str}")  # 调试
                # 【修复】更精确的表头识别：必须同时包含"索引"和"时间"
                if '索引' in row_str and '时间' in row_str:
                    header_row = row
                    data_start_idx = idx + 1
                    print(f"找到表头行，索引: {idx}, 内容: {header_row}")  # 调试
                    continue

            # 找数据结束位置（遇到空行或"统计数据"标题）
            if header_row:
                row_str = ' '.join(str(cell) for cell in row)
                if '统计数据' in row_str or '统计项' in row_str:
                    data_end_idx = idx
                    print(f"找到数据结束位置，索引: {idx}")  # 调试
                    break

        print(f"data_start_idx: {data_start_idx}, data_end_idx: {data_end_idx}")  # 调试

        if not header_row:
            # 如果没找到表头，使用默认表头
            header_row = ['索引', '时间', '电压', '电流', '电阻', '功率']
            data_start_idx = 0

        # 提取数据部分（前20行）
        preview_data = data_rows[data_start_idx:min(data_start_idx + 20, data_end_idx)]

        # 过滤掉空行
        preview_data = [row for row in preview_data if row and any(str(cell).strip() for cell in row)]

        print(f"预览数据行数: {len(preview_data)}")  # 调试
        if preview_data:
            print(f"第一行数据: {preview_data[0]}")  # 调试

        # 设置表格
        self.parent_window.tableWidget_history_preview.setRowCount(len(preview_data))
        self.parent_window.tableWidget_history_preview.setColumnCount(len(header_row))
        self.parent_window.tableWidget_history_preview.setHorizontalHeaderLabels(header_row)

        # 填充数据
        for row_idx, row in enumerate(preview_data):
            for col_idx, value in enumerate(row):
                if col_idx < len(header_row):
                    # 格式化数值显示
                    display_value = self._format_preview_value(value, col_idx, header_row)
                    item = QTableWidgetItem(display_value)
                    item.setTextAlignment(Qt.AlignCenter)
                    self.parent_window.tableWidget_history_preview.setItem(row_idx, col_idx, item)

        # 计算实际数据点数（不包含空行和表头）
        # 注意：data_start_idx 已经指向数据行的起始位置（表头行的下一行）
        total_points = data_end_idx - data_start_idx  # 数据行数量
        # 减去空行数量
        empty_lines = sum(1 for row in data_rows[data_start_idx:data_end_idx]
                         if not row or all(not str(cell).strip() for cell in row))
        total_points -= empty_lines

        print(f"【调试】data_start_idx={data_start_idx}, data_end_idx={data_end_idx}, empty_lines={empty_lines}")
        print(f"计算的数据点数: {total_points}")  # 调试

        self.parent_window.lineEdit_data_points.setText(str(total_points))

    def _format_preview_value(self, value, col_idx, header_row):
        """
        格式化预览表格中的数值显示
        :param value: 原始值
        :param col_idx: 列索引
        :param header_row: 表头行（用于判断列类型）
        :return: 格式化后的字符串
        """
        # 获取列名
        if col_idx >= len(header_row):
            return str(value)

        col_name = header_row[col_idx]

        # 尝试转换为浮点数
        try:
            num_value = float(value)
        except (ValueError, TypeError):
            return str(value)

        # 根据列名格式化
        if '电阻' in col_name or 'Ω' in col_name:
            # 电阻列：科学计数法，保留6位小数
            return f"{num_value:.6e}"
        elif '功率' in col_name or 'W' in col_name:
            # 功率列：科学计数法，保留6位小数
            return f"{num_value:.6e}"
        else:
            # 其他列：保持原样
            return str(value)

    def load_to_main(self):
        """加载到主界面"""
        current_item = self.parent_window.listWidget_history.currentItem()
        if not current_item:
            QMessageBox.warning(self.parent_window, "提示", "请先选择一条历史记录")
            return

        item_data = current_item.data(Qt.UserRole)
        if not item_data:
            return

        filename = item_data['filename']
        filepath = item_data['filepath']

        try:
            # 使用新的加载方法，将数据加载到主表格
            success = self.table_handler.load_history_to_main(filepath)

            if success:
                QMessageBox.information(self.parent_window, "成功", f"已加载历史记录: {filename}")
                # 切换到表格页（索引1）
                if hasattr(self.parent_window, 'tabWidget'):
                    self.parent_window.tabWidget.setCurrentIndex(1)
            else:
                QMessageBox.warning(self.parent_window, "失败", "加载历史记录失败")

        except Exception as e:
            QMessageBox.critical(self.parent_window, "错误", f"加载失败: {e}")
            import traceback
            traceback.print_exc()

    def delete_history(self):
        """删除历史记录"""
        current_item = self.parent_window.listWidget_history.currentItem()
        if not current_item:
            QMessageBox.warning(self.parent_window, "提示", "请先选择一条历史记录")
            return

        item_data = current_item.data(Qt.UserRole)
        if not item_data:
            return

        filename = item_data['filename']

        # 二次确认
        reply = QMessageBox.question(
            self.parent_window, "确认删除",
            f"确定要删除历史记录吗？\n{filename}",
            QMessageBox.Yes | QMessageBox.No
        )

        if reply == QMessageBox.Yes:
            success = self.history_manager.delete_history(filename)
            if success:
                self.refresh_history_list()
                self._clear_preview()
                QMessageBox.information(self.parent_window, "成功", "历史记录已删除")

    def clear_all_history(self):
        """清空所有历史记录"""
        # 二次确认
        reply = QMessageBox.question(
            self.parent_window, "确认清空",
            "确定要清空所有历史记录吗？此操作不可恢复！",
            QMessageBox.Yes | QMessageBox.No
        )

        if reply == QMessageBox.Yes:
            self.history_manager.clear_all_history()
            self.refresh_history_list()
            self._clear_preview()
            QMessageBox.information(self.parent_window, "成功", "所有历史记录已清空")

    def _clear_preview(self):
        """清空预览区域"""
        self.parent_window.lineEdit_scan_mode.setText("")
        self.parent_window.lineEdit_range_info.setText("")
        self.parent_window.lineEdit_data_points.setText("")
        self.parent_window.lineEdit_scan_time.setText("")
        self.parent_window.lineEdit_file_size.setText("")
        self.parent_window.tableWidget_history_preview.setRowCount(0)
        self.parent_window.tableWidget_history_preview.setColumnCount(0)

    def export_history(self):
        """导出历史记录（简化版：直接导出 CSV，不弹出选择对话框）"""
        current_item = self.parent_window.listWidget_history.currentItem()
        if not current_item:
            QMessageBox.warning(self.parent_window, "提示", "请先选择一条历史记录")
            return

        item_data = current_item.data(Qt.UserRole)
        if not item_data:
            return

        filename = item_data['filename']
        source_filepath = item_data['filepath']

        # 弹出文件保存对话框
        default_filename = filename  # 使用原文件名作为默认名称
        save_path, _ = QFileDialog.getSaveFileName(
            self.parent_window,
            "导出历史记录",
            default_filename,
            "CSV 文件 (*.csv)"
        )

        if not save_path:
            return  # 用户取消

        # 确保文件扩展名为 .csv
        if not save_path.endswith('.csv'):
            save_path += '.csv'

        try:
            # 直接复制 CSV 文件
            import shutil
            shutil.copy2(source_filepath, save_path)

            QMessageBox.information(
                self.parent_window,
                "成功",
                f"历史记录已导出到：\n{save_path}"
            )

        except Exception as e:
            QMessageBox.critical(
                self.parent_window,
                "错误",
                f"导出失败: {e}"
            )


class MyMainWindow(QMainWindow, Ui_MainWindow):
    def __init__(self):
        super().__init__()
        self.setupUi(self)

        # 设置窗口图标
        self.set_window_icon()

        self.groupBox_29.hide()
        self.groupBox_5.hide()
        self.enable_label.hide()
        self.current_scan_mode="LIN"
        self.current_mode="voltage"

        # 设备控制相关（新架构）
        self.device = None  # 设备实例（可能是 2400 或 2500）
        self.device_type = None  # 设备类型（'2400' 或 '2500'）
        self.keithley = None  # 兼容旧代码，指向 self.device
        self.is_scanning=False          #扫描状态标识
        self.bind_device_signals()      #绑定设备控制信号
        self.is_paused = False          # 标记是否扫描停止

        # 创建信号对象（根据设备类型动态创建）
        self.signals = None  # 将在连接设备时初始化
        # 测量线程引用
        self.measurement_thread = None

        # 用于异步检查线程状态的定时器（完全异步停止机制）
        self.stop_check_timer = QTimer()
        self.stop_check_timer.setSingleShot(False)  # 重复检查
        self.stop_check_timer.timeout.connect(self._check_thread_stopped)

        # 用于延迟绘图的定时器（避免频繁绘图导致卡顿和崩溃）
        self.plot_timer = QTimer()
        self.plot_timer.setSingleShot(True)  # 单次触发
        self.plot_timer.timeout.connect(self._delayed_plot)
        self.pending_plot = False  # 是否有待执行的绘图
        self.is_plotting = False  # 是否正在绘图（防止并发）
        self.plot_lock = threading.Lock()  # 绘图锁

        # 【优化】替换 QTableWidget 为 QTableView（虚拟表格，性能提升 50-100 倍）
        self._replace_tables_with_virtual_views()

        # 初始化表格
        self.table_handler = TableDataHandler(
            data_table=self.tableWidget,  # 第一个表格（原始数据）
            stat_table=self.tableWidget3,  # 第二个表格（统计信息）
            import_table=self.tableWidget_2,    #小表格的的导入与显示
            parent = self
        )

        # 【优化】连接表格处理器的数据更新完成信号
        self.table_handler.data_update_finished.connect(self.on_table_data_updated)

        # 初始化历史记录管理器
        self.history_manager = HistoryManager()

        # 初始化历史记录界面（直接使用 UI 中的控件）
        self.history_widget = HistoryWidget(self.history_manager, self.table_handler, self)

        # 【新增】创建 2500 万用表界面（初始隐藏）
        self.device_2500_widget = None  # 2500 界面实例
        self._init_2500_interface()  # 初始化 2500 界面

        # 【关键】使用 QStackedWidget 管理界面切换
        from PyQt5.QtWidgets import QStackedWidget
        self.interface_stack = QStackedWidget()
        self.interface_stack.addWidget(self.centralWidget())  # 添加 2400 界面（索引 0）
        self.interface_stack.addWidget(self.device_2500_widget)  # 添加 2500 界面（索引 1）
        self.setCentralWidget(self.interface_stack)  # 设置 stack 为中央部件
        self.interface_stack.setCurrentIndex(0)  # 默认显示 2400 界面

        # 【新增】创建界面切换控件
        self._create_interface_switcher()

        # 【开发测试】添加快捷键：F12 切换到 2500 界面预览，F11 切换回 2400 界面
        from PyQt5.QtWidgets import QShortcut
        from PyQt5.QtGui import QKeySequence
        self.shortcut_2500_preview = QShortcut(QKeySequence("F12"), self)
        self.shortcut_2500_preview.activated.connect(self._preview_2500_interface)
        self.shortcut_2400_preview = QShortcut(QKeySequence("F11"), self)
        self.shortcut_2400_preview.activated.connect(self._show_2400_interface)
        print("【开发提示】按 F12 预览 2500 界面，按 F11 返回 2400 界面")

        # 实现按钮互斥
        #电压电流模式
        self.button_group1 = QButtonGroup(self)
        self.button_group1.addButton(self.Voltage_pushButton)
        self.button_group1.addButton(self.Electric_pushButton)
        self.button_group1.setExclusive(True)
        self.Voltage_pushButton.clicked.connect(self.voltage_push_button_click)
        self.Electric_pushButton.clicked.connect(self.electric_push_button_click)
        self.update_all()
        # 扫描方向
        self.button_group5= QButtonGroup(self)
        self.button_group5.addButton(self.UpDown_checkBox)
        self.button_group5.addButton(self.DownUp_checkBox)
        self.button_group5.setExclusive(True)
        #线性对数模式
        self.button_group2 = QButtonGroup(self)
        self.button_group2.addButton(self.Linear_pushButton)
        self.button_group2.addButton(self.Logarithmic_pushButton)
        self.button_group2.setExclusive(True)
        self.Linear_pushButton.clicked.connect(self.linear_push_button_click)
        self.Logarithmic_pushButton.clicked.connect(self.logarithmic_push_button_click)
        # 前后面版模式
        self.button_group3 = QButtonGroup(self)
        self.button_group3.addButton(self.FRONt_pushButton)
        self.button_group3.addButton(self.REAR_pushButton)
        self.button_group3.setExclusive(True)
        # 2线4线模式
        self.button_group4 = QButtonGroup(self)
        self.button_group4.addButton(self.TwoLine_pushButton)
        self.button_group4.addButton(self.FourLine_pushButton)
        self.button_group4.setExclusive(True)
        # 初始化单位选择控件（按 QtDesigner/pyuic 风格新增）
        self._init_unit_selectors()

        # 默认选中按钮（确保首次启动有单位）
        self.UpDown_checkBox.setChecked(True)
        self.Voltage_pushButton.setChecked(True)
        self.Voltage_pushButton.click()
        self.Linear_pushButton.setChecked(True)
        self.linear_push_button_click()
        self.FRONt_pushButton.setChecked(True)
        self.TwoLine_pushButton.setChecked(True)
        # 绑定Chu_pushButton点击事件
        self.Chu_pushButton.clicked.connect(self.chu_push_button_click)
        # 扫描点数信号绑定
        self.ScanCount_lineEdit.editingFinished.connect(self.update_step_label)
        self.ScanCount_lineEdit.editingFinished.connect(self.update_range_label)
        # 左侧显示
        self.Start_lineEdit.editingFinished.connect(self.update_range_label)  # 电压电流范围显示
        self.Stop_lineEdit.editingFinished.connect(self.update_range_label)  # 电压电流范围显示
        self.StepL_lineEdit.editingFinished.connect(self.update_step_label)  # 步长
        self.LimitV_lineEdit.editingFinished.connect(self.update_limit_label)  # 限值
        self.MS_lineEdit.editingFinished.connect(self.update_ms_label)
        # 测量模式
        self.update_all()

        # QLineEdit的最大值限值
        self.range_config={
            'voltage':{
                "200 V":("200 V",210),
                "20 V":("21 V",21),
                "2 V": ("2.1 V", 2.1),
                "200 mV": ("0.21 V", 0.21),
                "自动": ("210 V", 210),
                "最佳适配": ("210 V", 210)
            },
            'current':{
                "1 A": ("1.05 A", 1.05),
                "100 mA": ("0.105 A", 0.105),
                "10 mA": ("0.0105 A", 0.0105),
                "1 mA": ("0.00105 A", 0.00105),
                "100 μA": ("0.000105 A", 0.000105),
                "10 μA": ("1.05E-05 A", 1.05E-05),
                "1 μA": ("1.05E-06 A", 1.05E-06),
                "自动": ("1.05 A", 1.05),
                "最佳适配": ("1.05 A", 1.05)
            },
            'nplc':10
        }

        self.init_all_lineedit()    #初始化所有lineedit

        # 初始化通用设置参数
        self.init_general_settings()
        #绑定电压与功率、电阻的按钮
        self.Voltage_checkBox.stateChanged.connect(self.update_pr_disable)
        self.update_pr_disable()
        #绑定设备勾选按钮 初始化时更新设备状态
        self.controllable_widgets=[
            # 单选按钮相关
            self.Voltage_pushButton, self.Electric_pushButton,
            self.Linear_pushButton, self.Logarithmic_pushButton,
            # 移除了FrontP_pushButton和BackP_pushButton的引用
            self.TwoLine_pushButton, self.FourLine_pushButton,
            # combox按钮相关
            self.Mode_comboBox,self.Range2_comboBox,self.Range_comboBox,
            self.Range2_comboBox_2,self.Range_comboBox_2,

            self.AutoZero_comboBox,
            # QLineEdit相关
            self.Start_lineEdit,self.Stop_lineEdit,
            self.Elevel_lineEdit,
            # check单选按钮相关
            self.Current_checkBox,self.Voltage_checkBox,
            self.Power_checkBox,self.Resistant_checkBox
        ]
        self.checkBox.stateChanged.connect(self.update_device_btn)
        self.update_device_btn()
        # 绑定测量设置变化信号
        self.bind_checkbox_signals()
        # 绑定模式选择事件
        self.Mode_comboBox.currentIndexChanged.connect(self.on_mode_combo_changed)
        self.on_mode_combo_changed()
        # 绑定测量源量程电压电流选择事件
        self.Range_comboBox.currentIndexChanged.connect(lambda :self.on_range_changed('voltage'))
        self.Range2_comboBox.currentIndexChanged.connect(lambda :self.on_range_changed('current'))
        #输入框完成信号
        self.Start_lineEdit.editingFinished.connect(self.validate_all_inputs)
        self.Stop_lineEdit.editingFinished.connect(self.validate_all_inputs)
        self.Elevel_lineEdit.editingFinished.connect(self.validate_all_inputs)
        #测量窗口框的动态绑定
        self.Window_lineEdit.editingFinished.connect(self.window_line_edit_changed)
        # 初始化
        self.on_range_changed('voltage')
        # 绑定导出按钮
        self.pushButton_table.clicked.connect(self.export_table_to_csv)  # 导出表格
        self.pushButton_expic.clicked.connect(self.export_graph_to_image)  # 导出图像
        # 绑定导入文件按钮
        self.pushButton.clicked.connect(self.show_import_dialog)

        # 创建左下角状态显示Label
        self.create_status_label()

        # 【新增】配置 2400 图表样式（白色背景 + 网格）
        self.configure_2400_chart()

    def show_device_dialog(self):
        """显示设备选择对话框，并用选中的地址连接设备"""
        dialog = DeviceConnectDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            # 获取用户选择的设备地址
            device_address = dialog.get_selected_device()
            if not device_address or "未发现" in device_address or "失败" in device_address:
                QMessageBox.warning(self, "警告", "请选择有效的设备")
                return
            self.connect_device(device_address)     #连接Keithley 2400设备

    def create_status_label(self):
        """创建左下角状态显示Label"""
        from PyQt5.QtWidgets import QLabel, QStatusBar

        # 如果主窗口没有statusBar，创建一个
        if not self.statusBar():
            status_bar = QStatusBar(self)
            self.setStatusBar(status_bar)

        # 创建状态Label
        self.status_label = QLabel("就绪")
        self.status_label.setFont(QFont("Microsoft YaHei", 12))

        # 添加到statusBar的左侧
        self.statusBar().addWidget(self.status_label)

    def update_status_label(self, text):
        """更新左下角状态显示"""
        if hasattr(self, 'status_label'):
            self.status_label.setText(text)

    def configure_2400_chart(self):
        """配置 2400 图表样式（白色背景 + 网格，与 2500 保持一致）"""
        if hasattr(self, 'graphicsView_2'):
            # 设置白色背景
            self.graphicsView_2.setBackground('w')

            # 显示网格（x 和 y 轴，透明度 0.3）
            self.graphicsView_2.showGrid(x=True, y=True, alpha=0.3)

            # 设置坐标轴标签颜色为黑色（适配白色背景）
            self.graphicsView_2.getAxis('left').setPen('k')
            self.graphicsView_2.getAxis('bottom').setPen('k')
            self.graphicsView_2.getAxis('left').setTextPen('k')
            self.graphicsView_2.getAxis('bottom').setTextPen('k')


    def _replace_tables_with_virtual_views(self):
        """
        【优化】将 QTableWidget 替换为 QTableView（虚拟表格）
        性能提升：渲染时间从秒级降至毫秒级（50-100 倍提升）
        """
        from PyQt5.QtWidgets import QTableView

        # 1. 替换主数据表格（tableWidget）
        old_table = self.tableWidget
        parent_layout = old_table.parent().layout()

        # 创建新的 QTableView
        new_table = QTableView(old_table.parent())
        new_table.setObjectName("tableWidget")
        new_table.setStyleSheet(old_table.styleSheet())

        # 替换布局中的控件
        for i in range(parent_layout.count()):
            if parent_layout.itemAt(i).widget() == old_table:
                parent_layout.removeWidget(old_table)
                parent_layout.insertWidget(i, new_table)
                old_table.deleteLater()
                break

        self.tableWidget = new_table

        # 2. 替换统计表格（tableWidget3）
        old_stat_table = self.tableWidget3
        parent_layout_stat = old_stat_table.parent().layout()

        new_stat_table = QTableView(old_stat_table.parent())
        new_stat_table.setObjectName("tableWidget3")
        new_stat_table.setStyleSheet(old_stat_table.styleSheet())

        for i in range(parent_layout_stat.count()):
            if parent_layout_stat.itemAt(i).widget() == old_stat_table:
                parent_layout_stat.removeWidget(old_stat_table)
                parent_layout_stat.insertWidget(i, new_stat_table)
                old_stat_table.deleteLater()
                break

        self.tableWidget3 = new_stat_table

    def set_window_icon(self):
        """设置窗口图标（支持开发环境和打包后环境）"""
        try:
            # 获取资源文件的基础路径
            if getattr(sys, 'frozen', False):
                # 打包后环境：使用 PyInstaller 的临时目录
                base_path = sys._MEIPASS
            else:
                # 开发环境：使用相对路径
                base_path = os.path.join(os.path.dirname(__file__), '..')

            # 构建图标文件路径
            icon_path = os.path.join(base_path, 'Data', 'logo1.ico')
            icon_path = os.path.abspath(icon_path)

            # 检查文件是否存在
            if os.path.exists(icon_path):
                from PyQt5.QtGui import QIcon
                self.setWindowIcon(QIcon(icon_path))
                print(f"窗口图标设置成功: {icon_path}")
            else:
                print(f"警告：图标文件不存在: {icon_path}")
        except Exception as e:
            print(f"设置窗口图标时出错: {e}")


    def bind_device_signals(self):
        """绑定设备控制按钮信号"""
        self.AddEqu_pushButton.clicked.connect(self.show_device_dialog)  # 绑定"添加设备"按钮
        self.DelEqu_pushButton.clicked.connect(self.disconnect_device)
        self.Run_pushButton.clicked.connect(self.start_measurement)
        self.Stop_scan_pushButton.clicked.connect(self.stop_measurement)  # 绑定停止按钮

    def connect_device(self, device_address):
        """连接 Keithley 设备（使用工厂模式，自动识别型号）"""
        try:
            # 先检测设备型号（不重复打开连接，直接用地址中的信息或快速查询）
            model = KeithleyDeviceFactory.detect_device_model(device_address)

            if model == "2400":
                from Main.Device2400 import Keithley2400
                self.device = Keithley2400()
            elif model == "2500":
                from Main.Device2500 import Keithley2500
                self.device = Keithley2500()
            else:
                QMessageBox.critical(self, "错误", f"不支持的设备型号，设备地址: {device_address}")
                return

            self.device_type = self.device.device_type

            # 连接设备
            import time
            time.sleep(0.5)  # 等待设备资源释放
            success = self.device.connected(device_address)

            if success:
                # 兼容旧代码
                self.keithley = self.device

                # 根据设备类型初始化信号和界面
                if self.device_type == '2400':
                    self.signals = MeasurementSignals2400()
                    self.signals.data_received.connect(self.update_data)
                    self.signals.measurement_finished.connect(self.on_measurement_finished)
                    self._show_2400_interface()  # 显示 2400 界面
                    QMessageBox.information(self, "成功", f"已连接到 Keithley 2400 源表\n地址：{device_address}")
                elif self.device_type == '2500':
                    self.signals = MeasurementSignals2500()
                    self._show_2500_interface()  # 显示 2500 界面
                    QMessageBox.information(self, "成功", f"已连接到 Keithley 2500 万用表\n地址：{device_address}")

                # 更新界面状态
                self.checkBox.setChecked(True)
                self.AddEqu_pushButton.setEnabled(False)
                self.DelEqu_pushButton.setEnabled(True)
                if self.device_type == '2400':
                    self.Run_pushButton.setEnabled(True)
            else:
                QMessageBox.critical(self, "失败", f"无法连接设备：{device_address}")

        except Exception as e:
            QMessageBox.critical(self, "错误", f"连接设备时发生错误：{str(e)}")
            print(f"连接设备错误: {e}")

    def disconnect_device(self):
        """断开设备连接"""
        if self.device and self.device.is_connected:
            self.device.disconnect()
            self.device = None
            self.device_type = None
            self.keithley = None
            self.signals = None

            QMessageBox.information(self, '成功', '设备已断开连接')
            self.AddEqu_pushButton.setEnabled(True)
            self.DelEqu_pushButton.setEnabled(False)
            self.Run_pushButton.setEnabled(False)
        else:
            QMessageBox.information(self, '失败', '设备未连接')

    def get_scan_parameters(self):
        """从界面获取扫描/偏置模式参数（统一换算到基础单位）"""
        source_type = 'VOLT' if self.Voltage_pushButton.isChecked() else 'CURR'
        mode_type=self.mode_type
        scan_mode=self.current_scan_mode
        dire_scan=self.get_dire_scan()

        start_unit = self._get_start_unit()
        stop_unit = self._get_stop_unit()
        level_unit = self._get_level_unit()
        limit_unit = self._get_limit_unit()

        start = self._get_base_input_value(self.Start_lineEdit, start_unit)
        stop = self._get_base_input_value(self.Stop_lineEdit, stop_unit)
        level = self._get_base_input_value(self.Elevel_lineEdit, level_unit)

        num_points = re_value(self.ScanCount_lineEdit.text() if self.ScanCount_lineEdit.text() else self.ScanCount_lineEdit.placeholderText())
        if num_points <= 1:
            step = 0.0
        else:
            step = (stop - start) / (num_points - 1)

        nplc = re_value(self.NPLC_lineEdit.text() if self.NPLC_lineEdit.text() else self.NPLC_lineEdit.placeholderText())
        source_list=self.table_handler.get_source_list() if self.mode_type=='LIST' else []
        compliance = self._get_base_input_value(self.LimitV_lineEdit, limit_unit)
        repeat_count=re_value(self.RepeatT_lineEdit.text() if self.RepeatT_lineEdit.text() else self.RepeatT_lineEdit.placeholderText())
        measure_delay=re_value(self.Delay_lineEdit.text() if self.Delay_lineEdit.text() else self.Delay_lineEdit.placeholderText())
        range_yuan_text = self.Range_comboBox.currentText() if self.current_mode == "voltage" else self.Range_comboBox_2.currentText()
        range_ce_text=self.Range2_comboBox.currentText() if self.current_mode == "voltage" else self.Range2_comboBox_2.currentText()
        panel=self.get_duan_zi_stat()
        outoff=self.Outoff_comboBox.currentText()
        zero_mode=self.get_auto_zero_value()
        two_four_ways=self.get_write_mode()
        return {
            'mode_type': mode_type,
            'source_type': source_type,
            'dire_scan':dire_scan,
            'start': start,
            'step' : step,
            'stop': stop,
            'level':level,
            'scan_mode':scan_mode,
            'num_points': num_points,
            'compliance': compliance,
            'nplc': nplc,
            'repeat_count': repeat_count,
            'measure_delay': measure_delay,
            'range_yuan_text': range_yuan_text,
            'range_ce_text': range_ce_text,
            'zero_mode': zero_mode,
            'two_four_ways': two_four_ways,
            'measure_resistance': self.Resistant_checkBox.isChecked(),
            'source_list': source_list,
            'panel':panel,
            'outoff':outoff
        }

    def start_measurement(self):
        """启动扫描/偏置模式的持续测量（适配整合后的函数）"""
        if not self.keithley.is_connected:
            QMessageBox.warning(self, "警告", "请先连接设备")
            return
        if self.is_scanning:
            QMessageBox.information(self, "提示", "测量正在进行中")
            return

        try:
            # 开始新扫描前，总是清空旧数据
            self.table_handler.clear_data()  # 清空 finish_data 和表格显示
            if hasattr(self, 'graphicsView_2'):
                self.graphicsView_2.clear()

            # 获取参数（返回字典，区分模式类型）
            params = self.get_scan_parameters()

            self.keithley.configure_mode(
                mode_type=params['mode_type'],
                source_type= params['source_type'],
                source_list=params['source_list'],
                scan_mode=params['scan_mode'],
                dire_scan=params['dire_scan'],
                start=params['start'],
                stop=params['stop'],
                step=params['step'],
                level=params['level'],
                compliance=params['compliance'],
                range_yuan_text=params['range_yuan_text'],  # 原设置量程
                range_ce_text=params['range_ce_text'],
                zero_mode=params['zero_mode'],
                two_four_ways=params['two_four_ways'],
                panel=params['panel'],
                outoff=params['outoff'],
                nplc=params['nplc'],
                num_points=params['num_points'],
                repeat_count=params['repeat_count'],
                measure_delay=params['measure_delay'],
                measure_resistance=params['measure_resistance']
            )

            # 根据设备类型创建测量线程
            if self.device_type == '2400':
                self.measurement_thread = MeasurementThread2400(
                    keithley=self.keithley,
                    mode_type=params['mode_type'],
                    measure_delay=params['measure_delay'],
                    measure_resistance=params['measure_resistance'],
                    num_points=params['num_points'],
                    signals=self.signals
                )
            elif self.device_type == '2500':
                # 2500 的测量线程（待实现）
                QMessageBox.warning(self, '提示', '2500 万用表功能正在开发中')
                return
            else:
                QMessageBox.warning(self, '错误', '未知的设备类型')
                return

            print('---------------配置完成，准备扫描---------------------')
            self.measurement_thread.start()

            # 4. 执行持续测量
            self.is_scanning = True
            self.is_paused = False

            # 【优化】更新UI状态
            self.Run_pushButton.setText('扫描中...')
            self.Run_pushButton.setEnabled(False)  # 禁用扫描按钮
            self.Stop_scan_pushButton.setText('停止')
            self.Stop_scan_pushButton.setEnabled(True)
            self.update_status_label('正在扫描')

            print('-----------扫描中-------------')

        except Exception as e:
            QMessageBox.critical(self, "错误", f"测量失败: {str(e)}")
            print(f"启动测量时发生错误: {e}")
            import traceback
            traceback.print_exc()

            # 【关键】清理线程和状态，回到状态1
            self.is_scanning = False
            self.is_paused = False
            self.Run_pushButton.setText("扫描")
            self.Run_pushButton.setEnabled(True)
            self.Stop_scan_pushButton.setText("停止")
            self.Stop_scan_pushButton.setEnabled(True)
            self.update_status_label(f"错误：{str(e)}")

            # 如果线程已创建但启动失败，清理引用
            if hasattr(self, 'measurement_thread') and self.measurement_thread:
                self.measurement_thread = None

            # 尝试关闭设备输出（避免设备处于异常状态）
            try:
                if self.keithley.is_connected:
                    self.keithley.smu.write(":OUTP OFF")
            except:
                pass


    def stop_measurement(self):
        """停止测量或清空数据（根据按钮文本判断）"""
        button_text = self.Stop_scan_pushButton.text()

        if button_text == '停止':
            # 情况1：正在扫描，点击停止
            if not self.is_scanning and not self.is_paused:
                QMessageBox.warning(self, '警告', '未有设备进行扫描')
                return

            # 改为段末安全停止：只请求停止，不立即 ABORT
            try:
                self.keithley.request_stop()
            except Exception as e:
                print(f"请求设备安全停止时出错: {e}")

            if self.measurement_thread:
                try:
                    self.measurement_thread.stop()
                except Exception as e:
                    print(f"请求测量线程停止时出错: {e}")

            if self.mode_type == 'BIAS':
                print("【偏置模式】用户点击停止，保存历史记录")
                self.save_to_history()

            self.is_paused = True
            self.is_scanning = False
            self.Run_pushButton.setText('扫描')
            self.Run_pushButton.setEnabled(True)
            self.Stop_scan_pushButton.setText('清空')
            self.Stop_scan_pushButton.setEnabled(True)
            self.update_status_label('等待当前段完成后停止')

            print("【状态2→状态3】已请求安全停止，等待当前段完成")

            if self.measurement_thread and self.measurement_thread.is_alive():
                self.stop_check_timer.start(100)
            else:
                self.measurement_thread = None

        elif button_text == '清空':
            # 情况2：扫描已停止，点击清空
            # 只清空表格和图表的显示，保留 finish_data（用于历史记录）
            self.table_handler.clear_display()  # 使用 clear_display 而不是 clear_data
            if hasattr(self, 'graphicsView_2'):
                self.graphicsView_2.clear()

            # 更新UI状态（回到状态1）
            self.Stop_scan_pushButton.setText('停止')
            self.Stop_scan_pushButton.setEnabled(True)
            self.update_status_label('就绪')

            self.is_paused = False

            print("【状态3→状态1】显示已清空（数据保留），回到就绪状态")

            # 停止定时器（如果正在运行）
            if self.stop_check_timer.isActive():
                self.stop_check_timer.stop()

    def _check_thread_stopped(self):
        """异步检查线程是否已停止（避免阻塞GUI线程）"""
        if self.measurement_thread is None:
            # 线程引用已清空，停止定时器
            self.stop_check_timer.stop()
            return

        if not self.measurement_thread.is_alive():
            # 线程已结束，清理引用并停止定时器
            self.measurement_thread = None
            self.stop_check_timer.stop()
            print("【异步检查】测量线程已安全结束并清理")
        # 如果线程还在运行，继续检查（定时器会继续触发）

    def update_data(self, voltage, current, resistance):
        """
        接收测量线程的数据（信号槽）
        数据流向：测量线程 → 主窗口 → 表格处理器
        """
        print('voltage:',voltage,'\n' 'current:' ,current , '\n' ,'resistance:' , resistance)
        params=self.get_scan_parameters()
        measure_resistance = params['measure_resistance']
        measure_delay = params['measure_delay']

        # 将数据传递给表格处理器（写入表格）
        # 表格处理器会在数据处理完成后发射 data_update_finished 信号
        self.table_handler.receive_data(voltage, current, resistance, measure_delay, measure_resistance)

    def on_table_data_updated(self):
        """
        表格数据更新完成的回调（由 table_handler.data_update_finished 信号触发）
        在这里触发绘图，保持清晰的数据流向
        """
        print("【主窗口】表格数据更新完成，触发绘图")

        # 检查此时 finish_data 的状态
        if self.table_handler.finish_data:
            print(f"【调试 on_table_data_updated】第一行数据: {self.table_handler.finish_data[0]}")

        # 历史记录保存策略：
        # 1. BIAS 模式：等待用户点击停止时保存
        # 2. SCAN/LIST 模式：只有达到配置点数后，才保存完整结果，避免分段测量时保存半成品
        if self.mode_type == 'BIAS':
            print("【偏置模式】跳过自动保存，等待用户停止")
        else:
            params = self.get_scan_parameters()
            expected_points = int(params.get('num_points', 0)) if params.get('num_points', 0) else 0
            actual_points = len(self.table_handler.finish_data)

            if expected_points > 0 and actual_points >= expected_points:
                print(f"【自动保存】数据点已完整：{actual_points}/{expected_points}，保存历史记录")
                self.save_to_history()
            else:
                print(f"【自动保存】跳过保存：当前 {actual_points}/{expected_points} 个点，尚未完整")

        # 使用延迟绘图机制，避免频繁重绘
        self._schedule_plot()

    def on_measurement_finished(self):
        """测量完成回调（完全异步，不阻塞GUI）"""
        print("【主线程】测量完成")
        # 线程会在后台自然结束（daemon线程）
        self.measurement_thread = None
        # 停止检查定时器（如果正在运行）
        if self.stop_check_timer.isActive():
            self.stop_check_timer.stop()

        self.is_scanning = False
        self.is_paused = True
        self.Run_pushButton.setText('扫描')
        self.Run_pushButton.setEnabled(True)
        self.Stop_scan_pushButton.setText('清空')
        self.Stop_scan_pushButton.setEnabled(True)
        self.update_status_label('扫描完成')

    def save_to_history(self):
        """保存当前数据到历史记录"""
        try:
            # 检查 finish_data 是否有数据
            if self.table_handler.finish_data:
                print(f"【调试】第一行数据: {self.table_handler.finish_data[0]}")
            else:
                print("【调试】警告：finish_data 为空！")

            # 获取扫描参数
            params = self.get_scan_parameters()

            # 【修复】根据 mode_type 构建不同的元数据
            if self.mode_type == 'BIAS':
                # 偏置模式：使用固定的偏置值
                bias_level = params.get('level', 0)
                unit = 'V' if params['source_type'] == 'VOLT' else 'A'
                metadata = {
                    'scan_mode': 'BIAS',
                    'range_info': {
                        'start': bias_level,
                        'stop': bias_level,
                        'unit': unit
                    },
                    'timestamp': datetime.now(),
                    'show_voltage': self.Voltage_checkBox.isChecked(),
                    'show_current': self.Current_checkBox.isChecked(),
                    'show_resist': self.Resistant_checkBox.isChecked(),
                    'show_power': self.Power_checkBox.isChecked()
                }
            elif self.mode_type == 'LIST':
                # 列表扫描模式
                metadata = {
                    'scan_mode': 'LIST',
                    'range_info': {
                        'start': params['start'],
                        'stop': params['stop'],
                        'unit': 'V' if params['source_type'] == 'VOLT' else 'A'
                    },
                    'timestamp': datetime.now(),
                    'show_voltage': self.Voltage_checkBox.isChecked(),
                    'show_current': self.Current_checkBox.isChecked(),
                    'show_resist': self.Resistant_checkBox.isChecked(),
                    'show_power': self.Power_checkBox.isChecked()
                }
            else:
                # 扫描模式（线性/对数）
                metadata = {
                    'scan_mode': self.current_scan_mode,  # 'LIN' 或 'LOG'
                    'range_info': {
                        'start': params['start'],
                        'stop': params['stop'],
                        'unit': 'V' if params['source_type'] == 'VOLT' else 'A'
                    },
                    'timestamp': datetime.now(),
                    'show_voltage': self.Voltage_checkBox.isChecked(),
                    'show_current': self.Current_checkBox.isChecked(),
                    'show_resist': self.Resistant_checkBox.isChecked(),
                    'show_power': self.Power_checkBox.isChecked()
                }

            # 保存
            success = self.history_manager.save_scan_result(
                self.table_handler, metadata
            )

            if success:
                print("历史记录保存成功")
                # 刷新历史列表（如果 history_widget 已创建）
                if hasattr(self, 'history_widget'):
                    self.history_widget.refresh_history_list()
            else:
                print("历史记录保存失败")

        except Exception as e:
            print(f"保存历史记录时出错: {e}")
            import traceback
            traceback.print_exc()



    def enable_all(self):
        """启用所有可控控件"""
        for widget in self.controllable_widgets:
            widget.setEnabled(True)

    def disable_all(self):
        """禁用所有可控控件"""
        for widget in self.controllable_widgets:
            widget.setEnabled(False)

    def update_device_btn(self):
        """更新设备状态和控件可用性"""
        if self.checkBox.isChecked():
            self.enable_all()
            self.groupBox_6.show()
            self.enable_label.hide()
        else:
            self.disable_all()
            self.groupBox_6.hide()
            self.enable_label.show()
            # 即使禁用状态，也确保勾选框本身可以操作
            self.checkBox.setEnabled(True)


    def update_all(self):
        self.update_range_label()
        self.update_step_label()
        self.update_limit_label()
        self.update_ms_label()

    def on_mode_combo_changed(self):
        # 获取当前选中的选项文本（推荐，直观易维护）
        current_mode = self.Mode_comboBox.currentText()

        # 示例1：选择“扫描模式”时，启用扫描相关控件
        if current_mode == "扫描":
            self.mode_type='SCAN'
            self.groupBox_35.show()
            self.groupBox_11.show()
            self.groupBox_12.show()
            self.groupBox_13.show()
            self.groupBox_14.show()
            self.groupBox_33.hide()
            self.groupBox_32.hide()
            self.update_all()
        if current_mode == '偏置':
            self.mode_type='BIAS'
            self.groupBox_35.hide()
            self.ValueSc_lineEdit.setText(self.Elevel_lineEdit.placeholderText())
            self.Step_label.hide()
            self.Step_lineEdit.hide()
            self.groupBox_11.hide()
            self.groupBox_12.hide()
            self.groupBox_13.hide()
            self.groupBox_14.hide()
            self.groupBox_33.hide()
            self.groupBox_32.show()

        if current_mode == '列表扫描':
            self.mode_type='LIST'
            self.groupBox_35.hide()
            self.Step_label.hide()
            self.Step_lineEdit.hide()
            self.groupBox_11.hide()
            self.groupBox_12.hide()
            self.groupBox_13.hide()
            self.groupBox_14.hide()
            self.groupBox_33.show()
            self.groupBox_32.hide()
            self.update_range_label()
            self.update_step_label()
            self.update_limit_label()
            self.update_all()

    def on_range_changed(self,mode):
        if mode=='voltage':
            combo = self.Range_comboBox
            config = self.range_config['voltage']
        else:
            combo = self.Range2_comboBox
            config = self.range_config["current"]
        selected_text = combo.currentText()
        _, max_value = config.get(selected_text, ("请输入数值", float("inf")))

        self.set_input_validators(max_value)
        self.validate_all_inputs(max_value)
        self.update_input_placeholders()
        self.update_all()

    def _init_unit_selectors(self):
        """初始化单位下拉框"""
        self.start_unit_mode_values = {'voltage': 'V', 'current': 'A'}
        self.stop_unit_mode_values = {'voltage': 'V', 'current': 'A'}
        self.level_unit_mode_values = {'voltage': 'V', 'current': 'A'}
        self.limit_unit_mode_values = {'voltage': 'A', 'current': 'V'}

        self.SourceUnit_comboBox.currentIndexChanged.connect(self.on_start_unit_changed)
        self.StopUnit_comboBox.currentIndexChanged.connect(self.on_stop_unit_changed)
        self.LevelUnit_comboBox.currentIndexChanged.connect(self.on_level_unit_changed)
        self.LimitUnit_comboBox.currentIndexChanged.connect(self.on_limit_unit_changed)
        self._refresh_unit_selectors()

    def _convert_lineedit_text_unit(self, lineedit, old_unit, new_unit):
        text = lineedit.text().strip()
        if not text:
            return
        try:
            old_value = re_value(text)
            base_value = self._to_base_unit(old_value, old_unit)
            new_value = self._from_base_unit(base_value, new_unit)
            lineedit.setText(self._format_display_value(new_value))
        except Exception:
            pass

    def _get_start_unit(self):
        return self.SourceUnit_comboBox.currentText().strip() or ('A' if self.current_mode == 'current' else 'V')

    def _get_stop_unit(self):
        return self.StopUnit_comboBox.currentText().strip() or ('A' if self.current_mode == 'current' else 'V')

    def _get_level_unit(self):
        return self.LevelUnit_comboBox.currentText().strip() or ('A' if self.current_mode == 'current' else 'V')

    def _get_limit_unit(self):
        return self.LimitUnit_comboBox.currentText().strip() or ('V' if self.current_mode == 'current' else 'A')

    def _to_base_unit(self, value, unit):
        return float(value) * UNIT_FACTORS.get(unit, 1.0)

    def _from_base_unit(self, value, unit):
        factor = UNIT_FACTORS.get(unit, 1.0)
        return float(value) / factor if factor else float(value)

    def _format_display_value(self, value):
        return smart_format_number(value)

    def _refresh_unit_selectors(self):
        source_units = SOURCE_UNIT_OPTIONS[self.current_mode]
        limit_units = LIMIT_UNIT_OPTIONS[self.current_mode]
        start_value = self.start_unit_mode_values.get(self.current_mode, source_units[0])
        stop_value = self.stop_unit_mode_values.get(self.current_mode, source_units[0])
        level_value = self.level_unit_mode_values.get(self.current_mode, source_units[0])
        limit_value = self.limit_unit_mode_values.get(self.current_mode, limit_units[0])

        self.SourceUnit_comboBox.blockSignals(True)
        self.SourceUnit_comboBox.clear()
        self.SourceUnit_comboBox.addItems(source_units)
        self.SourceUnit_comboBox.setCurrentText(start_value if start_value in source_units else source_units[0])
        self.SourceUnit_comboBox.blockSignals(False)

        self.StopUnit_comboBox.blockSignals(True)
        self.StopUnit_comboBox.clear()
        self.StopUnit_comboBox.addItems(source_units)
        self.StopUnit_comboBox.setCurrentText(stop_value if stop_value in source_units else source_units[0])
        self.StopUnit_comboBox.blockSignals(False)

        self.LevelUnit_comboBox.blockSignals(True)
        self.LevelUnit_comboBox.clear()
        self.LevelUnit_comboBox.addItems(source_units)
        self.LevelUnit_comboBox.setCurrentText(level_value if level_value in source_units else source_units[0])
        self.LevelUnit_comboBox.blockSignals(False)

        self.LimitUnit_comboBox.blockSignals(True)
        self.LimitUnit_comboBox.clear()
        self.LimitUnit_comboBox.addItems(limit_units)
        self.LimitUnit_comboBox.setCurrentText(limit_value if limit_value in limit_units else limit_units[0])
        self.LimitUnit_comboBox.blockSignals(False)

        self.update_all()

    def on_start_unit_changed(self):
        old_unit = self.start_unit_mode_values.get(self.current_mode, self._get_start_unit())
        new_unit = self._get_start_unit()
        self._convert_lineedit_text_unit(self.Start_lineEdit, old_unit, new_unit)
        self.start_unit_mode_values[self.current_mode] = new_unit
        self.update_input_placeholders()
        self.update_all()

    def on_stop_unit_changed(self):
        old_unit = self.stop_unit_mode_values.get(self.current_mode, self._get_stop_unit())
        new_unit = self._get_stop_unit()
        self._convert_lineedit_text_unit(self.Stop_lineEdit, old_unit, new_unit)
        self.stop_unit_mode_values[self.current_mode] = new_unit
        self.update_input_placeholders()
        self.update_all()

    def on_level_unit_changed(self):
        old_unit = self.level_unit_mode_values.get(self.current_mode, self._get_level_unit())
        new_unit = self._get_level_unit()
        self._convert_lineedit_text_unit(self.Elevel_lineEdit, old_unit, new_unit)
        self.level_unit_mode_values[self.current_mode] = new_unit
        self.update_input_placeholders()
        self.update_all()

    def on_limit_unit_changed(self):
        old_unit = self.limit_unit_mode_values.get(self.current_mode, self._get_limit_unit())
        new_unit = self._get_limit_unit()
        self._convert_lineedit_text_unit(self.LimitV_lineEdit, old_unit, new_unit)
        self.limit_unit_mode_values[self.current_mode] = new_unit
        self.update_limit_label()

    def _get_display_value(self, lineedit, unit):
        text = lineedit.text().strip() if hasattr(lineedit, 'text') else ''
        if text:
            return re_value(text)
        return re_value(lineedit.placeholderText())

    def _get_base_input_value(self, lineedit, unit):
        return self._to_base_unit(self._get_display_value(lineedit, unit), unit)

    def _get_range_display_limit(self, unit):
        if self.current_mode == 'voltage':
            selected_text = self.Range_comboBox.currentText()
            max_base = self.range_config['voltage'].get(selected_text, (None, float('inf')))[1]
        else:
            selected_text = self.Range2_comboBox.currentText()
            max_base = self.range_config['current'].get(selected_text, (None, float('inf')))[1]
        return self._from_base_unit(max_base, unit) if max_base != float('inf') else max_base

    def _get_default_display_value(self, key, unit):
        base_value = DEFAULT_BASE_VALUES[self.current_mode][key]
        return self._format_display_value(self._from_base_unit(base_value, unit))

    def _format_scpi_value(self, value):
        value = float(value)
        if value == 0:
            return '0'
        if 0 < abs(value) <= 10:
            return format_num(f'{value:.12f}'.rstrip('0').rstrip('.'))
        return f'{value:.6e}'

    def _convert_list_value_for_display(self, value, unit):
        return self._from_base_unit(value, unit)

    def _get_list_display_range(self, min_val, max_val, unit):
        display_min = self._convert_list_value_for_display(min_val, unit)
        display_max = self._convert_list_value_for_display(max_val, unit)
        return display_min, display_max

    def get_dire_scan(self):
        if self.UpDown_checkBox.isChecked():
            return 'UP'
        elif self.DownUp_checkBox.isChecked():
            return 'DOWN'

    def get_auto_zero_value(self):
        """当自动归零ComboBox变化时，配置自动归零模式"""
        select_zero={
            '打开':'ON',
            '关闭':'OFF',
            '一次':'ONCE'
        }
        zero_value=self.AutoZero_comboBox.currentText()
        return select_zero[zero_value]

    def get_duan_zi_stat(self):
        if self.FRONt_pushButton.isChecked():
            return '前面板'
        elif self.REAR_pushButton.isChecked():
            return '后面板'

    def get_write_mode(self):
        if self.TwoLine_pushButton.isChecked():
            return 'OFF'
        elif self.FourLine_pushButton.isChecked():
            return 'ON'

    def set_input_validators(self,max_value):
        # 清除旧的验证器
        inputs=[self.Start_lineEdit,self.Stop_lineEdit,self.Elevel_lineEdit]
        for input_box in inputs:
            input_box.setValidator(None)
        if max_value != float('inf'):
            start_max = self._from_base_unit(max_value, self._get_start_unit())
            stop_max = self._from_base_unit(max_value, self._get_stop_unit())
            level_max = self._from_base_unit(max_value, self._get_level_unit())

            validator_start = QDoubleValidator(-float("inf"), start_max, 12)
            validator_stop = QDoubleValidator(-float("inf"), stop_max, 12)
            validator_level = QDoubleValidator(-float("inf"), level_max, 12)
            for validator in [validator_start, validator_stop, validator_level]:
                validator.setNotation(QDoubleValidator.StandardNotation)

            self.Start_lineEdit.setValidator(validator_start)
            self.Stop_lineEdit.setValidator(validator_stop)
            self.Elevel_lineEdit.setValidator(validator_level)

    def validate_all_inputs(self,max_value=None):
        if max_value is None:
            if self.Range_comboBox.isVisible() or self.Voltage_pushButton.isChecked():
                max_value = self.range_config["voltage"].get(self.Range_comboBox.currentText(), (None, float("inf")))[1]
            else:
                max_value = self.range_config["current"].get(self.Range2_comboBox.currentText(), (None, float("inf")))[1]
        if max_value == float("inf"):
            return

        input_configs = [
            (self.Start_lineEdit, self._get_start_unit()),
            (self.Stop_lineEdit, self._get_stop_unit()),
            (self.Elevel_lineEdit, self._get_level_unit())
        ]
        for input_box, unit in input_configs:
            text = input_box.text().strip()
            if not text:
                continue
            try:
                value = float(text)
                display_max = self._from_base_unit(max_value, unit)
                if value > display_max:
                    input_box.setText(format_num(display_max))
            except ValueError:
                input_box.clear()

        # 额外规则：停止值换算到基础单位后必须大于开始值
        start_text = self.Start_lineEdit.text().strip()
        stop_text = self.Stop_lineEdit.text().strip()
        if start_text and stop_text:
            start_base = self._get_base_input_value(self.Start_lineEdit, self._get_start_unit())
            stop_base = self._get_base_input_value(self.Stop_lineEdit, self._get_stop_unit())
            if stop_base <= start_base:
                QMessageBox.warning(self, '输入范围错误', '停止值必须大于开始值。')
                self.Stop_lineEdit.clear()


    def window_line_edit_changed(self):
        nplc_value=re_value(self.NPLC_lineEdit.placeholderText())
        window_value=round(nplc_value*16.667,3)
        self.Window_lineEdit.setPlaceholderText(f"{str(window_value)} ms")

    # 电压、电流、功率、电阻按钮动态化
    def bind_checkbox_signals(self):
        # 逐个绑定信号（避免漏绑）
        self.Voltage_checkBox.stateChanged.connect(self.update_ms_label)
        self.Current_checkBox.stateChanged.connect(self.update_ms_label)
        self.Power_checkBox.stateChanged.connect(self.update_ms_label)
        self.Resistant_checkBox.stateChanged.connect(self.update_ms_label)

        # 【优化】复选框状态改变时，先更新表格列显示，再触发绘图
        self.Voltage_checkBox.stateChanged.connect(self.on_checkbox_changed)
        self.Current_checkBox.stateChanged.connect(self.on_checkbox_changed)
        self.Power_checkBox.stateChanged.connect(self.on_checkbox_changed)
        self.Resistant_checkBox.stateChanged.connect(self.on_checkbox_changed)

        # 初始化触发一次
        self.update_ms_label()

    def on_checkbox_changed(self):
        """
        复选框状态改变的统一处理方法
        数据流向：复选框变化 → 更新表格列显示 → 触发绘图
        """
        # 获取当前勾选状态
        show_voltage = self.Voltage_checkBox.isChecked()
        show_current = self.Current_checkBox.isChecked()
        show_resist = self.Resistant_checkBox.isChecked()
        show_power = self.Power_checkBox.isChecked()

        # 更新表格列显示
        self.table_handler.update_columns_based_on_checkboxes(
            show_voltage, show_current, show_resist, show_power
        )
        # 触发绘图（使用延迟机制）
        self._schedule_plot()

    def update_pr_disable(self):
        is_voltage_checked=self.Voltage_checkBox.isChecked()
        # 电压未勾选时为False，勾选时为True
        self.Power_checkBox.setEnabled(is_voltage_checked)
        self.Power_checkBox.setChecked(False)
        self.Resistant_checkBox.setEnabled(is_voltage_checked)
        self.Resistant_checkBox.setChecked(False)

    def update_range_label(self):
        start_unit = self._get_start_unit()
        stop_unit = self._get_stop_unit()
        if self.Mode_comboBox.currentText() == '列表扫描':
            min_val, max_val, _ = self.table_handler.get_list_min_max()
            display_min = self._from_base_unit(min_val, start_unit)
            display_max = self._from_base_unit(max_val, stop_unit)
            self.ValueSc_lineEdit.setText(
                f"{self._format_display_value(display_min)} {start_unit} ... {self._format_display_value(display_max)} {stop_unit}"
            )
        elif self.Mode_comboBox.currentText() == '偏置':
            level_unit = self._get_level_unit()
            level_val = self._get_display_value(self.Elevel_lineEdit, level_unit)
            self.ValueSc_lineEdit.setText(f"{self._format_display_value(level_val)} {level_unit}")
        else:
            start_val = self._get_display_value(self.Start_lineEdit, start_unit)
            stop_val = self._get_display_value(self.Stop_lineEdit, stop_unit)
            self.ValueSc_lineEdit.setText(
                f"{self._format_display_value(start_val)} {start_unit} - {self._format_display_value(stop_val)} {stop_unit}"
            )

    def update_step_label(self):
        try:
            start_base = self._get_base_input_value(self.Start_lineEdit, self._get_start_unit())
            stop_base = self._get_base_input_value(self.Stop_lineEdit, self._get_stop_unit())
            scan_count_text = self.ScanCount_lineEdit.text() if self.ScanCount_lineEdit.text() else self.ScanCount_lineEdit.placeholderText()
            scan_count = re_value(scan_count_text)
            if scan_count <= 1:
                step_base = 0.0
            else:
                step_base = float(stop_base - start_base) / float(scan_count - 1)
            # 步长显示采用停止单位
            step_unit = self._get_stop_unit()
            step_display = self._from_base_unit(step_base, step_unit)
            step_str = f"{self._format_display_value(step_display)} {step_unit}"
            self.StepL_lineEdit.setPlaceholderText(step_str)
            self.Step_lineEdit.setText(step_str)
        except Exception as e:
            print(f"步长计算错误: {e}")
            self.StepL_lineEdit.setPlaceholderText('0')
            self.Step_lineEdit.setText('0')

    def update_limit_label(self):
        """更新左上角限值标签，优先使用用户当前输入值"""
        limit_unit = self._get_limit_unit()
        limit_val = self._get_display_value(self.LimitV_lineEdit, limit_unit)
        self.LimitV_lineEdit_2.setText(f"{self._format_display_value(limit_val)} {limit_unit}")
    def update_ms_label(self):
        state=[]
        if self.Voltage_checkBox.isChecked():
            state.append('V')
        if self.Current_checkBox.isChecked():
            state.append('A')
        if self.Power_checkBox.isChecked() and self.Voltage_checkBox.isChecked():
            state.append('W')
        if self.Resistant_checkBox.isChecked() and self.Voltage_checkBox.isChecked():
            state.append('Ω')
        self.MS_lineEdit.setText(','.join(state) if state else '无')

        # 注意：不在这里更新表格列显示，由 on_checkbox_changed 统一处理

    def electric_push_button_click(self):
        """
        切换到电流模式
        数据流向：更新UI → 更新表格 → 触发绘图
        """
        self.EV_lineEdit.setText('电流')
        self.Range_comboBox.hide()
        self.Range2_comboBox.show()
        self.Range_comboBox_2.hide()
        self.Range2_comboBox_2.show()
        if hasattr(self, 'MiniRange_comboBox_2'):
            self.MiniRange_comboBox_2.show()
        self.current_mode = "current"
        self._refresh_unit_selectors()
        self.update_input_placeholders()
        self.switch_to_current()
        self.update_all()
        self._schedule_plot()

    def voltage_push_button_click(self):
        """
        切换到电压模式
        数据流向：更新UI → 更新表格 → 触发绘图
        """
        self.EV_lineEdit.setText('电压')
        self.Range_comboBox.show()
        self.Range2_comboBox.hide()
        self.Range_comboBox_2.show()
        self.Range2_comboBox_2.hide()
        if hasattr(self, 'MiniRange_comboBox_2'):
            self.MiniRange_comboBox_2.hide()
        self.current_mode = "voltage"
        self._refresh_unit_selectors()
        self.update_input_placeholders()
        self.switch_to_voltage()
        self.update_all()
        self._schedule_plot()

    def chu_push_button_click(self):
        """Chu_pushButton点击事件 - 快速设备测试"""
        if not self.device or not self.device.is_connected:
            QMessageBox.warning(self, '警告', '请先连接设备')
            return

        try:
            # 简单的设备测试：查询设备ID
            idn = self.device.query("*IDN?")
            QMessageBox.information(
                self,
                "设备测试",
                f"设备连接正常\n\n设备信息：\n{idn}"
            )
            print(f"设备测试成功: {idn}")
        except Exception as e:
            print(f"设备测试失败: {str(e)}")
            QMessageBox.critical(self, "错误", f"设备测试失败: {str(e)}")

    def update_input_placeholders(self):
        """根据当前模式和当前单位更新输入框占位符"""
        start_unit = self._get_start_unit()
        stop_unit = self._get_stop_unit()
        level_unit = self._get_level_unit()
        limit_unit = self._get_limit_unit()
        self.Start_lineEdit.setPlaceholderText(self._get_default_display_value('start', start_unit))
        self.Stop_lineEdit.setPlaceholderText(self._get_default_display_value('stop', stop_unit))
        self.LimitV_lineEdit.setPlaceholderText(self._get_default_display_value('limit', limit_unit))
        self.Elevel_lineEdit.setPlaceholderText(self._get_default_display_value('level', level_unit))
        self.update_step_label()
        self.update_limit_label()

    def linear_push_button_click(self):
        self.current_scan_mode='LIN'
        self.ScanT_lineEdit.setText('线性')
        self.groupBox_14.show()
        self.Step_lineEdit.show()
        self.Step_label.show()

    def logarithmic_push_button_click(self):
        self.current_scan_mode = 'LOG'
        self.ScanT_lineEdit.setText('对数')
        self.Step_lineEdit.hide()
        self.Step_label.hide()
        self.groupBox_14.hide()

    # 初始化所有QLineEdit
    def init_all_lineedit(self):
        lineedits = [
            self.Start_lineEdit, self.Stop_lineEdit, self.LimitV_lineEdit, self.Elevel_lineEdit,
            self.Delay_lineEdit, self.StepSD_lineEdit, self.ScanCount_lineEdit,
            self.RepeatT_lineEdit, self.NPLC_lineEdit, self.StepC_lineEdit
        ]
        for lineedit in lineedits:
            if isinstance(lineedit, QLineEdit):
                lineedit.clear()
                lineedit.setReadOnly(False)
                lineedit.setFocusPolicy(Qt.FocusPolicy.ClickFocus)  # 允许点击获取焦点

    def validate_value(self, input_text):
        if not input_text:
            return '0'
        if input_text.startswith('-'):
            pure_num=input_text[1:]
            if pure_num and pure_num.replace('.', '', 1).isdigit():
                return input_text  # 有效数值直接返回
            else:
                return '0'
        else:
            if input_text.replace('.','',1).isdigit():
                return input_text
            else:
                return '0'
    # 初始化通用设置
    def init_general_settings(self):
        self.ScanCount_lineEdit.setPlaceholderText('11')
        self.RepeatT_lineEdit.setPlaceholderText('0')
        self.Delay_lineEdit.setPlaceholderText('0.01')
        self.Window_lineEdit.setPlaceholderText('16.667 ms')
        self.NPLC_lineEdit.setPlaceholderText('0.1')
        self.StepC_lineEdit.setPlaceholderText('3')
        self.StepSD_lineEdit.setPlaceholderText('0')

# ------------------ 模式切换（同步表格+图表）--------------------------
    def switch_to_current(self):
        """
        切换到电流模式
        只更新表格列显示，不立即绘图（由调用者统一触发）
        """
        self.table_handler.switch_to_current_mode()
        # 注意：不在这里绘图，由 electric_push_button_click 统一触发

    def switch_to_voltage(self):
        """
        切换到电压模式
        只更新表格列显示，不立即绘图（由调用者统一触发）
        """
        self.table_handler.switch_to_voltage_mode()
        # 注意：不在这里绘图，由 voltage_push_button_click 统一触发

    def _schedule_plot(self):
        """调度绘图（延迟执行，避免频繁重绘导致崩溃）"""
        # 如果正在绘图，标记待绘制但不启动新定时器
        if self.is_plotting:
            self.pending_plot = True
            return

        self.pending_plot = True
        if not self.plot_timer.isActive():
            # 检查用户是否正在交互，如果是则延长延迟时间
            delay = 300 if self._is_user_interacting() else 100
            self.plot_timer.start(delay)

    def _is_user_interacting(self):
        """检查用户是否正在与图形交互（拖动、缩放等）"""
        try:
            from PyQt5.QtWidgets import QApplication
            from PyQt5.QtCore import Qt

            # 检查是否有鼠标按钮被按下（表示用户可能正在拖动）
            if QApplication.mouseButtons() & (Qt.LeftButton | Qt.RightButton | Qt.MiddleButton):
                return True

            # 检查绘图组件是否正在处理鼠标事件
            plot_widget = self.graphicsView_2
            if plot_widget is None:
                return False

            # 检查 ViewBox 是否有鼠标悬停（用户可能准备交互）
            view = plot_widget.getViewBox()
            if view is None:
                return False

            # 如果 ViewBox 正在更新（用户可能正在交互），延迟绘图
            # 这是一个保守的检查，优先保证稳定性
            return False  # 简化检查，主要依赖鼠标按钮状态
        except Exception as e:
            # 出错时不阻止绘图，但记录错误
            print(f"检查用户交互状态时出错: {e}")
            return False

    def _delayed_plot(self):
        """延迟执行的绘图方法"""
        if not self.pending_plot:
            return

        # 检查用户是否正在交互，如果是则再次延迟
        if self._is_user_interacting():
            self.plot_timer.start(200)  # 再等200ms
            return

        # 执行实际的绘图
        self.pending_plot = False
        # 直接调用内部绘图方法，避免递归
        self._do_plot()

    def plot_widget_gragh2(self):
        """绘图方法的公共接口（调度延迟绘图或直接绘图）"""
        # 如果正在绘图，则调度稍后绘图
        if self.is_plotting:
            self._schedule_plot()
            return

        # 使用上下文管理器确保锁正确释放
        if not self.plot_lock.acquire(blocking=False):
            self._schedule_plot()
            return

        try:
            # 如果用户正在交互，延迟绘图
            if self._is_user_interacting():
                self._schedule_plot()
                return

            # 直接执行绘图
            self._do_plot()
        finally:
            self.plot_lock.release()

    def _do_plot(self):
        """内部绘图方法（实际执行绘图操作）"""
        # 这个方法应该只在获得锁后调用
        plot_widget = None
        try:
            plot_widget = self.graphicsView_2
            if plot_widget is None:
                return

            # 检查是否有数据
            if not hasattr(self, 'table_handler') or self.table_handler is None:
                return

            # 设置绘图标志（必须在try块内，确保finally能重置）
            self.is_plotting = True

            # 获取勾选状态（在操作GUI前获取，避免在绘图过程中访问）
            show_voltage = self.Voltage_checkBox.isChecked()
            show_current = self.Current_checkBox.isChecked()
            show_resist = self.Resistant_checkBox.isChecked()
            show_power = self.Power_checkBox.isChecked()

            # 更新表格列显示（这个操作是安全的，不涉及绘图）
            self.table_handler.update_columns_based_on_checkboxes(
                show_voltage, show_current, show_resist, show_power
            )

            try:
                x_data, y_data, x_label, y_label = self.table_handler.get_plot_data()
                time_data, data_map = self.table_handler.get_time_series_data()

                # 检查数据有效性
                if not x_data or not y_data:
                    return

                # 深拷贝数据，避免绘图时数据被修改
                x_data = list(x_data)
                y_data = list(y_data)
                time_data = list(time_data) if time_data else []
                data_map = {k: list(v) for k, v in data_map.items()} if data_map else {}

                # 【优化】数据降采样（大数据量时）
                MAX_PLOT_POINTS = 2000  # 最多绘制 2000 个点
                if len(x_data) > MAX_PLOT_POINTS:
                    print(f"数据降采样：{len(x_data)} 点 → {MAX_PLOT_POINTS} 点")
                    x_data, y_data = self._downsample_data(x_data, y_data, MAX_PLOT_POINTS)
                    if time_data and len(time_data) > MAX_PLOT_POINTS:
                        time_data, data_map = self._downsample_time_series(time_data, data_map, MAX_PLOT_POINTS)

            except Exception as e:
                print(f"获取绘图数据时出错: {e}")
                return

            # 开始绘图操作（所有GUI操作集中在这里）
            try:
                # 清空旧图形
                plot_widget.clear()

                # 设置背景和网格
                plot_widget.setBackground('white')
                plot_widget.addLegend(
                    offset=(1, 1),
                    labelTextSize='10pt',
                    brush=pg.mkBrush(255, 255, 255, 200)
                )
                plot_widget.showGrid(x=True, y=True, alpha=0.2)

                colors = ['b', 'r', 'g', 'm']
                color_idx = 0

                # 只有“仅电流+电压”时画 I-V / V-I 特性图
                if show_voltage and show_current and not show_resist and not show_power:
                    plot_widget.setLabel('bottom', x_label, font=QFont('Arial', 10))
                    plot_widget.setLabel('left', y_label, font=QFont('Arial', 10))
                    legend_name = f"{x_label}-{y_label}曲线"
                    symbol = None if len(x_data) > 1000 else 'o'
                    plot_widget.plot(
                        x_data, y_data,
                        pen=pg.mkPen(color=colors[0], width=3, cap=Qt.RoundCap),
                        name=legend_name,
                        symbol=symbol,
                        symbolSize=10 if symbol else 0,
                        symbolBrush=colors[0] if symbol else None
                    )
                    return

                # 其余所有情况都画时间序列图（按照表格时间列）
                plot_widget.setLabel('bottom', '时间 (s)', font=QFont('Arial', 10))
                plot_widget.setLabel('left', '测量值', font=QFont('Arial', 10))

                if show_current and 'current' in data_map:
                    self.add_cure(plot_widget, time_data, data_map['current'], '电流（A）', colors[color_idx])
                    color_idx = (color_idx + 1) % len(colors)

                if show_voltage and 'voltage' in data_map:
                    self.add_cure(plot_widget, time_data, data_map['voltage'], '电压（V）', colors[color_idx])
                    color_idx = (color_idx + 1) % len(colors)

                if show_resist and 'resistance' in data_map:
                    self.add_cure(plot_widget, time_data, data_map['resistance'], '电阻（Ω）', colors[color_idx])
                    color_idx = (color_idx + 1) % len(colors)

                if show_power and 'power' in data_map:
                    self.add_cure(plot_widget, time_data, data_map['power'], '功率（W）', colors[color_idx])
                    color_idx = (color_idx + 1) % len(colors)

            except Exception as e:
                print(f"绘图操作时发生错误: {e}")
                import traceback
                traceback.print_exc()

        except Exception as e:
            print(f"绘图过程中发生严重错误: {e}")
            import traceback
            traceback.print_exc()
        finally:
            # 【关键】确保绘图标志始终被重置
            self.is_plotting = False

            # 如果有待绘制的图，调度下一次绘图
            if self.pending_plot:
                self.pending_plot = False
                # 使用QTimer.singleShot确保在事件循环中异步执行
                QTimer.singleShot(100, self._schedule_plot)

    def add_cure(self, plot_widget, x_data, y_data, label, color):
        """添加时间序列曲线（优化：大数据集不显示符号）"""
        if not x_data or not y_data:
            return

        symbol = None if len(x_data) > 1000 else 'o'
        plot_widget.plot(
            x_data,
            y_data,
            pen=pg.mkPen(color=color, width=3, cap=Qt.RoundCap),
            name=label,
            symbol=symbol,
            symbolSize=6 if symbol else 0,
            symbolBrush=color if symbol else None
        )

    def _downsample_data(self, x_data, y_data, max_points):
        """
        数据降采样（保留关键点，提高绘图性能）
        使用 LTTB (Largest-Triangle-Three-Buckets) 算法的简化版
        """
        if len(x_data) <= max_points:
            return x_data, y_data

        # 计算采样间隔
        step = len(x_data) / max_points

        # 始终保留第一个和最后一个点
        sampled_x = [x_data[0]]
        sampled_y = [y_data[0]]

        # 均匀采样中间点
        for i in range(1, max_points - 1):
            idx = int(i * step)
            sampled_x.append(x_data[idx])
            sampled_y.append(y_data[idx])

        # 添加最后一个点
        sampled_x.append(x_data[-1])
        sampled_y.append(y_data[-1])

        return sampled_x, sampled_y

    def _downsample_time_series(self, time_data, data_map, max_points):
        """
        时间序列数据降采样
        """
        if len(time_data) <= max_points:
            return time_data, data_map

        # 计算采样间隔
        step = len(time_data) / max_points

        # 采样索引
        indices = [0]  # 始终保留第一个点
        for i in range(1, max_points - 1):
            indices.append(int(i * step))
        indices.append(len(time_data) - 1)  # 始终保留最后一个点

        # 采样时间数据
        sampled_time = [time_data[i] for i in indices]

        # 采样所有数据系列
        sampled_data_map = {}
        for key, values in data_map.items():
            sampled_data_map[key] = [values[i] for i in indices]

        return sampled_time, sampled_data_map

    def export_table_to_csv(self):
        """导出表格数据到 CSV 文件"""
        # 检查是否有数据
        if not self.table_handler.finish_data:
            QMessageBox.warning(self, "提示", "没有可导出的数据，请先进行扫描或导入数据")
            return

        # 生成默认文件名（根据当前模式和时间）
        from datetime import datetime
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        mode_str = "电流模式" if self.table_handler.current_mode == "current" else "电压模式"
        default_filename = f"数据导出_{mode_str}_{timestamp}.csv"

        # 弹出文件保存对话框
        save_path, _ = QFileDialog.getSaveFileName(
            self,
            "导出表格数据",
            default_filename,
            "CSV 文件 (*.csv)"
        )

        if not save_path:
            return  # 用户取消

        # 确保文件扩展名为 .csv
        if not save_path.endswith('.csv'):
            save_path += '.csv'

        try:
            # 获取勾选状态
            show_voltage = self.Voltage_checkBox.isChecked()
            show_current = self.Current_checkBox.isChecked()
            show_resist = self.Resistant_checkBox.isChecked()
            show_power = self.Power_checkBox.isChecked()

            # 直接调用导出方法（只导出表格）
            self.table_handler._export_table_to_csv(
                save_path,
                show_voltage,
                show_current,
                show_resist,
                show_power
            )

            QMessageBox.information(
                self,
                "成功",
                f"表格数据已导出到：\n{save_path}"
            )

        except Exception as e:
            QMessageBox.critical(
                self,
                "错误",
                f"导出失败: {e}"
            )

    def export_graph_to_image(self):
        """导出图像到 PNG 文件"""
        # 检查图表是否有数据
        if not self.table_handler.finish_data:
            QMessageBox.warning(self, "提示", "没有可导出的图像，请先进行扫描或导入数据")
            return

        # 生成默认文件名
        from datetime import datetime
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        mode_str = "电流模式" if self.table_handler.current_mode == "current" else "电压模式"
        default_filename = f"图像导出_{mode_str}_{timestamp}.png"

        # 弹出文件保存对话框
        save_path, _ = QFileDialog.getSaveFileName(
            self,
            "导出图像",
            default_filename,
            "PNG 图像 (*.png);;JPEG 图像 (*.jpg);;所有文件 (*.*)"
        )

        if not save_path:
            return  # 用户取消

        try:
            # 获取图表组件
            graph_widget = self.graphicsView_2

            # 导出图像
            exporter = pg.exporters.ImageExporter(graph_widget.plotItem)
            exporter.export(save_path)

            QMessageBox.information(
                self,
                "成功",
                f"图像已导出到：\n{save_path}"
            )

        except Exception as e:
            QMessageBox.critical(
                self,
                "错误",
                f"导出失败: {e}"
            )

    def show_import_dialog(self):
        """显示文件选择对话框，选择CSV文件并导入"""
        file_path,_=QFileDialog.getOpenFileName(
            self,
            '选择CSV文件',
            os.path.expanduser('~'),      #默认路径：用户主目录
            'CSV Files (*.csv);;All Files (*.*)'    #文件过滤
        )
        if not file_path:
            return
        if not os.path.exists(file_path):
            QMessageBox.warning(self,'警告','选择的文件夹不存在!')
            return
        # 调用Function中的导入功能
        success = self.table_handler.import_csv_data(file_path)
        if success:
            # 导入成功后立即刷新左上角标签（范围、步长、限值、测量设置等）
            self.update_all()
            QMessageBox.information(self, "成功", f"CSV文件导入成功！\n文件路径：{file_path}")
        else:
            QMessageBox.critical(self, "失败", "CSV文件导入失败，请检查文件格式！")

    # ==================== 界面切换控件 ====================

    def _create_interface_switcher(self):
        """创建界面切换控件（在窗口右上角）"""
        from PyQt5.QtWidgets import QLabel, QComboBox, QWidget, QHBoxLayout

        # 创建一个容器 widget
        switcher_widget = QWidget(self)
        switcher_layout = QHBoxLayout(switcher_widget)
        switcher_layout.setContentsMargins(10, 5, 10, 5)
        switcher_layout.setSpacing(10)

        # 创建标签
        label = QLabel("设备界面:", switcher_widget)
        label.setFont(QFont("Microsoft YaHei", 11))
        label.setStyleSheet("color: rgb(34, 56, 117); font-weight: bold;")

        # 创建下拉框
        self.interface_switcher_combo = QComboBox(switcher_widget)
        self.interface_switcher_combo.setFont(QFont("Microsoft YaHei", 11))
        self.interface_switcher_combo.setMinimumWidth(200)
        self.interface_switcher_combo.setStyleSheet("""
            QComboBox {
                background-color: rgb(255, 255, 255);
                border: 2px solid rgb(34, 56, 117);
                border-radius: 5px;
                padding: 5px 10px;
                font: 11pt "微软雅黑";
            }
            QComboBox:hover {
                border-color: rgb(0, 170, 255);
                background-color: rgb(240, 248, 255);
            }
            QComboBox::drop-down {
                border: none;
                width: 30px;
            }
            QComboBox::down-arrow {
                image: none;
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 6px solid rgb(34, 56, 117);
                margin-right: 10px;
            }
            QComboBox QAbstractItemView {
                background-color: rgb(255, 255, 255);
                border: 2px solid rgb(34, 56, 117);
                selection-background-color: rgb(34, 56, 117);
                selection-color: white;
                font: 11pt "微软雅黑";
            }
        """)

        # 添加选项
        self.interface_switcher_combo.addItem("Keithley 2400 源表")
        self.interface_switcher_combo.addItem("Keithley 2500 万用表")

        # 默认选中 2400
        self.interface_switcher_combo.setCurrentIndex(0)

        # 连接信号
        self.interface_switcher_combo.currentIndexChanged.connect(self._on_interface_switched)

        # 添加到布局
        switcher_layout.addWidget(label)
        switcher_layout.addWidget(self.interface_switcher_combo)
        switcher_layout.addStretch()

        # 将切换控件添加到状态栏的右侧
        self.statusBar().addPermanentWidget(switcher_widget)

    def _on_interface_switched(self, index):
        """界面切换事件处理"""
        if index == 0:
            # 切换到 2400 界面
            self._show_2400_interface()
        elif index == 1:
            # 切换到 2500 界面
            self._show_2500_interface()

    # ==================== 2500 万用表界面相关方法 ====================

    def _init_2500_interface(self):
        """初始化 2500 万用表界面"""
        # 创建 2500 界面实例
        self.device_2500_widget = Widget2500(self)

        # 连接信号
        self.device_2500_widget.start_measurement_signal.connect(self._start_2500_measurement)
        self.device_2500_widget.stop_measurement_signal.connect(self._stop_2500_measurement)

        # 初始隐藏 2500 界面
        self.device_2500_widget.hide()


    def _show_2400_interface(self):
        """显示 2400 源表界面"""
        # 切换到 2400 界面（索引 0）
        if hasattr(self, 'interface_stack'):
            self.interface_stack.setCurrentIndex(0)

        # 同步更新下拉框选择（避免触发信号）
        if hasattr(self, 'interface_switcher_combo'):
            self.interface_switcher_combo.blockSignals(True)
            self.interface_switcher_combo.setCurrentIndex(0)
            self.interface_switcher_combo.blockSignals(False)


    def _show_2500_interface(self):
        """显示 2500 万用表界面"""
        # 切换到 2500 界面（索引 1）
        if hasattr(self, 'interface_stack'):
            self.interface_stack.setCurrentIndex(1)

        # 同步更新下拉框选择（避免触发信号）
        if hasattr(self, 'interface_switcher_combo'):
            self.interface_switcher_combo.blockSignals(True)
            self.interface_switcher_combo.setCurrentIndex(1)
            self.interface_switcher_combo.blockSignals(False)


    def _preview_2500_interface(self):
        """预览 2500 万用表界面（开发测试用）"""
        self._show_2500_interface()
        # 显示提示信息
        QMessageBox.information(
            self,
            '界面预览模式',
            '当前为 2500 万用表界面预览模式\n\n'
            '注意：此模式仅用于界面预览，无法进行实际测量\n\n'
            '按 F11 可返回 2400 界面'
        )

    def _start_2500_measurement(self):
        """开始 2500 万用表测量（支持连续模式）"""
        if not self.device or not self.device.is_connected:
            QMessageBox.warning(self, '警告', '请先连接设备')
            return

        if self.device_type != '2500':
            QMessageBox.warning(self, '错误', '当前连接的不是 2500 万用表')
            return

        try:
            # 获取测量设置
            settings = self.device_2500_widget.get_measurement_settings()

            # 检查是否为连续模式
            continuous_mode = settings.get('continuous_mode', False)

            # 准备配置参数
            config_params = {
                'function': settings['function'],
                'range_auto': settings['range_auto'],
                'nplc': settings['nplc'],
                'delay': settings['delay'],
                'count': settings['count'] if not continuous_mode else 1  # 连续模式下 count 无意义
            }

            # 如果是手动量程，添加量程值
            if not settings['range_auto'] and 'range_manual' in settings:
                config_params['range_value'] = settings['range_manual']

            # 添加特殊参数（二极管、连续性）
            if 'diode_voltage' in settings:
                config_params['diode_voltage'] = settings['diode_voltage']
            if 'continuity_threshold' in settings:
                config_params['continuity_threshold'] = settings['continuity_threshold']

            # 配置设备
            self.device.configure_measurement(**config_params)

            # 清空之前的数据计数
            if hasattr(self, '_last_2500_data_count'):
                delattr(self, '_last_2500_data_count')

            # 创建测量线程（传入连续模式标志）
            self.measurement_thread_2500 = MeasurementThread2500(
                keithley=self.device,
                signals=self.signals,
                continuous_mode=continuous_mode
            )

            # 连接信号
            self.signals.data_received.connect(self._update_2500_data)
            self.signals.measurement_finished.connect(self._on_2500_measurement_finished)

            # 开始测量
            self.measurement_thread_2500.start()

            mode_text = "连续模式" if continuous_mode else f"固定次数模式（{settings['count']}次）"
            print(f"开始 2500 测量：{settings['function_text']}，{mode_text}")

        except Exception as e:
            QMessageBox.critical(self, '错误', f'启动测量失败：{str(e)}')
            print(f"2500 测量错误: {e}")
            self.device_2500_widget.measurement_finished()

    def _stop_2500_measurement(self):
        """停止 2500 万用表测量"""
        if hasattr(self, 'measurement_thread_2500') and self.measurement_thread_2500:
            self.measurement_thread_2500.stop()
            print("停止 2500 测量")

    def _update_2500_data(self, results):
        """更新 2500 测量数据显示（优化版：支持大数据量）"""
        if not results:
            return

        try:
            # 获取最新的测量结果
            latest = results[-1]
            value = latest.get('value')
            unit = latest.get('unit', '')

            # 更新当前值显示
            if value is not None:
                self.device_2500_widget.update_current_value(value, unit)

            # 添加到表格（只添加新数据）
            if not hasattr(self, '_last_2500_data_count'):
                self._last_2500_data_count = 0

            # 批量添加新数据（减少 UI 更新次数）
            new_data_count = len(results) - self._last_2500_data_count
            if new_data_count > 0:
                # 如果新数据很多，批量添加
                if new_data_count > 100:
                    # 暂时禁用表格更新信号
                    self.device_2500_widget.table_model.blockSignals(True)
                    for i in range(self._last_2500_data_count, len(results)):
                        self.device_2500_widget.add_measurement_data(results[i])
                    self.device_2500_widget.table_model.blockSignals(False)
                    # 手动触发一次更新
                    self.device_2500_widget.table_model.layoutChanged.emit()
                else:
                    # 数据量小，正常添加
                    for i in range(self._last_2500_data_count, len(results)):
                        self.device_2500_widget.add_measurement_data(results[i])

            self._last_2500_data_count = len(results)

            # 更新测量次数
            self.device_2500_widget.update_measurement_count(len(results))

            # 【优化】使用定时器延迟更新图表和统计信息，避免频繁更新
            if not hasattr(self, '_2500_update_timer'):
                from PyQt5.QtCore import QTimer
                self._2500_update_timer = QTimer()
                self._2500_update_timer.setSingleShot(True)
                self._2500_update_timer.timeout.connect(lambda: self._delayed_update_2500_chart_and_stats(results))

            # 如果定时器未运行，启动它（300ms 后更新）
            if not self._2500_update_timer.isActive():
                self._2500_update_timer.start(300)

        except Exception as e:
            print(f"更新 2500 数据显示失败: {e}")
            import traceback
            traceback.print_exc()

    def _delayed_update_2500_chart_and_stats(self, results):
        """延迟更新图表和统计信息（避免频繁更新导致卡顿）"""
        try:
            values = [r['value'] for r in results if r.get('value') is not None]
            if not values:
                return

            unit = results[-1].get('unit', '')

            # 【优化】图表降采样：当数据点超过 5000 时，进行降采样
            MAX_PLOT_POINTS = 5000
            if len(values) > MAX_PLOT_POINTS:
                # 使用均匀采样
                step = len(values) // MAX_PLOT_POINTS
                sampled_values = values[::step]
                sampled_indices = list(range(0, len(values), step))
                print(f"图表降采样：{len(values)} -> {len(sampled_values)} 个数据点")
            else:
                sampled_values = values
                sampled_indices = list(range(len(values)))

            # 更新图表
            if hasattr(self.device_2500_widget, 'plot_graph'):
                self.device_2500_widget.plot_graph.clear()

                # 根据数据量决定是否显示符号
                if len(sampled_values) > 1000:
                    # 数据量大，不显示符号，只显示线
                    self.device_2500_widget.plot_graph.plot(
                        sampled_indices,
                        sampled_values,
                        pen=pg.mkPen(color=(34, 56, 117), width=2)
                    )
                else:
                    # 数据量小，显示符号和线
                    self.device_2500_widget.plot_graph.plot(
                        sampled_indices,
                        sampled_values,
                        pen=pg.mkPen(color=(34, 56, 117), width=2),
                        symbol='o',
                        symbolSize=5,
                        symbolBrush=(34, 56, 117)
                    )

            # 【优化】增量统计：只在数据量变化较大时重新计算
            if not hasattr(self, '_last_stats_count') or len(values) - self._last_stats_count > 100:
                import statistics
                std_text = f"{statistics.stdev(values):.6f}" if len(values) > 1 else "N/A (需要至少2个数据点)"
                stats_text = f"""测量统计信息：

测量次数：{len(values)}
最大值：{max(values):.6f} {unit}
最小值：{min(values):.6f} {unit}
平均值：{statistics.mean(values):.6f} {unit}
标准差：{std_text} {unit if len(values) > 1 else ''}"""
                self.device_2500_widget.stats_label.setText(stats_text.strip())
                self._last_stats_count = len(values)

        except Exception as e:
            print(f"延迟更新图表和统计信息失败: {e}")
            import traceback
            traceback.print_exc()

    def _on_2500_measurement_finished(self, results):
        """2500 测量完成回调"""
        self.device_2500_widget.measurement_finished()

        # 显示完成消息
        QMessageBox.information(
            self,
            '测量完成',
            f'测量已完成\n共采集 {len(results)} 个数据点'
        )

    def closeEvent(self, event):
        """窗口关闭事件：确保所有线程和资源被正确清理"""
        try:
            # 1. 停止测量（如果正在进行）
            if self.is_scanning or self.is_paused:
                self.keithley.stop_measurement()
                self.is_scanning = False
                self.is_paused = False

            # 2. 停止所有定时器
            if hasattr(self, 'stop_check_timer') and self.stop_check_timer.isActive():
                self.stop_check_timer.stop()
            if hasattr(self, 'plot_timer') and self.plot_timer.isActive():
                self.plot_timer.stop()

            # 3. 等待测量线程结束（最多等待2秒）
            if hasattr(self, 'measurement_thread') and self.measurement_thread and self.measurement_thread.is_alive():
                print("窗口关闭：等待测量线程结束...")
                self.measurement_thread.join(timeout=2.0)
                if self.measurement_thread.is_alive():
                    print("警告：测量线程未能在2秒内结束")

            # 4. 停止数据处理线程
            if hasattr(self, 'table_handler') and self.table_handler:
                print("窗口关闭：停止数据处理线程...")
                self.table_handler.stop_all_threads()

            # 5. 断开设备连接
            if hasattr(self, 'keithley') and self.keithley and self.keithley.is_connected:
                print("窗口关闭：断开设备连接...")
                self.keithley.disconnect()

            print("窗口关闭：所有资源已清理")

        except Exception as e:
            print(f"窗口关闭时清理资源出错: {e}")
            import traceback
            traceback.print_exc()
        finally:
            # 接受关闭事件
            event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MyMainWindow()
    window.show()
    sys.exit(app.exec_())
