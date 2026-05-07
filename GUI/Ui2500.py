from PyQt5 import QtCore, QtGui, QtWidgets


class Ui_Device2500Widget(object):
    def setupUi(self, Device2500Widget):
        Device2500Widget.setObjectName("Device2500Widget")
        Device2500Widget.resize(1600, 900)
        font = QtGui.QFont()
        font.setPointSize(10)
        Device2500Widget.setFont(font)
        Device2500Widget.setStyleSheet("background-color:rgb(255, 255, 255);")
        self.horizontalLayout_main = QtWidgets.QHBoxLayout(Device2500Widget)
        self.horizontalLayout_main.setContentsMargins(10, 10, 10, 10)
        self.horizontalLayout_main.setSpacing(10)
        self.horizontalLayout_main.setObjectName("horizontalLayout_main")
        self.control_panel = QtWidgets.QWidget(Device2500Widget)
        self.control_panel.setMinimumSize(QtCore.QSize(400, 0))
        self.control_panel.setMaximumSize(QtCore.QSize(500, 16777215))
        self.control_panel.setStyleSheet("background-color: rgb(255, 255, 255);")
        self.control_panel.setObjectName("control_panel")
        self.verticalLayout_control = QtWidgets.QVBoxLayout(self.control_panel)
        self.verticalLayout_control.setSpacing(15)
        self.verticalLayout_control.setObjectName("verticalLayout_control")
        self.groupBox_function = QtWidgets.QGroupBox(self.control_panel)
        font = QtGui.QFont()
        font.setPointSize(12)
        font.setBold(True)
        font.setWeight(75)
        self.groupBox_function.setFont(font)
        self.groupBox_function.setStyleSheet("QGroupBox {\n"
"    border: 2px solid rgb(34, 56, 117);\n"
"    border-radius: 8px;\n"
"    margin-top: 10px;\n"
"    padding-top: 10px;\n"
"    background-color: rgb(255, 255, 255);\n"
"}\n"
"QGroupBox::title {\n"
"    subcontrol-origin: margin;\n"
"    subcontrol-position: top left;\n"
"    padding: 0 5px;\n"
"    color: rgb(34, 56, 117);\n"
"}")
        self.groupBox_function.setObjectName("groupBox_function")
        self.verticalLayout_function = QtWidgets.QVBoxLayout(self.groupBox_function)
        self.verticalLayout_function.setObjectName("verticalLayout_function")
        self.label_function = QtWidgets.QLabel(self.groupBox_function)
        font = QtGui.QFont()
        font.setPointSize(11)
        self.label_function.setFont(font)
        self.label_function.setObjectName("label_function")
        self.verticalLayout_function.addWidget(self.label_function)
        self.function_combo = QtWidgets.QComboBox(self.groupBox_function)
        font = QtGui.QFont()
        font.setFamily("微软雅黑")
        font.setPointSize(11)
        font.setBold(False)
        font.setItalic(False)
        font.setWeight(50)
        self.function_combo.setFont(font)
        self.function_combo.setStyleSheet("QComboBox {\n"
"    background-color: rgb(255, 255, 255);\n"
"    border: 2px solid rgb(34, 56, 117);\n"
"    border-radius: 5px;\n"
"    padding: 5px;\n"
"    font: 11pt \"微软雅黑\";\n"
"}\n"
"QComboBox::drop-down {\n"
"    border: none;\n"
"}\n"
"QComboBox::down-arrow {\n"
"    image: none;\n"
"    border-left: 5px solid transparent;\n"
"    border-right: 5px solid transparent;\n"
"    border-top: 5px solid rgb(34, 56, 117);\n"
"}")
        self.function_combo.setObjectName("function_combo")
        self.function_combo.addItem("")
        self.function_combo.addItem("")
        self.function_combo.addItem("")
        self.function_combo.addItem("")
        self.function_combo.addItem("")
        self.function_combo.addItem("")
        self.function_combo.addItem("")
        self.function_combo.addItem("")
        self.function_combo.addItem("")
        self.function_combo.addItem("")
        self.function_combo.addItem("")
        self.verticalLayout_function.addWidget(self.function_combo)
        self.verticalLayout_control.addWidget(self.groupBox_function)
        self.groupBox_params = QtWidgets.QGroupBox(self.control_panel)
        font = QtGui.QFont()
        font.setPointSize(12)
        font.setBold(True)
        font.setWeight(75)
        self.groupBox_params.setFont(font)
        self.groupBox_params.setStyleSheet("QGroupBox {\n"
"    border: 2px solid rgb(34, 56, 117);\n"
"    border-radius: 8px;\n"
"    margin-top: 10px;\n"
"    padding-top: 10px;\n"
"    background-color: rgb(255, 255, 255);\n"
"}\n"
"QGroupBox::title {\n"
"    subcontrol-origin: margin;\n"
"    subcontrol-position: top left;\n"
"    padding: 0 5px;\n"
"    color: rgb(34, 56, 117);\n"
"}")
        self.groupBox_params.setObjectName("groupBox_params")
        self.formLayout_params = QtWidgets.QFormLayout(self.groupBox_params)
        self.formLayout_params.setSpacing(10)
        self.formLayout_params.setObjectName("formLayout_params")
        self.label_range = QtWidgets.QLabel(self.groupBox_params)
        font = QtGui.QFont()
        font.setPointSize(11)
        self.label_range.setFont(font)
        self.label_range.setObjectName("label_range")
        self.formLayout_params.setWidget(0, QtWidgets.QFormLayout.LabelRole, self.label_range)
        self.horizontalLayout_range = QtWidgets.QHBoxLayout()
        self.horizontalLayout_range.setObjectName("horizontalLayout_range")
        self.range_auto_checkbox = QtWidgets.QCheckBox(self.groupBox_params)
        font = QtGui.QFont()
        font.setFamily("微软雅黑")
        font.setPointSize(11)
        font.setBold(False)
        font.setItalic(False)
        font.setWeight(50)
        self.range_auto_checkbox.setFont(font)
        self.range_auto_checkbox.setStyleSheet("QCheckBox {\n"
"    font: 11pt \"微软雅黑\";\n"
"}\n"
"QCheckBox::indicator {\n"
"    width: 20px;\n"
"    height: 20px;\n"
"    background-color: rgb(255, 255, 255);\n"
"    border: 1px solid rgb(34, 56, 117);\n"
"    border-radius: 3px;\n"
"}\n"
"QCheckBox::indicator:checked {\n"
"    background-color: rgb(34, 56, 117);\n"
"    image: url(:/icons/check.png);\n"
"}")
        self.range_auto_checkbox.setChecked(True)
        self.range_auto_checkbox.setObjectName("range_auto_checkbox")
        self.horizontalLayout_range.addWidget(self.range_auto_checkbox)
        self.range_manual_combo = QtWidgets.QComboBox(self.groupBox_params)
        self.range_manual_combo.setEnabled(False)
        font = QtGui.QFont()
        font.setFamily("微软雅黑")
        font.setPointSize(10)
        font.setBold(False)
        font.setItalic(False)
        font.setWeight(50)
        self.range_manual_combo.setFont(font)
        self.range_manual_combo.setStyleSheet("QComboBox {\n"
"    background-color: rgb(255, 255, 255);\n"
"    border: 1px solid rgb(34, 56, 117);\n"
"    border-radius: 3px;\n"
"    padding: 3px;\n"
"    font: 10pt \"微软雅黑\";\n"
"}\n"
"QComboBox:disabled {\n"
"    background-color: rgb(240, 240, 240);\n"
"    color: rgb(150, 150, 150);\n"
"}")
        self.range_manual_combo.setObjectName("range_manual_combo")
        self.horizontalLayout_range.addWidget(self.range_manual_combo)
        self.formLayout_params.setLayout(0, QtWidgets.QFormLayout.FieldRole, self.horizontalLayout_range)
        self.label_nplc = QtWidgets.QLabel(self.groupBox_params)
        font = QtGui.QFont()
        font.setPointSize(11)
        self.label_nplc.setFont(font)
        self.label_nplc.setObjectName("label_nplc")
        self.formLayout_params.setWidget(1, QtWidgets.QFormLayout.LabelRole, self.label_nplc)
        self.nplc_spinbox = QtWidgets.QDoubleSpinBox(self.groupBox_params)
        font = QtGui.QFont()
        font.setFamily("微软雅黑")
        font.setPointSize(11)
        font.setBold(False)
        font.setItalic(False)
        font.setWeight(50)
        self.nplc_spinbox.setFont(font)
        self.nplc_spinbox.setStyleSheet("QDoubleSpinBox {\n"
"    background-color: rgb(255, 255, 255);\n"
"    border: 1px solid rgb(34, 56, 117);\n"
"    border-radius: 3px;\n"
"    padding: 3px;\n"
"    font: 11pt \"微软雅黑\";\n"
"}")
        self.nplc_spinbox.setDecimals(2)
        self.nplc_spinbox.setMinimum(0.01)
        self.nplc_spinbox.setMaximum(10.0)
        self.nplc_spinbox.setProperty("value", 1.0)
        self.nplc_spinbox.setObjectName("nplc_spinbox")
        self.formLayout_params.setWidget(1, QtWidgets.QFormLayout.FieldRole, self.nplc_spinbox)
        self.label_delay = QtWidgets.QLabel(self.groupBox_params)
        font = QtGui.QFont()
        font.setPointSize(11)
        self.label_delay.setFont(font)
        self.label_delay.setObjectName("label_delay")
        self.formLayout_params.setWidget(2, QtWidgets.QFormLayout.LabelRole, self.label_delay)
        self.delay_spinbox = QtWidgets.QDoubleSpinBox(self.groupBox_params)
        font = QtGui.QFont()
        font.setFamily("微软雅黑")
        font.setPointSize(11)
        font.setBold(False)
        font.setItalic(False)
        font.setWeight(50)
        self.delay_spinbox.setFont(font)
        self.delay_spinbox.setStyleSheet("QDoubleSpinBox {\n"
"    background-color: rgb(255, 255, 255);\n"
"    border: 1px solid rgb(34, 56, 117);\n"
"    border-radius: 3px;\n"
"    padding: 3px;\n"
"    font: 11pt \"微软雅黑\";\n"
"}")
        self.delay_spinbox.setDecimals(3)
        self.delay_spinbox.setMinimum(0.0)
        self.delay_spinbox.setMaximum(999.999)
        self.delay_spinbox.setProperty("value", 0.0)
        self.delay_spinbox.setObjectName("delay_spinbox")
        self.formLayout_params.setWidget(2, QtWidgets.QFormLayout.FieldRole, self.delay_spinbox)
        self.label_count = QtWidgets.QLabel(self.groupBox_params)
        font = QtGui.QFont()
        font.setPointSize(11)
        self.label_count.setFont(font)
        self.label_count.setObjectName("label_count")
        self.formLayout_params.setWidget(3, QtWidgets.QFormLayout.LabelRole, self.label_count)
        self.count_spinbox = QtWidgets.QSpinBox(self.groupBox_params)
        font = QtGui.QFont()
        font.setFamily("微软雅黑")
        font.setPointSize(11)
        font.setBold(False)
        font.setItalic(False)
        font.setWeight(50)
        self.count_spinbox.setFont(font)
        self.count_spinbox.setStyleSheet("QSpinBox {\n"
"    background-color: rgb(255, 255, 255);\n"
"    border: 1px solid rgb(34, 56, 117);\n"
"    border-radius: 3px;\n"
"    padding: 3px;\n"
"    font: 11pt \"微软雅黑\";\n"
"}\n"
"QSpinBox:disabled {\n"
"    background-color: rgb(240, 240, 240);\n"
"    color: rgb(150, 150, 150);\n"
"}")
        self.count_spinbox.setMinimum(1)
        self.count_spinbox.setMaximum(10000)
        self.count_spinbox.setProperty("value", 10)
        self.count_spinbox.setObjectName("count_spinbox")
        self.formLayout_params.setWidget(3, QtWidgets.QFormLayout.FieldRole, self.count_spinbox)
        self.label_continuous = QtWidgets.QLabel(self.groupBox_params)
        font = QtGui.QFont()
        font.setPointSize(11)
        self.label_continuous.setFont(font)
        self.label_continuous.setObjectName("label_continuous")
        self.formLayout_params.setWidget(4, QtWidgets.QFormLayout.LabelRole, self.label_continuous)
        self.continuous_mode_checkbox = QtWidgets.QCheckBox(self.groupBox_params)
        font = QtGui.QFont()
        font.setFamily("微软雅黑")
        font.setPointSize(11)
        font.setBold(False)
        font.setItalic(False)
        font.setWeight(50)
        self.continuous_mode_checkbox.setFont(font)
        self.continuous_mode_checkbox.setStyleSheet("QCheckBox {\n"
"    font: 11pt \"微软雅黑\";\n"
"}\n"
"QCheckBox::indicator {\n"
"    width: 20px;\n"
"    height: 20px;\n"
"    background-color: rgb(255, 255, 255);\n"
"    border: 1px solid rgb(34, 56, 117);\n"
"    border-radius: 3px;\n"
"}\n"
"QCheckBox::indicator:checked {\n"
"    background-color: rgb(34, 56, 117);\n"
"    image: url(:/icons/check.png);\n"
"}")
        self.continuous_mode_checkbox.setChecked(False)
        self.continuous_mode_checkbox.setObjectName("continuous_mode_checkbox")
        self.formLayout_params.setWidget(4, QtWidgets.QFormLayout.FieldRole, self.continuous_mode_checkbox)
        self.verticalLayout_control.addWidget(self.groupBox_params)
        self.groupBox_control = QtWidgets.QGroupBox(self.control_panel)
        font = QtGui.QFont()
        font.setPointSize(12)
        font.setBold(True)
        font.setWeight(75)
        self.groupBox_control.setFont(font)
        self.groupBox_control.setStyleSheet("QGroupBox {\n"
"    border: 2px solid rgb(34, 56, 117);\n"
"    border-radius: 8px;\n"
"    margin-top: 10px;\n"
"    padding-top: 10px;\n"
"    background-color: rgb(255, 255, 255);\n"
"}\n"
"QGroupBox::title {\n"
"    subcontrol-origin: margin;\n"
"    subcontrol-position: top left;\n"
"    padding: 0 5px;\n"
"    color: rgb(34, 56, 117);\n"
"}")
        self.groupBox_control.setObjectName("groupBox_control")
        self.verticalLayout_control_buttons = QtWidgets.QVBoxLayout(self.groupBox_control)
        self.verticalLayout_control_buttons.setObjectName("verticalLayout_control_buttons")
        self.horizontalLayout_buttons = QtWidgets.QHBoxLayout()
        self.horizontalLayout_buttons.setObjectName("horizontalLayout_buttons")
        self.start_button = QtWidgets.QPushButton(self.groupBox_control)
        self.start_button.setMinimumSize(QtCore.QSize(0, 50))
        font = QtGui.QFont()
        font.setFamily("微软雅黑")
        font.setPointSize(14)
        font.setBold(True)
        font.setItalic(False)
        font.setWeight(75)
        self.start_button.setFont(font)
        self.start_button.setStyleSheet("QPushButton {\n"
"    background-color: rgb(34, 56, 117);\n"
"    color: white;\n"
"    border: 2px solid rgb(24, 46, 107);\n"
"    border-radius: 8px;\n"
"    padding: 6px 12px;\n"
"    font: bold 14pt \"微软雅黑\";\n"
"}\n"
"QPushButton:hover {\n"
"    background-color: rgb(0, 170, 255);\n"
"    color: rgb(0, 255, 255);\n"
"    border-color: rgb(0, 150, 235);\n"
"}\n"
"QPushButton:pressed {\n"
"    background-color: rgb(134, 134, 0);\n"
"    border-color: rgb(114, 114, 0);\n"
"}\n"
"QPushButton:disabled {\n"
"    background-color: rgb(200, 200, 200);\n"
"    color: rgb(150, 150, 150);\n"
"    border-color: rgb(180, 180, 180);\n"
"}")
        self.start_button.setObjectName("start_button")
        self.horizontalLayout_buttons.addWidget(self.start_button)
        self.stop_button = QtWidgets.QPushButton(self.groupBox_control)
        self.stop_button.setEnabled(False)
        self.stop_button.setMinimumSize(QtCore.QSize(0, 50))
        font = QtGui.QFont()
        font.setFamily("微软雅黑")
        font.setPointSize(14)
        font.setBold(True)
        font.setItalic(False)
        font.setWeight(75)
        self.stop_button.setFont(font)
        self.stop_button.setStyleSheet("QPushButton {\n"
"    background-color: rgb(34, 56, 117);\n"
"    color: white;\n"
"    border: 2px solid rgb(24, 46, 107);\n"
"    border-radius: 8px;\n"
"    padding: 6px 12px;\n"
"    font: bold 14pt \"微软雅黑\";\n"
"}\n"
"QPushButton:hover {\n"
"    background-color: rgb(0, 170, 255);\n"
"    color: rgb(0, 255, 255);\n"
"    border-color: rgb(0, 150, 235);\n"
"}\n"
"QPushButton:pressed {\n"
"    background-color: rgb(134, 134, 0);\n"
"    border-color: rgb(114, 114, 0);\n"
"}\n"
"QPushButton:disabled {\n"
"    background-color: rgb(200, 200, 200);\n"
"    color: rgb(150, 150, 150);\n"
"    border-color: rgb(180, 180, 180);\n"
"}")
        self.stop_button.setObjectName("stop_button")
        self.horizontalLayout_buttons.addWidget(self.stop_button)
        self.verticalLayout_control_buttons.addLayout(self.horizontalLayout_buttons)
        self.export_button = QtWidgets.QPushButton(self.groupBox_control)
        self.export_button.setMinimumSize(QtCore.QSize(0, 40))
        font = QtGui.QFont()
        font.setFamily("微软雅黑")
        font.setPointSize(12)
        font.setBold(True)
        font.setItalic(False)
        font.setWeight(75)
        self.export_button.setFont(font)
        self.export_button.setStyleSheet("QPushButton {\n"
"    background-color: rgb(34, 56, 117);\n"
"    color: white;\n"
"    border: 2px solid rgb(24, 46, 107);\n"
"    border-radius: 8px;\n"
"    padding: 6px 12px;\n"
"    font: bold 12pt \"微软雅黑\";\n"
"}\n"
"QPushButton:hover {\n"
"    background-color: rgb(0, 170, 255);\n"
"    color: rgb(0, 255, 255);\n"
"    border-color: rgb(0, 150, 235);\n"
"}\n"
"QPushButton:pressed {\n"
"    background-color: rgb(134, 134, 0);\n"
"    border-color: rgb(114, 114, 0);\n"
"}")
        self.export_button.setObjectName("export_button")
        self.verticalLayout_control_buttons.addWidget(self.export_button)
        self.verticalLayout_control.addWidget(self.groupBox_control)
        self.groupBox_status = QtWidgets.QGroupBox(self.control_panel)
        font = QtGui.QFont()
        font.setPointSize(12)
        font.setBold(True)
        font.setWeight(75)
        self.groupBox_status.setFont(font)
        self.groupBox_status.setStyleSheet("QGroupBox {\n"
"    border: 2px solid rgb(34, 56, 117);\n"
"    border-radius: 8px;\n"
"    margin-top: 10px;\n"
"    padding-top: 10px;\n"
"    background-color: rgb(255, 255, 255);\n"
"}\n"
"QGroupBox::title {\n"
"    subcontrol-origin: margin;\n"
"    subcontrol-position: top left;\n"
"    padding: 0 5px;\n"
"    color: rgb(34, 56, 117);\n"
"}")
        self.groupBox_status.setObjectName("groupBox_status")
        self.verticalLayout_status = QtWidgets.QVBoxLayout(self.groupBox_status)
        self.verticalLayout_status.setObjectName("verticalLayout_status")
        self.status_label = QtWidgets.QLabel(self.groupBox_status)
        font = QtGui.QFont()
        font.setPointSize(11)
        self.status_label.setFont(font)
        self.status_label.setObjectName("status_label")
        self.verticalLayout_status.addWidget(self.status_label)
        self.count_label = QtWidgets.QLabel(self.groupBox_status)
        font = QtGui.QFont()
        font.setPointSize(11)
        self.count_label.setFont(font)
        self.count_label.setObjectName("count_label")
        self.verticalLayout_status.addWidget(self.count_label)
        self.verticalLayout_control.addWidget(self.groupBox_status)
        spacerItem = QtWidgets.QSpacerItem(20, 40, QtWidgets.QSizePolicy.Minimum, QtWidgets.QSizePolicy.Expanding)
        self.verticalLayout_control.addItem(spacerItem)
        self.horizontalLayout_main.addWidget(self.control_panel)
        self.display_panel = QtWidgets.QWidget(Device2500Widget)
        self.display_panel.setStyleSheet("background-color: rgb(255, 255, 255);")
        self.display_panel.setObjectName("display_panel")
        self.verticalLayout_display = QtWidgets.QVBoxLayout(self.display_panel)
        self.verticalLayout_display.setSpacing(10)
        self.verticalLayout_display.setObjectName("verticalLayout_display")
        self.groupBox_current_value = QtWidgets.QGroupBox(self.display_panel)
        self.groupBox_current_value.setMinimumSize(QtCore.QSize(0, 120))
        self.groupBox_current_value.setMaximumSize(QtCore.QSize(16777215, 150))
        font = QtGui.QFont()
        font.setPointSize(12)
        font.setBold(True)
        font.setWeight(75)
        self.groupBox_current_value.setFont(font)
        self.groupBox_current_value.setStyleSheet("QGroupBox {\n"
"    border: 2px solid rgb(34, 56, 117);\n"
"    border-radius: 8px;\n"
"    margin-top: 10px;\n"
"    padding-top: 10px;\n"
"    background-color: rgb(240, 248, 255);\n"
"}\n"
"QGroupBox::title {\n"
"    subcontrol-origin: margin;\n"
"    subcontrol-position: top left;\n"
"    padding: 0 5px;\n"
"    color: rgb(34, 56, 117);\n"
"}")
        self.groupBox_current_value.setObjectName("groupBox_current_value")
        self.verticalLayout_current = QtWidgets.QVBoxLayout(self.groupBox_current_value)
        self.verticalLayout_current.setObjectName("verticalLayout_current")
        self.current_value_label = QtWidgets.QLabel(self.groupBox_current_value)
        font = QtGui.QFont()
        font.setPointSize(36)
        font.setBold(True)
        font.setWeight(75)
        self.current_value_label.setFont(font)
        self.current_value_label.setStyleSheet("QLabel {\n"
"    color: rgb(34, 56, 117);\n"
"    background-color: transparent;\n"
"}")
        self.current_value_label.setAlignment(QtCore.Qt.AlignCenter)
        self.current_value_label.setObjectName("current_value_label")
        self.verticalLayout_current.addWidget(self.current_value_label)
        self.verticalLayout_display.addWidget(self.groupBox_current_value)
        self.tabWidget_data = QtWidgets.QTabWidget(self.display_panel)
        font = QtGui.QFont()
        font.setPointSize(11)
        self.tabWidget_data.setFont(font)
        self.tabWidget_data.setStyleSheet("QTabWidget {\n"
"    background-color: rgb(255, 255, 255);\n"
"    border: 2px solid rgb(34, 56, 117);\n"
"    border-radius: 5px;\n"
"}\n"
"QTabBar::tab {\n"
"    background-color: rgb(240, 240, 240);\n"
"    color: rgb(34, 56, 117);\n"
"    border: 1px solid rgb(34, 56, 117);\n"
"    border-bottom: none;\n"
"    border-top-left-radius: 5px;\n"
"    border-top-right-radius: 5px;\n"
"    padding: 8px 20px;\n"
"    font: 11pt \"微软雅黑\";\n"
"}\n"
"QTabBar::tab:selected {\n"
"    background-color: rgb(34, 56, 117);\n"
"    color: white;\n"
"}\n"
"QTabBar::tab:hover {\n"
"    background-color: rgb(235, 240, 250);\n"
"}")
        self.tabWidget_data.setObjectName("tabWidget_data")
        self.tab_table = QtWidgets.QWidget()
        self.tab_table.setObjectName("tab_table")
        self.verticalLayout_table = QtWidgets.QVBoxLayout(self.tab_table)
        self.verticalLayout_table.setObjectName("verticalLayout_table")
        self.data_table = QtWidgets.QTableView(self.tab_table)
        self.data_table.setStyleSheet("QTableView {\n"
"    background-color: rgb(255, 255, 255);\n"
"    border: 1px solid rgb(34, 56, 117);\n"
"    gridline-color: rgb(200, 200, 200);\n"
"    font: 10pt \"微软雅黑\";\n"
"}\n"
"QTableView::item {\n"
"    padding: 5px;\n"
"}\n"
"QTableView::item:selected {\n"
"    background-color: rgb(34, 56, 117);\n"
"    color: white;\n"
"}\n"
"QHeaderView::section {\n"
"    background-color: rgb(34, 56, 117);\n"
"    color: white;\n"
"    padding: 5px;\n"
"    border: 1px solid rgb(24, 46, 107);\n"
"    font: bold 10pt \"微软雅黑\";\n"
"}")
        self.data_table.setAlternatingRowColors(True)
        self.data_table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.data_table.setObjectName("data_table")
        self.verticalLayout_table.addWidget(self.data_table)
        self.tabWidget_data.addTab(self.tab_table, "")
        self.tab_chart = QtWidgets.QWidget()
        self.tab_chart.setObjectName("tab_chart")
        self.verticalLayout_chart = QtWidgets.QVBoxLayout(self.tab_chart)
        self.verticalLayout_chart.setObjectName("verticalLayout_chart")
        self.plot_widget = QtWidgets.QWidget(self.tab_chart)
        self.plot_widget.setStyleSheet("background-color: rgb(255, 255, 255);\n"
"border: 1px solid rgb(34, 56, 117);")
        self.plot_widget.setObjectName("plot_widget")
        self.verticalLayout_chart.addWidget(self.plot_widget)
        self.tabWidget_data.addTab(self.tab_chart, "")
        self.tab_stats = QtWidgets.QWidget()
        self.tab_stats.setObjectName("tab_stats")
        self.verticalLayout_stats = QtWidgets.QVBoxLayout(self.tab_stats)
        self.verticalLayout_stats.setObjectName("verticalLayout_stats")
        self.stats_label = QtWidgets.QLabel(self.tab_stats)
        font = QtGui.QFont()
        font.setFamily("微软雅黑")
        font.setPointSize(11)
        font.setBold(False)
        font.setItalic(False)
        font.setWeight(50)
        self.stats_label.setFont(font)
        self.stats_label.setStyleSheet("QLabel {\n"
"    background-color: rgb(255, 255, 255);\n"
"    border: 1px solid rgb(34, 56, 117);\n"
"    border-radius: 5px;\n"
"    padding: 15px;\n"
"    font: 11pt \"微软雅黑\";\n"
"    color: rgb(34, 56, 117);\n"
"}")
        self.stats_label.setAlignment(QtCore.Qt.AlignLeading|QtCore.Qt.AlignLeft|QtCore.Qt.AlignTop)
        self.stats_label.setWordWrap(True)
        self.stats_label.setObjectName("stats_label")
        self.verticalLayout_stats.addWidget(self.stats_label)
        self.tabWidget_data.addTab(self.tab_stats, "")
        self.verticalLayout_display.addWidget(self.tabWidget_data)
        self.horizontalLayout_main.addWidget(self.display_panel)

        self.retranslateUi(Device2500Widget)
        self.tabWidget_data.setCurrentIndex(0)
        QtCore.QMetaObject.connectSlotsByName(Device2500Widget)

    def retranslateUi(self, Device2500Widget):
        _translate = QtCore.QCoreApplication.translate
        Device2500Widget.setWindowTitle(_translate("Device2500Widget", "Keithley 2500 万用表"))
        self.groupBox_function.setTitle(_translate("Device2500Widget", "测量功能"))
        self.label_function.setText(_translate("Device2500Widget", "测量类型:"))
        self.function_combo.setItemText(0, _translate("Device2500Widget", "DC 电压"))
        self.function_combo.setItemText(1, _translate("Device2500Widget", "AC 电压"))
        self.function_combo.setItemText(2, _translate("Device2500Widget", "DC 电流"))
        self.function_combo.setItemText(3, _translate("Device2500Widget", "AC 电流"))
        self.function_combo.setItemText(4, _translate("Device2500Widget", "2线电阻"))
        self.function_combo.setItemText(5, _translate("Device2500Widget", "4线电阻"))
        self.function_combo.setItemText(6, _translate("Device2500Widget", "电容"))
        self.function_combo.setItemText(7, _translate("Device2500Widget", "频率"))
        self.function_combo.setItemText(8, _translate("Device2500Widget", "周期"))
        self.function_combo.setItemText(9, _translate("Device2500Widget", "二极管"))
        self.function_combo.setItemText(10, _translate("Device2500Widget", "连续性"))
        self.groupBox_params.setTitle(_translate("Device2500Widget", "测量参数"))
        self.label_range.setText(_translate("Device2500Widget", "量程:"))
        self.range_auto_checkbox.setText(_translate("Device2500Widget", "自动"))
        self.label_nplc.setText(_translate("Device2500Widget", "NPLC:"))
        self.label_delay.setText(_translate("Device2500Widget", "延迟 (s):"))
        self.label_count.setText(_translate("Device2500Widget", "次数:"))
        self.label_continuous.setText(_translate("Device2500Widget", "连续模式:"))
        self.continuous_mode_checkbox.setText(_translate("Device2500Widget", "无限测量（直到停止）"))
        self.groupBox_control.setTitle(_translate("Device2500Widget", "控制"))
        self.start_button.setText(_translate("Device2500Widget", "开始"))
        self.stop_button.setText(_translate("Device2500Widget", "停止"))
        self.export_button.setText(_translate("Device2500Widget", "导出数据"))
        self.groupBox_status.setTitle(_translate("Device2500Widget", "状态"))
        self.status_label.setText(_translate("Device2500Widget", "状态: 就绪"))
        self.count_label.setText(_translate("Device2500Widget", "测量次数: 0"))
        self.groupBox_current_value.setTitle(_translate("Device2500Widget", "当前测量值"))
        self.current_value_label.setText(_translate("Device2500Widget", "-- --"))
        self.tabWidget_data.setTabText(self.tabWidget_data.indexOf(self.tab_table), _translate("Device2500Widget", "数据表格"))
        self.tabWidget_data.setTabText(self.tabWidget_data.indexOf(self.tab_chart), _translate("Device2500Widget", "趋势图表"))
        self.stats_label.setText(_translate("Device2500Widget", "暂无统计数据\n"
"\n"
"测量开始后将显示：\n"
"- 测量次数\n"
"- 最大值\n"
"- 最小值\n"
"- 平均值\n"
"- 标准差"))
        self.tabWidget_data.setTabText(self.tabWidget_data.indexOf(self.tab_stats), _translate("Device2500Widget", "统计信息"))
