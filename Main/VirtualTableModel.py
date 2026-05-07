from PyQt5.QtCore import QAbstractTableModel, Qt, QModelIndex
from PyQt5.QtGui import QColor, QFont




def format_table_number(value, lower_threshold=1e-3, upper_threshold=1e3, decimal_places=6, sci_decimal_places=6):
    """表格数值显示规则：仅当绝对值小于下阈值或大于等于上阈值时使用科学计数法。"""
    try:
        num = float(value)
    except (ValueError, TypeError):
        return str(value)

    if abs(num) < 1e-12:
        return "0"

    abs_num = abs(num)
    if abs_num < lower_threshold or abs_num >= upper_threshold:
        return f"{num:.{sci_decimal_places}e}"

    formatted = f"{num:.{decimal_places}f}".rstrip('0').rstrip('.')
    return formatted if formatted not in ('-0', '') else '0'

class VirtualTableModel(QAbstractTableModel):
    """
    虚拟表格模型 - 只在需要时创建单元格数据
    不预先创建所有 QTableWidgetItem，大幅降低内存占用和渲染时间
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._data = []  # 存储原始数据 [[row1], [row2], ...]
        self._headers = []  # 列表头

    def set_data(self, data, headers):
        """
        设置表格数据
        :param data: 二维列表 [[row1], [row2], ...]
        :param headers: 列表头列表
        """
        self.beginResetModel()
        self._data = data
        self._headers = headers
        self.endResetModel()

    def clear_data(self):
        """清空数据"""
        self.beginResetModel()
        self._data = []
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        """返回行数"""
        return len(self._data)

    def columnCount(self, parent=QModelIndex()):
        """返回列数"""
        return len(self._headers) if self._headers else 0

    def data(self, index, role=Qt.DisplayRole):
        """
        返回单元格数据（按需创建，不预先存储）
        :param index: 单元格索引
        :param role: 数据角色（显示、背景色、字体等）
        """
        if not index.isValid():
            return None

        row = index.row()
        col = index.column()

        if row >= len(self._data) or col >= len(self._data[0]):
            return None

        # 显示数据
        if role == Qt.DisplayRole:
            value = self._data[row][col]
            if isinstance(value, (int, float)):
                return format_table_number(value)
            return str(value)

        # 背景色（交替行）
        elif role == Qt.BackgroundRole:
            if row % 2 == 0:
                return QColor(230, 240, 255)
            else:
                return QColor(255, 255, 255)

        # 字体
        elif role == Qt.FontRole:
            return QFont("", 9)

        # 对齐方式
        elif role == Qt.TextAlignmentRole:
            return Qt.AlignCenter

        return None

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        """
        返回表头数据
        :param section: 行号或列号
        :param orientation: 水平或垂直
        :param role: 数据角色
        """
        if role == Qt.DisplayRole:
            if orientation == Qt.Horizontal:
                if section < len(self._headers):
                    return self._headers[section]
            elif orientation == Qt.Vertical:
                return str(section + 1)  # 行号从 1 开始

        # 表头字体
        elif role == Qt.FontRole:
            return QFont("", 10, QFont.Bold)

        # 表头背景色
        elif role == Qt.BackgroundRole:
            return QColor(180, 220, 255)

        # 表头对齐方式
        elif role == Qt.TextAlignmentRole:
            return Qt.AlignCenter

        return None


class StatTableModel(QAbstractTableModel):
    """
    统计表格模型 - 直接存储二维表格数据，避免列索引映射错误
    第一列为统计项，用于和主表“索引”列对齐
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._rows = []
        self._headers = []

    def set_data(self, rows, headers):
        """设置统计表二维数据"""
        self.beginResetModel()
        self._rows = rows
        self._headers = headers
        self.endResetModel()

    def clear_data(self):
        """清空数据"""
        self.beginResetModel()
        self._rows = []
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return len(self._rows)

    def columnCount(self, parent=QModelIndex()):
        return len(self._headers) if self._headers else 0

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None

        row = index.row()
        col = index.column()

        if row >= len(self._rows) or col >= len(self._rows[row]):
            return None

        if role == Qt.DisplayRole:
            return self._rows[row][col]
        elif role == Qt.BackgroundRole:
            return QColor(255, 240, 200)
        elif role == Qt.FontRole:
            return QFont("", 9, QFont.Bold)
        elif role == Qt.ForegroundRole:
            if col in [2, 3, 4, 5]:
                return QColor(255, 0, 0)
            return None
        elif role == Qt.TextAlignmentRole:
            return Qt.AlignCenter

        return None

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            if section < len(self._headers):
                return self._headers[section]
        elif role == Qt.FontRole:
            return QFont("", 10, QFont.Bold)
        elif role == Qt.BackgroundRole:
            return QColor(180, 220, 255)
        elif role == Qt.TextAlignmentRole:
            return Qt.AlignCenter

        return None
