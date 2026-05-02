"""
Keithley 2500 万用表控制界面
"""
from PyQt5.QtWidgets import QWidget, QMessageBox, QFileDialog, QHeaderView, QVBoxLayout
from PyQt5.QtCore import Qt, pyqtSignal, QAbstractTableModel, QModelIndex
from GUI.Ui2500 import Ui_Device2500Widget
import pyqtgraph as pg
import csv
import time


class TableModel2500(QAbstractTableModel):
    """2500 测量数据表格模型"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.headers = ['序号', '时间戳', '测量值', '单位', '功能']
        self.data_list = []
    
    def rowCount(self, parent=QModelIndex()):
        return len(self.data_list)
    
    def columnCount(self, parent=QModelIndex()):
        return len(self.headers)
    
    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        
        if role == Qt.DisplayRole:
            row = index.row()
            col = index.column()
            
            if row < len(self.data_list):
                item = self.data_list[row]
                if col == 0:
                    return row + 1
                elif col == 1:
                    return time.strftime('%H:%M:%S', time.localtime(item.get('timestamp', 0)))
                elif col == 2:
                    value = item.get('value')
                    return f"{value:.6f}" if value is not None else "N/A"
                elif col == 3:
                    return item.get('unit', '')
                elif col == 4:
                    return item.get('function', '')
        
        elif role == Qt.TextAlignmentRole:
            return Qt.AlignCenter
        
        return None
    
    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return self.headers[section]
        return None
    
    def add_data(self, data_item):
        row = len(self.data_list)
        self.beginInsertRows(QModelIndex(), row, row)
        self.data_list.append(data_item)
        self.endInsertRows()
    
    def clear_data(self):
        if self.data_list:
            self.beginResetModel()
            self.data_list.clear()
            self.endResetModel()
    
    def get_all_data(self):
        return self.data_list.copy()


class Widget2500(QWidget):
    """Keithley 2500 万用表控制界面"""
    
    start_measurement_signal = pyqtSignal()
    stop_measurement_signal = pyqtSignal()
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent_window = parent
        
        # 加载 UI
        self.ui = Ui_Device2500Widget()
        self.ui.setupUi(self)
        
        # 创建数据模型
        self.table_model = TableModel2500(self)
        
        # 初始化
        self.init_ui()
        self.connect_signals()
    
    def init_ui(self):
        """初始化界面"""
        # 设置表格模型
        if hasattr(self.ui, 'data_table'):
            self.ui.data_table.setModel(self.table_model)
            self.ui.data_table.horizontalHeader().setStretchLastSection(True)
            self.ui.data_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        
        # 初始化图表
        if hasattr(self.ui, 'plot_widget'):
            self._init_plot()
        
        # 【修复】初始化量程选项
        self._init_range_options()
        
        # 【修复】设置初始状态：自动量程勾选，手动量程禁用
        if hasattr(self.ui, 'range_auto_checkbox'):
            self.ui.range_auto_checkbox.setChecked(True)
        if hasattr(self.ui, 'range_manual_combo'):
            self.ui.range_manual_combo.setEnabled(False)
    
    def _init_plot(self):
        """初始化图表"""
        layout = self.ui.plot_widget.layout()
        if layout is None:
            layout = QVBoxLayout(self.ui.plot_widget)
            self.ui.plot_widget.setLayout(layout)
        
        self.plot_graph = pg.PlotWidget()
        self.plot_graph.setBackground('w')
        self.plot_graph.setLabel('left', '测量值')
        self.plot_graph.setLabel('bottom', '测量次数')
        self.plot_graph.showGrid(x=True, y=True, alpha=0.3)
        layout.addWidget(self.plot_graph)
    
    def _init_range_options(self):
        """初始化量程选项"""
        if hasattr(self.ui, 'function_combo') and hasattr(self.ui, 'range_manual_combo'):
            current_function = self.ui.function_combo.currentText()
            self._update_range_options(current_function)
    
    def _update_range_options(self, function_text):
        """根据测量功能更新量程选项"""
        if not hasattr(self.ui, 'range_manual_combo'):
            return
        
        self.ui.range_manual_combo.clear()
        
        range_options = {
            'DC 电压': ['100 mV', '1 V', '10 V', '100 V', '1000 V'],
            'AC 电压': ['100 mV', '1 V', '10 V', '100 V', '750 V'],
            'DC 电流': ['10 μA', '100 μA', '1 mA', '10 mA', '100 mA', '1 A', '3 A', '10 A'],
            'AC 电流': ['100 μA', '1 mA', '10 mA', '100 mA', '1 A', '3 A', '10 A'],
            '2线电阻': ['100 Ω', '1 kΩ', '10 kΩ', '100 kΩ', '1 MΩ', '10 MΩ', '100 MΩ'],
            '4线电阻': ['100 Ω', '1 kΩ', '10 kΩ', '100 kΩ', '1 MΩ', '10 MΩ', '100 MΩ'],
            '电容': ['1 nF', '10 nF', '100 nF', '1 μF', '10 μF', '100 μF', '1 mF', '10 mF'],
            '频率': ['3 Hz', '30 Hz', '300 Hz', '3 kHz', '30 kHz', '300 kHz', '1 MHz'],
            '周期': ['1 μs', '10 μs', '100 μs', '1 ms', '10 ms', '100 ms', '1 s'],
            '二极管': ['不适用'],
            '连续性': ['不适用']
        }
        
        options = range_options.get(function_text, ['不适用'])
        self.ui.range_manual_combo.addItems(options)
        
        # 如果是不适用的功能，强制使用自动量程
        if options == ['不适用']:
            if hasattr(self.ui, 'range_auto_checkbox'):
                self.ui.range_auto_checkbox.setChecked(True)
                self.ui.range_auto_checkbox.setEnabled(False)
            self.ui.range_manual_combo.setEnabled(False)
        else:
            if hasattr(self.ui, 'range_auto_checkbox'):
                self.ui.range_auto_checkbox.setEnabled(True)
    
    def _update_default_parameters(self, function_text):
        """根据测量功能更新默认参数（NPLC、延迟等）"""
        # 根据文档定义的默认参数
        default_params = {
            'DC 电压': {'nplc': 1.0, 'delay': 0.0},
            'AC 电压': {'nplc': 1.0, 'delay': 0.0},
            'DC 电流': {'nplc': 1.0, 'delay': 0.0},
            'AC 电流': {'nplc': 1.0, 'delay': 0.0},
            '2线电阻': {'nplc': 1.0, 'delay': 0.0},
            '4线电阻': {'nplc': 10.0, 'delay': 0.0},  # 4线电阻通常需要更高精度
            '电容': {'nplc': 1.0, 'delay': 0.0},
            '频率': {'nplc': 1.0, 'delay': 0.0},
            '周期': {'nplc': 1.0, 'delay': 0.0},
            '二极管': {'nplc': 1.0, 'delay': 0.0},
            '连续性': {'nplc': 1.0, 'delay': 0.0}
        }
        
        params = default_params.get(function_text, {'nplc': 1.0, 'delay': 0.0})
        
        # 更新 NPLC
        if hasattr(self.ui, 'nplc_spinbox'):
            self.ui.nplc_spinbox.setValue(params['nplc'])
        
        # 更新延迟
        if hasattr(self.ui, 'delay_spinbox'):
            self.ui.delay_spinbox.setValue(params['delay'])
        
        # 重置自动量程为开启（除了二极管和连续性）
        if function_text not in ['二极管', '连续性']:
            if hasattr(self.ui, 'range_auto_checkbox'):
                self.ui.range_auto_checkbox.setChecked(True)
    
    def connect_signals(self):
        """连接信号"""
        if hasattr(self.ui, 'start_button'):
            self.ui.start_button.clicked.connect(self.on_start_clicked)
        if hasattr(self.ui, 'stop_button'):
            self.ui.stop_button.clicked.connect(self.on_stop_clicked)
        if hasattr(self.ui, 'export_button'):
            self.ui.export_button.clicked.connect(self.on_export_clicked)
        if hasattr(self.ui, 'function_combo'):
            self.ui.function_combo.currentTextChanged.connect(self.on_function_changed)
        if hasattr(self.ui, 'range_auto_checkbox'):
            self.ui.range_auto_checkbox.stateChanged.connect(self.on_range_auto_changed)
        if hasattr(self.ui, 'continuous_mode_checkbox'):
            self.ui.continuous_mode_checkbox.stateChanged.connect(self.on_continuous_mode_changed)
    
    def on_function_changed(self, function_text):
        """测量功能改变"""
        self.update_current_value_unit(function_text)
        self._update_range_options(function_text)
        self._update_default_parameters(function_text)
    
    def on_range_auto_changed(self, state):
        """【修复】自动量程复选框状态改变"""
        is_auto = (state == Qt.Checked)
        
        # 更新手动量程下拉框的启用状态
        if hasattr(self.ui, 'range_manual_combo'):
            self.ui.range_manual_combo.setEnabled(not is_auto)
        
        # 如果切换到手动模式，确保有可用的量程选项
        if not is_auto and hasattr(self.ui, 'function_combo'):
            current_function = self.ui.function_combo.currentText()
            self._update_range_options(current_function)
    
    def on_continuous_mode_changed(self, state):
        """连续模式复选框状态改变"""
        is_continuous = (state == Qt.Checked)
        
        # 更新测量次数输入框的启用状态
        if hasattr(self.ui, 'count_spinbox'):
            self.ui.count_spinbox.setEnabled(not is_continuous)
        
        # 更新状态提示
        if is_continuous:
            if hasattr(self.ui, 'status_label'):
                self.ui.status_label.setText("状态: 连续模式（无限测量）")
        else:
            if hasattr(self.ui, 'status_label'):
                self.ui.status_label.setText("状态: 就绪")
    
    def update_current_value_unit(self, function_text):
        """更新当前值显示的单位"""
        unit_map = {
            'DC 电压': 'V', 'AC 电压': 'V',
            'DC 电流': 'A', 'AC 电流': 'A',
            '2线电阻': 'Ω', '4线电阻': 'Ω',
            '电容': 'F', '频率': 'Hz', '周期': 's',
            '二极管': 'V', '连续性': 'Ω'
        }
        unit = unit_map.get(function_text, '')
        if hasattr(self.ui, 'current_value_label'):
            self.ui.current_value_label.setText(f"-- {unit}")
    
    def on_start_clicked(self):
        """开始测量"""
        if hasattr(self.ui, 'start_button'):
            self.ui.start_button.setEnabled(False)
        if hasattr(self.ui, 'stop_button'):
            self.ui.stop_button.setEnabled(True)
        if hasattr(self.ui, 'status_label'):
            self.ui.status_label.setText("状态: 测量中...")
        self.start_measurement_signal.emit()
    
    def on_stop_clicked(self):
        """停止测量"""
        if hasattr(self.ui, 'start_button'):
            self.ui.start_button.setEnabled(True)
        if hasattr(self.ui, 'stop_button'):
            self.ui.stop_button.setEnabled(False)
        if hasattr(self.ui, 'status_label'):
            self.ui.status_label.setText("状态: 已停止")
        self.stop_measurement_signal.emit()
    
    def on_export_clicked(self):
        """导出数据"""
        data = self.table_model.get_all_data()
        if not data:
            QMessageBox.warning(self, '警告', '没有数据可导出')
            return
        
        import os
        default_filename = f"2500_measurement_{int(data[0].get('timestamp', 0))}.csv"
        filename, _ = QFileDialog.getSaveFileName(
            self, '导出数据',
            os.path.join(os.path.expanduser('~'), 'Desktop', default_filename),
            'CSV 文件 (*.csv)'
        )
        
        if filename:
            try:
                with open(filename, 'w', newline='', encoding='utf-8') as f:
                    writer = csv.writer(f)
                    writer.writerow(['序号', '时间戳', '测量值', '单位', '功能'])
                    for idx, item in enumerate(data, 1):
                        timestamp_str = time.strftime('%Y-%m-%d %H:%M:%S', 
                                                     time.localtime(item.get('timestamp', 0)))
                        value = item.get('value')
                        value_str = f"{value:.6f}" if value is not None else "N/A"
                        writer.writerow([idx, timestamp_str, value_str, 
                                       item.get('unit', ''), item.get('function', '')])
                QMessageBox.information(self, '成功', f'数据已导出到：\n{filename}')
            except Exception as e:
                QMessageBox.critical(self, '错误', f'导出失败：{str(e)}')
    
    def add_measurement_data(self, data_item):
        """添加测量数据"""
        self.table_model.add_data(data_item)
    
    def update_current_value(self, value, unit=''):
        """更新当前值"""
        if hasattr(self.ui, 'current_value_label'):
            self.ui.current_value_label.setText(f"{value:.6f} {unit}")
    
    def update_measurement_count(self, count):
        """更新测量次数"""
        if hasattr(self.ui, 'count_label'):
            self.ui.count_label.setText(f"测量次数: {count}")
    
    def update_status(self, status):
        """更新状态"""
        if hasattr(self.ui, 'status_label'):
            self.ui.status_label.setText(f"状态: {status}")
    
    def measurement_finished(self):
        """测量完成"""
        if hasattr(self.ui, 'start_button'):
            self.ui.start_button.setEnabled(True)
        if hasattr(self.ui, 'stop_button'):
            self.ui.stop_button.setEnabled(False)
        if hasattr(self.ui, 'status_label'):
            self.ui.status_label.setText("状态: 测量完成")
    
    def get_measurement_settings(self):
        """获取测量设置"""
        function_map = {
            'DC 电压': 'VOLT:DC', 'AC 电压': 'VOLT:AC',
            'DC 电流': 'CURR:DC', 'AC 电流': 'CURR:AC',
            '2线电阻': 'RES', '4线电阻': 'FRES',
            '电容': 'CAP', '频率': 'FREQ', '周期': 'PER',
            '二极管': 'DIODE', '连续性': 'CONT'
        }
        
        function_text = 'DC 电压'
        if hasattr(self.ui, 'function_combo'):
            function_text = self.ui.function_combo.currentText()
        
        settings = {
            'function': function_map.get(function_text, 'VOLT:DC'),
            'function_text': function_text,
            'range_auto': True,
            'nplc': 1.0,
            'count': 100,
            'delay': 0.0,
            'continuous_mode': False
        }
        
        if hasattr(self.ui, 'range_auto_checkbox'):
            settings['range_auto'] = self.ui.range_auto_checkbox.isChecked()
        if hasattr(self.ui, 'nplc_spinbox'):
            settings['nplc'] = self.ui.nplc_spinbox.value()
        if hasattr(self.ui, 'count_spinbox'):
            settings['count'] = self.ui.count_spinbox.value()
        if hasattr(self.ui, 'delay_spinbox'):
            settings['delay'] = self.ui.delay_spinbox.value()
        if hasattr(self.ui, 'continuous_mode_checkbox'):
            settings['continuous_mode'] = self.ui.continuous_mode_checkbox.isChecked()
        
        # 手动量程
        if not settings['range_auto'] and hasattr(self.ui, 'range_manual_combo'):
            settings['range_manual'] = self.ui.range_manual_combo.currentText()
        
        return settings
