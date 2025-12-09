import sqlite3
import json
import os
from datetime import datetime
from typing import Dict, List, Any, Optional
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment

class InventoryManager:
    def __init__(self, db_file="data/inventory.db"):
        db_path = os.path.join(os.path.dirname(__file__), 'data', 'inventory.db')
        self.db_file = db_path
        self._init_database()
    
    def _init_database(self):
        """初始化数据库表结构"""
        if not os.path.exists("data"):
            os.makedirs("data")
            
        conn = sqlite3.connect(self.db_file)
        try:
            cursor = conn.cursor()
            
            # 创建库存表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS inventory (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    shelf TEXT NOT NULL,
                    category TEXT NOT NULL,
                    model TEXT NOT NULL,
                    quantity INTEGER DEFAULT 0,
                    description TEXT,
                    created_time TEXT NOT NULL,
                    updated_time TEXT NOT NULL,
                    UNIQUE(shelf, category, model)
                )
            ''')
            
            # 创建操作日志表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS operation_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    type TEXT NOT NULL,
                    shelf TEXT NOT NULL,
                    category TEXT NOT NULL,
                    model TEXT NOT NULL,
                    quantity INTEGER NOT NULL,
                    timestamp TEXT NOT NULL,
                    remark TEXT DEFAULT ''
                )
            ''')
            
            # 检查并添加remark字段（如果不存在）
            cursor.execute("PRAGMA table_info(operation_logs)")
            columns = [col[1] for col in cursor.fetchall()]
            if 'remark' not in columns:
                cursor.execute("ALTER TABLE operation_logs ADD COLUMN remark TEXT DEFAULT ''")
            
            # 创建台账模板表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS ledger_templates (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    description TEXT,
                    columns TEXT NOT NULL,  -- 以JSON格式存储列定义
                    created_time TEXT NOT NULL,
                    updated_time TEXT NOT NULL,
                    UNIQUE(name)
                )
            ''')
            
            # 创建台账记录表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS ledger_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    template_id INTEGER NOT NULL,
                    data TEXT NOT NULL,  -- 以JSON格式存储记录数据
                    created_time TEXT NOT NULL,
                    updated_time TEXT NOT NULL,
                    FOREIGN KEY(template_id) REFERENCES ledger_templates(id) ON DELETE CASCADE
                )
            ''')
            
            # 创建导出模板表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS export_templates (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    description TEXT,
                    config TEXT NOT NULL,  -- 以JSON格式存储导出配置
                    created_time TEXT NOT NULL,
                    updated_time TEXT NOT NULL,
                    UNIQUE(name)
                )
            ''')
            

            
            conn.commit()
        finally:
            conn.close()
    
    def _get_connection(self):
        """获取数据库连接"""
        return sqlite3.connect(self.db_file)
    

    

    
    # 台账管理相关方法
    def add_ledger_template(self, name, description="", columns=None):
        """添加台账模板"""
        if columns is None:
            columns = []
            
        try:
            current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            conn = self._get_connection()
            
            try:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO ledger_templates 
                    (name, description, columns, created_time, updated_time)
                    VALUES (?, ?, ?, ?, ?)
                ''', (name, description, json.dumps(columns), current_time, current_time))
                
                conn.commit()
                return True, "台账模板添加成功"
                
            finally:
                conn.close()
                
        except Exception as e:
            print(f"添加台账模板时出错: {e}")
            return False, f"添加台账模板失败: {str(e)}"
    
    def get_ledger_templates(self):
        """获取所有台账模板"""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT id, name, description, columns, created_time, updated_time FROM ledger_templates")
            rows = cursor.fetchall()
            
            templates = []
            for row in rows:
                template_id = row[0]
                columns = json.loads(row[3])
                
                # 计算记录数
                cursor.execute("SELECT COUNT(*) FROM ledger_records WHERE template_id=?", (template_id,))
                record_count = cursor.fetchone()[0]
                
                templates.append({
                    "id": template_id,
                    "name": row[1],
                    "description": row[2],
                    "columns": columns,
                    "column_count": len(columns),
                    "record_count": record_count,
                    "created_time": row[4],
                    "updated_time": row[5]
                })
            
            return templates
        finally:
            conn.close()
    
    def get_ledger_template(self, template_id):
        """获取特定台账模板"""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id, name, description, columns, created_time, updated_time FROM ledger_templates WHERE id=?",
                (template_id,)
            )
            row = cursor.fetchone()
            
            if row:
                return {
                    "id": row[0],
                    "name": row[1],
                    "description": row[2],
                    "columns": json.loads(row[3]),
                    "created_time": row[4],
                    "updated_time": row[5]
                }
            else:
                return None
        finally:
            conn.close()
    
    def update_ledger_template(self, template_id, name=None, description=None, columns=None):
        """更新台账模板"""
        try:
            current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            conn = self._get_connection()
            
            try:
                cursor = conn.cursor()
                
                # 获取当前模板信息
                cursor.execute("SELECT name, description, columns FROM ledger_templates WHERE id=?", (template_id,))
                current = cursor.fetchone()
                
                if not current:
                    return False, "台账模板不存在"
                    
                # 准备更新字段
                update_name = name if name is not None else current[0]
                update_description = description if description is not None else current[1]
                update_columns = columns if columns is not None else json.loads(current[2])
                
                cursor.execute('''
                    UPDATE ledger_templates 
                    SET name=?, description=?, columns=?, updated_time=? 
                    WHERE id=?
                ''', (update_name, update_description, json.dumps(update_columns), current_time, template_id))
                
                conn.commit()
                return True, "台账模板更新成功"
                
            finally:
                conn.close()
                
        except Exception as e:
            print(f"更新台账模板时出错: {e}")
            return False, f"更新台账模板失败: {str(e)}"
    
    def delete_ledger_template(self, template_id):
        """删除台账模板"""
        try:
            conn = self._get_connection()
            
            try:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM ledger_templates WHERE id=?", (template_id,))
                
                conn.commit()
                return True, "台账模板删除成功"
                
            finally:
                conn.close()
                
        except Exception as e:
            print(f"删除台账模板时出错: {e}")
            return False, f"删除台账模板失败: {str(e)}"
    
    def add_ledger_record(self, template_id, data):
        """添加台账记录"""
        try:
            current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            conn = self._get_connection()
            
            try:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO ledger_records 
                    (template_id, data, created_time, updated_time)
                    VALUES (?, ?, ?, ?)
                ''', (template_id, json.dumps(data), current_time, current_time))
                
                conn.commit()
                return True, "台账记录添加成功"
                
            finally:
                conn.close()
                
        except Exception as e:
            print(f"添加台账记录时出错: {e}")
            return False, f"添加台账记录失败: {str(e)}"
    
    def get_ledger_records(self, template_id):
        """获取特定模板的所有台账记录"""
        try:
            conn = self._get_connection()
            try:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT id, data, created_time, updated_time FROM ledger_records WHERE template_id=? ORDER BY created_time",
                    (template_id,)
                )
                rows = cursor.fetchall()
                
                records = []
                for row in rows:
                    try:
                        data = json.loads(row[1])
                    except json.JSONDecodeError:
                        data = {}
                    
                    records.append({
                        "id": row[0],
                        "data": data,
                        "created_time": row[2],
                        "updated_time": row[3]
                    })
                
                return records
            finally:
                conn.close()
        except Exception as e:
            print(f"获取台账记录时出错: {e}")
            return []
    
    def update_ledger_record(self, record_id, data):
        """更新台账记录"""
        try:
            current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            conn = self._get_connection()
            
            try:
                cursor = conn.cursor()
                cursor.execute('''
                    UPDATE ledger_records 
                    SET data=?, updated_time=? 
                    WHERE id=?
                ''', (json.dumps(data), current_time, record_id))
                
                conn.commit()
                return True, "台账记录更新成功"
                
            finally:
                conn.close()
                
        except Exception as e:
            print(f"更新台账记录时出错: {e}")
            return False, f"更新台账记录失败: {str(e)}"
    
    def delete_ledger_record(self, record_id):
        """删除台账记录"""
        try:
            conn = self._get_connection()
            
            try:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM ledger_records WHERE id=?", (record_id,))
                
                conn.commit()
                return True, "台账记录删除成功"
                
            finally:
                conn.close()
                
        except Exception as e:
            print(f"删除台账记录时出错: {e}")
            return False, f"删除台账记录失败: {str(e)}"
    
    def batch_update_ledger_records(self, template_id, records):
        """批量更新台账记录"""
        try:
            current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            conn = self._get_connection()
            
            try:
                cursor = conn.cursor()
                
                # 先删除所有旧记录
                cursor.execute("DELETE FROM ledger_records WHERE template_id=?", (template_id,))
                
                # 插入所有新记录
                for record in records:
                    # 只取data字段进行存储
                    record_data = record.get('data', {})
                    cursor.execute('''
                        INSERT INTO ledger_records 
                        (template_id, data, created_time, updated_time)
                        VALUES (?, ?, ?, ?)
                    ''', (template_id, json.dumps(record_data), current_time, current_time))
                
                conn.commit()
                return True, "台账记录批量更新成功"
                
            finally:
                conn.close()
                
        except Exception as e:
            print(f"批量更新台账记录时出错: {e}")
            return False, f"批量更新台账记录失败: {str(e)}"
    
    # 导出模板管理相关方法
    def add_export_template(self, name, description="", config=None):
        """添加导出模板"""
        if config is None:
            config = {"sheets": []}
            
        try:
            current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            conn = self._get_connection()
            
            try:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO export_templates 
                    (name, description, config, created_time, updated_time)
                    VALUES (?, ?, ?, ?, ?)
                ''', (name, description, json.dumps(config), current_time, current_time))
                
                conn.commit()
                return True, "导出模板添加成功"
                
            finally:
                conn.close()
                
        except Exception as e:
            print(f"添加导出模板时出错: {e}")
            error_msg = str(e)
            # 检查是否为UNIQUE约束失败错误
            if 'UNIQUE constraint failed' in error_msg or 'export_templates.name' in error_msg:
                error_msg = '导出模板名称已存在，请输入其他名称'
            return False, f"添加导出模板失败: {error_msg}"
    
    def get_export_templates(self):
        """获取所有导出模板"""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT id, name, description, config, created_time, updated_time FROM export_templates")
            rows = cursor.fetchall()
            
            templates = []
            for row in rows:
                templates.append({
                    "id": row[0],
                    "name": row[1],
                    "description": row[2],
                    "config": json.loads(row[3]),
                    "created_time": row[4],
                    "updated_time": row[5]
                })
            
            return templates
        finally:
            conn.close()
    
    def get_export_template(self, template_id):
        """获取特定导出模板"""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id, name, description, config, created_time, updated_time FROM export_templates WHERE id=?",
                (template_id,)
            )
            row = cursor.fetchone()
            
            if row:
                # 将config字段从JSON字符串解析为Python对象
                config = json.loads(row[3]) if row[3] else {}
                return {
                    "id": row[0],
                    "name": row[1],
                    "description": row[2],
                    "config": config,
                    "created_time": row[4],
                    "updated_time": row[5]
                }
            else:
                return None
        finally:
            conn.close()
    
    def update_export_template(self, template_id, name=None, description=None, config=None):
        """更新导出模板"""
        try:
            current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            conn = self._get_connection()
            
            try:
                cursor = conn.cursor()
                
                # 获取当前模板信息
                cursor.execute("SELECT name, description, config FROM export_templates WHERE id=?", (template_id,))
                current = cursor.fetchone()
                
                if not current:
                    return False, "导出模板不存在"
                    
                # 准备更新字段
                update_name = name if name is not None else current[0]
                update_description = description if description is not None else current[1]
                update_config = config if config is not None else json.loads(current[2])
                
                cursor.execute('''
                    UPDATE export_templates 
                    SET name=?, description=?, config=?, updated_time=? 
                    WHERE id=?
                ''', (update_name, update_description, json.dumps(update_config), current_time, template_id))
                
                conn.commit()
                return True, "导出模板更新成功"
                
            finally:
                conn.close()
                
        except Exception as e:
            print(f"更新导出模板时出错: {e}")
            error_msg = str(e)
            # 检查是否为UNIQUE约束失败错误
            if 'UNIQUE constraint failed' in error_msg or 'export_templates.name' in error_msg:
                error_msg = '导出模板名称已存在，请输入其他名称'
            return False, f"更新导出模板失败: {error_msg}"
    
    def delete_export_template(self, template_id):
        """删除导出模板"""
        try:
            conn = self._get_connection()
            
            try:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM export_templates WHERE id=?", (template_id,))
                
                if cursor.rowcount == 0:
                    return False, "导出模板不存在"
                    
                conn.commit()
                return True, "导出模板删除成功"
                
            finally:
                conn.close()
                
        except Exception as e:
            print(f"删除导出模板时出错: {e}")
            return False, f"删除导出模板失败: {str(e)}"

    def export_ledgers_to_excel(self, export_config, ledger_ids=None):
        """导出指定台账模板的所有记录到Excel文件，支持灵活的导出配置
           ledger_ids: 可选参数，指定要导出的具体台账记录ID列表
        """
        from openpyxl import Workbook
        from openpyxl.styles import Font, Alignment
        import io
        
        # 创建工作簿
        wb = Workbook()
        
        # 移除默认的Sheet
        if 'Sheet' in wb.sheetnames:
            del wb['Sheet']
        
        # 处理每个Sheet的配置
        for sheet_config in export_config['sheets']:
            sheet_name = sheet_config['name'] or f'Sheet_{len(wb.sheetnames) + 1}'
            ledgers = sheet_config['ledgers'] or []
            
            # 创建工作表
            ws = wb.create_sheet(sheet_name)
            
            # 当前列偏移量，用于在同一sheet中按列排列多个台账
            current_col_offset = 0
            
            for template_id in ledgers:
                # 获取台账模板信息
                template = self.get_ledger_template(template_id)
                if not template:
                    continue
                
                # 获取台账列信息
                if isinstance(template['columns'], str) and template['columns']:
                    columns = json.loads(template['columns'])
                elif isinstance(template['columns'], list):
                    columns = template['columns']
                else:
                    columns = []
                
                # 写入台账名称作为标题（在第一行）
                template_name_cell = ws[f'{chr(65 + current_col_offset)}1']
                template_name_cell.value = template['name']
                template_name_cell.font = Font(bold=True, size=14)
                template_name_cell.alignment = Alignment(horizontal='center')
                
                # 合并标题行的单元格，从当前列偏移量到最后一列
                if columns:
                    ws.merge_cells(f'{chr(65 + current_col_offset)}1:{chr(65 + current_col_offset + len(columns) - 1)}1')
                
                # 写入列标题（在第二行）
                for col_idx, column in enumerate(columns):
                    cell = ws[f'{chr(65 + current_col_offset + col_idx)}2']
                    cell.value = column['name']
                    cell.font = Font(bold=True)
                    cell.alignment = Alignment(horizontal='center')
                
                # 获取台账记录
                records = self.get_ledger_records(template_id)
                
                # 如果提供了ledger_ids参数，则过滤记录
                if ledger_ids:
                    filtered_records = []
                    for record in records:
                        if str(record['id']) in map(str, ledger_ids):
                            filtered_records.append(record)
                    records = filtered_records
                
                # 写入记录数据（从第三行开始）
                for row_idx, record in enumerate(records):
                    for col_idx, column in enumerate(columns):
                        cell = ws[f'{chr(65 + current_col_offset + col_idx)}{row_idx + 3}']
                        # 获取记录中对应列的数据
                        cell.value = record['data'].get(column['name'], '')
                
                # 更新当前列偏移量，为下一个台账留出空列分隔
                if columns:
                    current_col_offset += len(columns) + 1  # 台账列数 + 1个空列
                else:
                    current_col_offset += 2  # 至少留出2个空列
            
            # 调整列宽以适应内容
            max_col_count = current_col_offset  # 总的列数
            
            for col_idx in range(max_col_count):
                max_width = 15  # 默认最小宽度
                
                # 检查所有台账中该列的内容宽度
                for template_id in ledgers:
                    template = self.get_ledger_template(template_id)
                    if not template:
                        continue
                    
                    if isinstance(template['columns'], str) and template['columns']:
                        columns = json.loads(template['columns'])
                    elif isinstance(template['columns'], list):
                        columns = template['columns']
                    else:
                        columns = []
                    
                    # 计算该台账在Sheet中的起始列偏移量
                    ledger_start_col = 0
                    for prev_template_id in ledgers[:ledgers.index(template_id)]:
                        prev_template = self.get_ledger_template(prev_template_id)
                        if not prev_template:
                            continue
                        
                        if isinstance(prev_template['columns'], str) and prev_template['columns']:
                            prev_columns = json.loads(prev_template['columns'])
                        elif isinstance(prev_template['columns'], list):
                            prev_columns = prev_template['columns']
                        else:
                            prev_columns = []
                        
                        if prev_columns:
                            ledger_start_col += len(prev_columns) + 1
                        else:
                            ledger_start_col += 2
                    
                    # 检查该台账的列是否包含当前列
                    if col_idx >= ledger_start_col and col_idx < ledger_start_col + len(columns):
                        # 计算在台账中的列索引
                        relative_col_idx = col_idx - ledger_start_col
                        column = columns[relative_col_idx]
                        
                        # 检查列标题的宽度
                        if len(column['name']) > max_width:
                            max_width = len(column['name'])
                        
                        # 检查所有记录中该列的宽度
                        records = self.get_ledger_records(template_id)
                        for record in records:
                            cell_value = str(record['data'].get(column['name'], ''))
                            if len(cell_value) > max_width:
                                max_width = len(cell_value)
                
                # 设置列宽，加上一些额外的空间
                ws.column_dimensions[chr(65 + col_idx)].width = max_width + 2
        
        # 将工作簿保存到内存缓冲区
        buffer = io.BytesIO()
        wb.save(buffer)
        buffer.seek(0)
        
        return buffer
    
    def check_item_exists(self, shelf, category, model):
        """检查物品是否存在"""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id FROM inventory WHERE shelf=? AND category=? AND model=?",
                (shelf, category, model)
            )
            return cursor.fetchone() is not None
        finally:
            conn.close()
    
    def add_item(self, shelf, category, model, quantity=0, description="", remark=""):
        """添加物品到库存 - 返回 (成功状态, 消息)"""
        print(f"添加物品: 货架={shelf}, 类别={category}, 型号={model}, 数量={quantity}, 备注={remark}")
        
        try:
            if not shelf or not category or not model:
                return False, "货架、类别和型号不能为空"
            
            current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            conn = self._get_connection()
            
            try:
                cursor = conn.cursor()
                
                # 检查是否已存在
                cursor.execute(
                    "SELECT id, quantity FROM inventory WHERE shelf=? AND category=? AND model=?",
                    (shelf, category, model)
                )
                existing = cursor.fetchone()
                
                if existing:
                    # 更新数量
                    new_quantity = existing[1] + quantity
                    cursor.execute(
                        "UPDATE inventory SET quantity=?, updated_time=? WHERE id=?",
                        (new_quantity, current_time, existing[0])
                    )
                else:
                    # 插入新记录
                    cursor.execute('''
                        INSERT INTO inventory 
                        (shelf, category, model, quantity, description, created_time, updated_time)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                    ''', (shelf, category, model, quantity, description, current_time, current_time))
                
                # 记录操作日志
                cursor.execute('''
                    INSERT INTO operation_logs (type, shelf, category, model, quantity, timestamp, remark)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', ("入库", shelf, category, model, quantity, current_time, remark))
                
                conn.commit()
                return True, f"成功添加 {quantity} 个 {model}"
                
            finally:
                conn.close()
                
        except Exception as e:
            print(f"添加物品时出错: {e}")
            return False, f"添加物品失败: {str(e)}"
    
    def remove_item(self, shelf, category, model, quantity=1, remark=""):
        """从库存移除物品 - 返回 (成功状态, 消息)"""
        print(f"移除物品: 货架={shelf}, 类别={category}, 型号={model}, 数量={quantity}, 备注={remark}")
        
        try:
            conn = self._get_connection()
            
            try:
                cursor = conn.cursor()
                
                # 检查物品是否存在及库存数量
                cursor.execute(
                    "SELECT id, quantity FROM inventory WHERE shelf=? AND category=? AND model=?",
                    (shelf, category, model)
                )
                existing = cursor.fetchone()
                
                if not existing:
                    return False, "物品不存在"
                
                current_qty = existing[1]
                if current_qty < quantity:
                    return False, f"库存不足，当前库存: {current_qty}"
                
                # 更新数量
                new_quantity = current_qty - quantity
                current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                
                cursor.execute(
                    "UPDATE inventory SET quantity=?, updated_time=? WHERE id=?",
                    (new_quantity, current_time, existing[0])
                )
                
                # 记录操作日志
                cursor.execute('''
                    INSERT INTO operation_logs (type, shelf, category, model, quantity, timestamp, remark)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', ("出库", shelf, category, model, quantity, current_time, remark))
                
                conn.commit()
                return True, f"成功出库 {quantity} 个 {model}"
                
            finally:
                conn.close()
                
        except Exception as e:
            print(f"移除物品时出错: {e}")
            return False, f"出库失败: {str(e)}"
    
    def get_inventory(self):
        """获取完整库存 - 保持与原来相同的字典结构"""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT shelf, category, model, quantity, description FROM inventory")
            rows = cursor.fetchall()
            
            # 构建与原来相同的嵌套字典结构
            inventory = {}
            for shelf, category, model, quantity, description in rows:
                if shelf not in inventory:
                    inventory[shelf] = {}
                if category not in inventory[shelf]:
                    inventory[shelf][category] = {}
                
                inventory[shelf][category][model] = {
                    "quantity": quantity,
                    "description": description or ""
                }
            
            return inventory
        finally:
            conn.close()
    
    def search_item(self, keyword):
        """搜索物品"""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT shelf, category, model, quantity, description 
                FROM inventory 
                WHERE shelf LIKE ? OR category LIKE ? OR model LIKE ? OR description LIKE ?
            ''', (f'%{keyword}%', f'%{keyword}%', f'%{keyword}%', f'%{keyword}%'))
            
            results = []
            for shelf, category, model, quantity, description in cursor.fetchall():
                results.append({
                    "shelf": shelf,
                    "category": category,
                    "model": model,
                    "quantity": quantity,
                    "description": description or ""
                })
            
            return results
        finally:
            conn.close()
    
    def get_statistics(self):
        """获取统计信息"""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            
            stats = {
                "total_shelves": 0,
                "total_categories": 0,
                "total_models": 0,
                "total_quantity": 0,
                "low_stock_items": 0,
                "empty_items": 0,
                "shelves": [],
                "categories": [],
                "models_by_category": {}
            }
            
            # 获取货架数量和列表
            cursor.execute("SELECT DISTINCT shelf FROM inventory ORDER BY shelf")
            shelves = cursor.fetchall()
            stats["total_shelves"] = len(shelves)
            stats["shelves"] = [shelf[0] for shelf in shelves]
            
            # 获取类别数量和列表
            cursor.execute("SELECT DISTINCT category FROM inventory ORDER BY category")
            categories = cursor.fetchall()
            stats["total_categories"] = len(categories)
            stats["categories"] = [category[0] for category in categories]
            
            # 获取型号数量和按类别分组的型号列表
            cursor.execute("SELECT DISTINCT category, model FROM inventory ORDER BY category, model")
            models = cursor.fetchall()
            stats["total_models"] = len(models)
            
            for category, model in models:
                if category not in stats["models_by_category"]:
                    stats["models_by_category"][category] = []
                stats["models_by_category"][category].append(model)
            
            # 获取总数量
            cursor.execute("SELECT SUM(quantity) FROM inventory")
            total_qty = cursor.fetchone()[0]
            stats["total_quantity"] = total_qty if total_qty else 0
            
            # 获取低库存物品数量（数量>0且<10）
            cursor.execute("SELECT COUNT(*) FROM inventory WHERE quantity > 0 AND quantity < 10")
            stats["low_stock_items"] = cursor.fetchone()[0]
            
            # 获取空库存物品数量（数量=0）
            cursor.execute("SELECT COUNT(*) FROM inventory WHERE quantity = 0")
            stats["empty_items"] = cursor.fetchone()[0]
            
            return stats
        except Exception as e:
            print(f"获取统计信息失败: {str(e)}")
            return {
                "total_shelves": 0,
                "total_categories": 0,
                "total_models": 0,
                "total_quantity": 0,
                "low_stock_items": 0,
                "empty_items": 0
            }
        finally:
            conn.close()


    
    # 管理员功能 - 只需要修改实现，接口保持不变
    def update_item(self, old_shelf, old_category, old_model, new_shelf, new_category, new_model, new_quantity, new_description):
        """管理员功能：更新物品信息（货架、类别、型号、数量和描述）"""
        try:
            conn = self._get_connection()
            
            try:
                cursor = conn.cursor()
                
                # 检查物品是否存在并获取当前数量
                cursor.execute(
                    "SELECT id, quantity FROM inventory WHERE shelf=? AND category=? AND model=?",
                    (old_shelf, old_category, old_model)
                )
                existing = cursor.fetchone()
                
                if not existing:
                    return False, "物品不存在"
                
                old_quantity = existing[1]
                current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                
                # 检查新的货架、类别和型号是否已经存在其他物品
                if (old_shelf != new_shelf or old_category != new_category or old_model != new_model):
                    cursor.execute(
                        "SELECT id FROM inventory WHERE shelf=? AND category=? AND model=? AND id != ?",
                        (new_shelf, new_category, new_model, existing[0])
                    )
                    existing_new = cursor.fetchone()
                    
                    if existing_new:
                        return False, "新的货架、类别和型号组合已存在其他物品"
                
                # 更新物品信息
                cursor.execute(
                    "UPDATE inventory SET shelf=?, category=?, model=?, quantity=?, description=?, updated_time=? WHERE id=?",
                    (new_shelf, new_category, new_model, new_quantity, new_description, current_time, existing[0])
                )
                
                # 记录操作日志
                quantity_diff = new_quantity - old_quantity
                cursor.execute('''
                    INSERT INTO operation_logs (type, shelf, category, model, quantity, timestamp)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', ("管理员修改", new_shelf, new_category, new_model, quantity_diff, current_time))
                
                conn.commit()
                
                message = f"物品已更新: 从 {old_shelf}-{old_category}-{old_model} 变为 {new_shelf}-{new_category}-{new_model}"
                if old_quantity != new_quantity:
                    message += f", 数量从 {old_quantity} 变为 {new_quantity}"
                if new_description:
                    message += f", 描述已更新"
                
                return True, message
            finally:
                conn.close()
        except Exception as e:
            print(f"更新物品失败: {str(e)}")
            return False, str(e)
    
    def update_item_quantity(self, shelf, category, model, new_quantity):
        """管理员功能：直接更新物品数量"""
        try:
            conn = self._get_connection()
            
            try:
                cursor = conn.cursor()
                
                # 检查物品是否存在并获取当前数量
                cursor.execute(
                    "SELECT id, quantity FROM inventory WHERE shelf=? AND category=? AND model=?",
                    (shelf, category, model)
                )
                existing = cursor.fetchone()
                
                if not existing:
                    return False, "物品不存在"
                
                old_quantity = existing[1]
                current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                
                # 更新数量
                cursor.execute(
                    "UPDATE inventory SET quantity=?, updated_time=? WHERE id=?",
                    (new_quantity, current_time, existing[0])
                )
                
                # 记录操作日志
                quantity_diff = new_quantity - old_quantity
                cursor.execute('''
                    INSERT INTO operation_logs (type, shelf, category, model, quantity, timestamp)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', ("管理员修改", shelf, category, model, quantity_diff, current_time))
                
                conn.commit()
                return True, f"成功更新 {model} 数量: {old_quantity} -> {new_quantity}"
                
            finally:
                conn.close()
                
        except Exception as e:
            return False, f"更新数量失败: {str(e)}"
    
    def delete_item(self, shelf, category, model):
        """管理员功能：删除物品"""
        try:
            conn = self._get_connection()
            
            try:
                cursor = conn.cursor()
                
                # 检查物品是否存在并获取数量
                cursor.execute(
                    "SELECT id, quantity FROM inventory WHERE shelf=? AND category=? AND model=?",
                    (shelf, category, model)
                )
                existing = cursor.fetchone()
                
                if not existing:
                    return False, "物品不存在"
                
                quantity = existing[1]
                current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                
                # 删除物品
                cursor.execute("DELETE FROM inventory WHERE id=?", (existing[0],))
                
                # 记录操作日志
                cursor.execute('''
                    INSERT INTO operation_logs (type, shelf, category, model, quantity, timestamp)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', ("管理员删除", shelf, category, model, -quantity, current_time))
                
                conn.commit()
                return True, f"成功删除物品: {model}"
                
            finally:
                conn.close()
                
        except Exception as e:
            return False, f"删除物品失败: {str(e)}"
    
    def clear_inventory(self):
        """管理员功能：清空所有库存"""
        try:
            conn = self._get_connection()
            
            try:
                cursor = conn.cursor()
                current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                
                # 获取清空前的统计信息
                stats_before = self.get_statistics()
                
                # 记录所有被删除的物品到日志
                cursor.execute("SELECT shelf, category, model, quantity FROM inventory")
                items = cursor.fetchall()
                
                for shelf, category, model, quantity in items:
                    cursor.execute('''
                        INSERT INTO operation_logs (type, shelf, category, model, quantity, timestamp)
                        VALUES (?, ?, ?, ?, ?, ?)
                    ''', ("管理员清空", shelf, category, model, -quantity, current_time))
                
                # 清空库存表
                cursor.execute("DELETE FROM inventory")
                
                conn.commit()
                return True, f"成功清空库存，共清除了 {stats_before['total_quantity']} 件物品"
                
            finally:
                conn.close()
                
        except Exception as e:
            return False, f"清空库存失败: {str(e)}"
    
    def update_item_info(self, old_shelf, old_category, old_model, 
                        new_shelf, new_category, new_model, new_description):
        """管理员功能：更新物品信息"""
        try:
            conn = self._get_connection()
            
            try:
                cursor = conn.cursor()
                current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                
                # 检查原物品是否存在
                cursor.execute(
                    "SELECT id, quantity FROM inventory WHERE shelf=? AND category=? AND model=?",
                    (old_shelf, old_category, old_model)
                )
                existing = cursor.fetchone()
                
                if not existing:
                    return False, "原物品不存在"
                
                if (old_shelf == new_shelf and old_category == new_category and old_model == new_model):
                    # 只更新描述信息
                    cursor.execute(
                        "UPDATE inventory SET description=?, updated_time=? WHERE id=?",
                        (new_description, current_time, existing[0])
                    )
                else:
                    # 检查新位置是否已存在物品
                    cursor.execute(
                        "SELECT id FROM inventory WHERE shelf=? AND category=? AND model=?",
                        (new_shelf, new_category, new_model)
                    )
                    if cursor.fetchone():
                        return False, "新位置已存在相同物品"
                    
                    # 更新物品信息
                    cursor.execute('''
                        UPDATE inventory 
                        SET shelf=?, category=?, model=?, description=?, updated_time=?
                        WHERE id=?
                    ''', (new_shelf, new_category, new_model, new_description, current_time, existing[0]))
                
                # 记录操作日志
                cursor.execute('''
                    INSERT INTO operation_logs (type, shelf, category, model, quantity, timestamp)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', ("管理员修改信息", new_shelf, new_category, new_model, 0, current_time))
                
                conn.commit()
                return True, f"成功更新物品信息: {old_model} -> {new_model}"
                
            finally:
                conn.close()
                
        except Exception as e:
            return False, f"更新物品信息失败: {str(e)}"
    
    # 新增方法：获取操作日志
    def get_operation_logs(self, page=1, page_size=50, operation_type=None, 
                          start_date=None, end_date=None, search_keyword=None):
        """获取操作日志，支持分页、筛选和搜索"""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            
            # 构建查询条件
            conditions = []
            params = []
            
            if operation_type:
                conditions.append("type = ?")
                params.append(operation_type)
            
            if start_date:
                conditions.append("timestamp >= ?")
                params.append(start_date)
            
            if end_date:
                conditions.append("timestamp <= ?")
                params.append(end_date + " 23:59:59")  # 包含结束日期的全天
            
            if search_keyword:
                search_keyword = search_keyword.lower()
                conditions.append("(LOWER(shelf) LIKE ? OR LOWER(category) LIKE ? OR LOWER(model) LIKE ?)")
                params.extend([f"%{search_keyword}%", f"%{search_keyword}%", f"%{search_keyword}%"])
            
            # 构建完整查询
            where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""
            
            # 计算总数
            count_query = f"SELECT COUNT(*) FROM operation_logs{where_clause}"
            cursor.execute(count_query, params)
            total_items = cursor.fetchone()[0]
            
            # 计算分页
            total_pages = (total_items + page_size - 1) // page_size
            offset = (page - 1) * page_size
            
            # 查询数据
            data_query = f'''SELECT type, shelf, category, model, quantity, timestamp, remark 
                          FROM operation_logs 
                          {where_clause}
                          ORDER BY timestamp DESC 
                          LIMIT ? OFFSET ?'''
            
            cursor.execute(data_query, params + [page_size, offset])
            
            logs = []
            for type_, shelf, category, model, quantity, timestamp, remark in cursor.fetchall():
                logs.append({
                    "type": type_,
                    "shelf": shelf,
                    "category": category,
                    "model": model,
                    "quantity": quantity,
                    "timestamp": timestamp,
                    "remark": remark
                })
            
            return {
                "data": logs,
                "pagination": {
                    "total_items": total_items,
                    "total_pages": total_pages,
                    "page": page,
                    "page_size": page_size
                }
            }
        finally:
            conn.close()
