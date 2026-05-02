import os
import glob
import csv
from datetime import datetime

class HistoryManager:
    def __init__(self, history_dir='History', max_records=10):
        # 【修复】使用绝对路径，确保无论从哪里运行都读取同一个目录
        # 获取项目根目录（Main 的父目录）
        current_dir = os.path.dirname(os.path.abspath(__file__))  # Main 目录
        project_root = os.path.dirname(current_dir)  # 项目根目录
        self.history_dir = os.path.join(project_root, history_dir)
        self.max_records = max_records
        self._ensure_directory()
    
    def _ensure_directory(self):
        """确保 History 目录存在"""
        if not os.path.exists(self.history_dir):
            os.makedirs(self.history_dir)
    
    def generate_filename(self, scan_mode, range_info, timestamp=None):
        """生成文件名"""
        if timestamp is None:
            timestamp = datetime.now()
        
        mode_map = {
            'LIN': '线性扫描',
            'LOG': '对数扫描',
            'LIST': '列表扫描',
            'BIAS': '偏置模式',
            'SCAN': '扫描模式'
        }
        mode_str = mode_map.get(scan_mode, '未知模式')
        
        # 处理量程信息
        if isinstance(range_info, dict):
            start = range_info.get('start', 0)
            stop = range_info.get('stop', 0)
            unit = range_info.get('unit', 'V')
            
            # 【修复】偏置模式显示单个值，扫描模式显示范围
            if scan_mode == 'BIAS':
                # 偏置模式：只显示一个值
                range_str = f"{start}{unit}"
            else:
                # 扫描模式：显示范围
                range_str = f"{start}{unit}_{stop}{unit}"
        else:
            range_str = str(range_info)
        
        time_str = timestamp.strftime('%Y%m%d_%H%M%S')
        return f"{mode_str}-{range_str}-{time_str}.csv"
    
    def save_scan_result(self, data_handler, metadata):
        """
        保存扫描结果
        :param data_handler: TableDataHandler 实例
        :param metadata: 元数据字典
        """
        filename = self.generate_filename(
            metadata['scan_mode'],
            metadata['range_info'],
            metadata.get('timestamp')
        )
        filepath = os.path.join(self.history_dir, filename)
        
        # 使用 DataHandler 的导出功能
        try:
            # 获取当前勾选状态
            show_voltage = metadata.get('show_voltage', True)
            show_current = metadata.get('show_current', True)
            show_resist = metadata.get('show_resist', False)
            show_power = metadata.get('show_power', False)
            
            # 直接保存 CSV（不需要图表）
            self._export_table_to_csv(
                data_handler, filepath,
                show_voltage, show_current, show_resist, show_power
            )
            
            print(f"历史记录已保存: {filename}")
            
            # 清理旧记录
            self.cleanup_old_records()
            
            return True
        except Exception as e:
            print(f"保存历史记录失败: {e}")
            return False
    
    def _export_table_to_csv(self, data_handler, filepath, 
                             show_voltage, show_current, show_resist, show_power):
        """导出表格到 CSV（复用 DataHandler 的逻辑）"""
        # 直接调用 DataHandler 的私有方法
        data_handler._export_table_to_csv(
            filepath, show_voltage, show_current, show_resist, show_power
        )
    
    def load_history_list(self):
        """
        加载历史记录列表
        :return: 文件信息列表 [{'filename': ..., 'mtime': ..., 'size': ...}, ...]
        """
        files = glob.glob(os.path.join(self.history_dir, '*.csv'))
        history_list = []
        
        for file in files:
            try:
                stat = os.stat(file)
                history_list.append({
                    'filename': os.path.basename(file),
                    'filepath': file,
                    'mtime': stat.st_mtime,
                    'size': stat.st_size,
                    'mtime_str': datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d %H:%M:%S')
                })
            except Exception as e:
                print(f"读取文件信息失败: {file}, {e}")
        
        # 按修改时间倒序排列
        history_list.sort(key=lambda x: x['mtime'], reverse=True)
        return history_list
    
    def load_history_data(self, filename):
        """
        加载指定历史记录的数据
        :param filename: 文件名
        :return: (data_rows, metadata)
        """
        filepath = os.path.join(self.history_dir, filename)
        
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"文件不存在: {filename}")
        
        data_rows = []
        metadata = self._parse_filename(filename)
        
        with open(filepath, 'r', encoding='utf-8-sig') as f:
            reader = csv.reader(f)
            for row in reader:
                data_rows.append(row)
        
        return data_rows, metadata
    
    def _parse_filename(self, filename):
        """从文件名解析元数据"""
        # 文件名格式: {模式}-{量程}-{时间戳}.csv
        parts = filename.replace('.csv', '').split('-')
        
        if len(parts) >= 3:
            return {
                'scan_mode': parts[0],
                'range_info': parts[1],
                'timestamp': parts[2]
            }
        return {}
    
    def delete_history(self, filename):
        """删除指定历史记录"""
        filepath = os.path.join(self.history_dir, filename)
        
        try:
            if os.path.exists(filepath):
                os.remove(filepath)
                print(f"已删除历史记录: {filename}")
                return True
            else:
                print(f"文件不存在: {filename}")
                return False
        except Exception as e:
            print(f"删除文件失败: {filename}, {e}")
            return False
    
    def cleanup_old_records(self):
        """清理超过限制的旧记录"""
        files = glob.glob(os.path.join(self.history_dir, '*.csv'))
        files.sort(key=os.path.getmtime, reverse=True)
        
        # 删除超过限制的文件
        for file in files[self.max_records:]:
            try:
                os.remove(file)
                print(f"已删除旧记录: {os.path.basename(file)}")
            except Exception as e:
                print(f"删除文件失败: {file}, {e}")
    
    def clear_all_history(self):
        """清空所有历史记录"""
        files = glob.glob(os.path.join(self.history_dir, '*.csv'))
        
        for file in files:
            try:
                os.remove(file)
            except Exception as e:
                print(f"删除文件失败: {file}, {e}")
        
        print(f"已清空所有历史记录，共 {len(files)} 个文件")
