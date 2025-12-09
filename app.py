
import os
import sys
import webbrowser
from flask import Flask, render_template, request, jsonify, send_file, Response
from flask_caching import Cache
from concurrent.futures import ThreadPoolExecutor
from waitress import serve
from datetime import datetime
import csv
import io
import threading

# 添加当前目录到系统路径
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

try:
    from inventory_manager import InventoryManager
    from qr_generator import QRGenerator
    from voice_helper import VoiceHelper
    from camera import Camera
except ImportError as e:
    print(f"导入模块错误: {e}")
    print("请确保以下文件存在:")
    print("  - inventory_manager.py")
    print("  - qr_generator.py")
    print("  - voice_helper.py")
    print("  - camera.py")
    sys.exit(1)

# 创建Flask应用
app = Flask(__name__)

# 配置缓存
app.config['CACHE_TYPE'] = 'simple'  # 使用简单的内存缓存
app.config['CACHE_DEFAULT_TIMEOUT'] = 300  # 缓存默认超时时间为5分钟
cache = Cache(app)

# 配置线程池用于异步处理
thread_pool = ThreadPoolExecutor(max_workers=10)  # 最多10个线程

def generate_qr_async(shelf, category, model, description):
    """异步生成二维码"""
    try:
        # 生成二维码
        filename, qr_image = qr_generator.generate_qr_code(shelf, category, model, description)
        
        # 将二维码图片编码为base64字符串
        import base64
        from io import BytesIO
        
        buffered = BytesIO()
        qr_image.save(buffered, format='PNG')
        img_str = base64.b64encode(buffered.getvalue()).decode()
        
        # 同时保存到文件系统（可选，用于备份）
        try:
            # 确保目录存在
            qr_dir = 'static/qr_codes'
            os.makedirs(qr_dir, exist_ok=True)
            
            # 构建正确的文件路径
            file_basename = os.path.basename(filename)
            qr_path = os.path.join(qr_dir, file_basename)
            
            # 保存二维码图片
            qr_image.save(qr_path)
        except Exception as file_error:
            print(f"异步保存二维码文件失败: {str(file_error)}")
            # 保存失败不影响功能，仍然可以通过base64显示
        
        return {
            'success': True,
            'qr_code': f'data:image/png;base64,{img_str}',
            'filename': filename
        }
    except Exception as e:
        print(f"异步生成二维码错误: {e}")
        return {'error': f'生成二维码失败: {str(e)}'}

# 全局变量
inventory_manager = None
qr_generator = None
voice_helper = None
camera = None

# 系统状态
system_status = {
    'initialized': False,
    'components': {
        'inventory_manager': {'status': 'pending', 'message': '等待初始化'},
        'qr_generator': {'status': 'pending', 'message': '等待初始化'},
        'voice_helper': {'status': 'pending', 'message': '等待初始化'},
        'camera': {'status': 'pending', 'message': '等待初始化'}
    }
}

def initialize_component(component_name, initializer):
    """初始化单个组件"""
    global system_status
    
    system_status['components'][component_name]['status'] = 'initializing'
    system_status['components'][component_name]['message'] = '正在初始化...'
    
    try:
        result = initializer()
        system_status['components'][component_name]['status'] = 'success'
        system_status['components'][component_name]['message'] = '初始化成功'
        return result
    except Exception as e:
        error_msg = f'初始化失败: {e}'
        system_status['components'][component_name]['status'] = 'error'
        system_status['components'][component_name]['message'] = error_msg
        return None

def initialize_app():
    """初始化应用组件"""
    global inventory_manager, qr_generator, voice_helper, camera, system_status
    
    # 初始化库存管理器
    inventory_manager = initialize_component('inventory_manager', lambda: InventoryManager())
    
    # 初始化二维码生成器
    qr_generator = initialize_component('qr_generator', lambda: QRGenerator())
    
    # 初始化语音助手
    voice_helper = initialize_component('voice_helper', lambda: VoiceHelper())
    
    # 延迟初始化摄像头，直到实际需要使用时再初始化
    camera = Camera()
    system_status['components']['camera']['status'] = 'initialized'
    system_status['components']['camera']['message'] = '摄像头已准备就绪（延迟初始化）'
    
    # 创建必要的目录
    os.makedirs('static/qr_codes', exist_ok=True)
    os.makedirs('static/uploads', exist_ok=True)
    
    # 标记初始化完成
    system_status['initialized'] = True



# 路由定义

@app.route('/')
def index():
    """首页 - 系统概览"""
    if not inventory_manager:
        return render_template('index.html', error="库存管理器未初始化")
    
    try:
        stats = inventory_manager.get_statistics()
        # 获取最近的10条操作记录
        logs_result = inventory_manager.get_operation_logs(page=1, page_size=10)
        recent_operations = logs_result.get('data', [])
        
        return render_template('index.html', 
                            stats=stats,
                            recent_operations=recent_operations)
    except Exception as e:
        return render_template('index.html', error=f"获取数据失败: {str(e)}")

@app.route('/scan')
def scan():
    """扫码管理页面"""
    return render_template('scan.html')

@app.route('/video_feed')
def video_feed():
    """摄像头视频流"""
    def generate():
        import time
        while True:
            try:
                frame = camera.get_frame()
                if frame is not None:
                    yield (b'--frame\r\n'
                           b'Content-Type: image/jpeg\r\n\r\n'
                           + frame + b'\r\n')
                else:
                    # 帧为空时，等待一段时间后重试
                    time.sleep(0.1)
            except Exception as e:
                print(f"视频流生成错误: {e}")
                # 发生错误时，等待一段时间后重试
                time.sleep(0.5)
    
    # 检查摄像头是否初始化
    if not camera:
        return "摄像头未初始化", 500
    
    return Response(generate(),
                    mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/api/scan_qr')
def api_scan_qr():
    """获取扫描到的二维码"""
    if camera:
        code = camera.get_last_scanned_code()
        if code:
            # 获取到扫描结果后清除缓存，避免重复扫描
            camera.last_scanned_code = None
            return jsonify({'success': True, 'data': code})
    
    return jsonify({'success': False, 'error': '未扫描到二维码'})

@app.route('/api/camera/start')
def api_camera_start():
    """启动摄像头"""
    if camera:
        if camera.start():
            return jsonify({'success': True})
        else:
            return jsonify({'success': False, 'error': '摄像头启动失败'})
    
    return jsonify({'success': False, 'error': '摄像头未初始化'})

@app.route('/api/camera/stop')
def api_camera_stop():
    """停止摄像头"""
    if camera:
        try:
            success = camera.stop()
            if success:
                return jsonify({'success': True})
            else:
                return jsonify({'success': False, 'error': '摄像头停止失败'})
        except Exception as e:
            return jsonify({'success': False, 'error': f'摄像头停止失败: {str(e)}'})
    
    return jsonify({'success': False, 'error': '摄像头未初始化'})

@app.route('/api/camera/set', methods=['POST'])
def api_camera_set():
    """设置摄像头参数"""
    if camera:
        data = request.json or request.form
        camera_id = data.get('camera_id', 0)
        resolution = data.get('resolution', '640x480')

        # 解析分辨率
        width, height = map(int, resolution.split('x'))

        # 设置摄像头参数
        if isinstance(camera_id, int):
            camera.set_camera_id(camera_id)
        else:
            # 如果camera_id不是整数，尝试将其转换为整数
            # 这是为了处理前端传递的deviceId字符串的情况
            try:
                camera_id_int = int(camera_id)
                camera.set_camera_id(camera_id_int)
            except ValueError:
                # 如果转换失败，使用默认的摄像头ID 0
                camera.set_camera_id(0)

        camera.set_resolution((width, height))

        return jsonify({'success': True})

    return jsonify({'success': False, 'error': '摄像头未初始化'})

@app.route('/inventory')
def inventory():
    """库存管理页面"""
    if not inventory_manager:
        return render_template('inventory.html', error="库存管理器未初始化")
    
    try:
        inventory_data = inventory_manager.get_inventory()
        return render_template('inventory.html', inventory=inventory_data)
    except Exception as e:
        return render_template('inventory.html', error=f"获取库存失败: {str(e)}")

@app.route('/register')
def register():
    """物品注册页面"""
    return render_template('register.html')

@app.route('/reports')
def reports():
    """报表统计页面"""
    if not inventory_manager:
        return render_template('reports.html', error="库存管理器未初始化")
    
    try:
        stats = inventory_manager.get_statistics()
        
        # 获取所有货架和类别用于筛选
        inventory = inventory_manager.get_inventory()
        shelves = list(inventory.keys()) if inventory else []
        categories = []
        for shelf_data in inventory.values():
            categories.extend(list(shelf_data.keys()))
        categories = list(set(categories))
        
        return render_template('reports.html',
                            stats=stats,
                            shelves=shelves,
                            categories=categories)
    except Exception as e:
        return render_template('reports.html', error=f"获取报表失败: {str(e)}")

@app.route('/help')
def help():
    """系统帮助页面"""
    return render_template('help.html')

@app.route('/admin')
def admin(): 
    """管理员页面"""
    return render_template('admin.html')



# 台账管理路由
@app.route('/export_templates')
def export_templates():
    """导出模板管理页面"""
    return render_template('export_templates.html')

@app.route('/export/templates/edit')
@app.route('/export/templates/edit/<int:template_id>')
def export_template_edit(template_id=None):
    """导出模板编辑页面"""
    template = None
    error = None
    
    if template_id:
        if not inventory_manager:
            error = "库存管理器未初始化"
        else:
            try:
                template = inventory_manager.get_export_template_by_id(template_id)
            except Exception as e:
                error = f"获取模板信息失败: {str(e)}"
    
    return render_template('export_template_edit.html', template=template, error=error)

@app.route('/ledger')
def ledger():
    """台账管理首页"""
    if not inventory_manager:
        return render_template('ledger.html', error="库存管理器未初始化")
    
    try:
        templates = inventory_manager.get_ledger_templates()
        return render_template('ledger.html', templates=templates)
    except Exception as e:
        return render_template('ledger.html', error=f"获取台账模板失败: {str(e)}")

@app.route('/ledger/new')
def ledger_new():
    """新建台账模板页面"""
    return render_template('ledger_edit.html')

@app.route('/ledger/edit/<int:template_id>')
def ledger_edit(template_id):
    """编辑台账模板页面"""
    if not inventory_manager:
        return render_template('ledger_edit.html', error="库存管理器未初始化")
    
    try:
        template = inventory_manager.get_ledger_template(template_id)
        if not template:
            return render_template('ledger_edit.html', error="台账模板不存在")
        
        return render_template('ledger_edit.html', template=template)
    except Exception as e:
        return render_template('ledger_edit.html', error=f"获取台账模板失败: {str(e)}")

@app.route('/ledger/open/<int:template_id>')
def ledger_open(template_id):
    """打开台账页面（可编辑表格）"""
    if not inventory_manager:
        return render_template('ledger_open.html', error="库存管理器未初始化")
    
    try:
        template = inventory_manager.get_ledger_template(template_id)
        if not template:
            return render_template('ledger_open.html', error="台账模板不存在")
        
        records = inventory_manager.get_ledger_records(template_id)
        columns = template['columns']
        return render_template('ledger_open.html', template=template, records=records, columns=columns)
    except Exception as e:
        return render_template('ledger_open.html', error=f"获取台账数据失败: {str(e)}")

@app.route('/ledger/view/<int:template_id>')
def ledger_view(template_id):
    """查看台账页面（只读表格）"""
    if not inventory_manager:
        return render_template('ledger_view.html', error="库存管理器未初始化")
    
    try:
        template = inventory_manager.get_ledger_template(template_id)
        if not template:
            return render_template('ledger_view.html', error="台账模板不存在")
        
        records = inventory_manager.get_ledger_records(template_id)
        columns = template['columns']
        return render_template('ledger_view.html', template=template, records=records, columns=columns)
    except Exception as e:
        return render_template('ledger_view.html', error=f"获取台账数据失败: {str(e)}")

@app.route('/api/ledger/templates', methods=['GET'])
def api_get_ledger_templates():
    """获取所有台账模板"""
    if not inventory_manager:
        return jsonify({'success': False, 'error': '库存管理器未初始化'})
    
    try:
        templates = inventory_manager.get_ledger_templates()
        return jsonify({'success': True, 'templates': templates})
    except Exception as e:
        print(f"获取台账模板列表时出错: {e}")
        return jsonify({'success': False, 'error': f"获取台账模板列表失败: {str(e)}"})

@app.route('/api/ledger/export/quick', methods=['POST'])
def api_ledger_export_quick():
    """快速导出台账到Excel文件，所有选中的台账放到一个Sheet中"""
    if not inventory_manager:
        return jsonify({'success': False, 'error': '库存管理器未初始化'})
    
    try:
        # 获取请求中的台账ID列表
        data = request.get_json() or {}
        ledger_ids = data.get('ledger_ids', [])
        
        # 验证台账ID列表
        if not isinstance(ledger_ids, list) or len(ledger_ids) == 0:
            return jsonify({'success': False, 'error': '请选择要导出的台账'})
        
        # 构造导出配置：所有台账放到一个Sheet中
        export_config = {
            'sheets': [
                {
                    'name': '台账汇总',
                    'ledgers': ledger_ids
                }
            ]
        }
        
        # 调用库存管理器的导出方法
        excel_buffer = inventory_manager.export_ledgers_to_excel(export_config)
        
        # 构造文件名
        filename = f"ledger_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        
        # 创建响应
        response = Response(
            excel_buffer.getvalue(),
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            headers={
                'Content-Disposition': f'attachment; filename={filename}'
            }
        )
        
        return response
    except Exception as e:
        print(f"快速导出台账到Excel时出错: {e}")
        return jsonify({'success': False, 'error': f"导出失败: {str(e)}"})

@app.route('/api/ledger/export/excel', methods=['POST'])
def api_ledger_export_excel():
    """导出指定台账模板到Excel文件"""
    if not inventory_manager:
        return jsonify({'success': False, 'error': '库存管理器未初始化'})
    
    try:
        # 获取请求中的导出配置
        data = request.get_json() or {}
        export_config = data.get('export_config', {})
        
        # 验证导出配置
        if not export_config or not isinstance(export_config.get('sheets'), list):
            return jsonify({'success': False, 'error': '导出配置无效'})
        
        # 确保所有sheet都至少包含一个台账
        invalid_sheets = []
        for i, sheet in enumerate(export_config['sheets']):
            if not isinstance(sheet.get('ledgers'), list) or len(sheet.get('ledgers')) == 0:
                invalid_sheets.append(i + 1)  # 显示的sheet序号是从1开始的
        
        if invalid_sheets:
            return jsonify({'success': False, 'error': f'请确保所有Sheet都至少包含一个台账。无效的Sheet: {invalid_sheets}'})
        
        # 调用库存管理器的导出方法
        excel_buffer = inventory_manager.export_ledgers_to_excel(export_config)
        
        # 构造文件名
        filename = f"ledger_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        
        # 创建响应
        response = Response(
            excel_buffer.getvalue(),
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            headers={
                'Content-Disposition': f'attachment; filename={filename}'
            }
        )
        
        return response
    except Exception as e:
        print(f"导出台账到Excel时出错: {e}")
        return jsonify({'success': False, 'error': f"导出失败: {str(e)}"})

# 导出模板管理API
@app.route('/api/export/templates', methods=['GET'])
def api_get_export_templates():
    """获取所有导出模板"""
    if not inventory_manager:
        return jsonify({'success': False, 'error': '库存管理器未初始化'})
    
    try:
        templates = inventory_manager.get_export_templates()
        return jsonify({'success': True, 'templates': templates})
    except Exception as e:
        print(f"获取导出模板列表时出错: {e}")
        return jsonify({'success': False, 'error': f"获取导出模板列表失败: {str(e)}"})

@app.route('/api/export/templates', methods=['POST'])
def api_add_export_template():
    """添加导出模板"""
    if not inventory_manager:
        return jsonify({'success': False, 'error': '库存管理器未初始化'})
    
    try:
        data = request.get_json() or {} 
        name = data.get('name')
        description = data.get('description', '')
        config = data.get('config', {"sheets": []})
        
        if not name:
            return jsonify({'success': False, 'error': '模板名称不能为空'})
        
        success, message = inventory_manager.add_export_template(name, description, config)
        if success:
            return jsonify({'success': True, 'message': message})
        else:
            return jsonify({'success': False, 'error': message})
    except Exception as e:
        print(f"添加导出模板时出错: {e}")
        return jsonify({'success': False, 'error': f"添加导出模板失败: {str(e)}"})

@app.route('/api/export/templates/<int:template_id>', methods=['GET'])
def api_get_export_template(template_id):
    """获取特定导出模板"""
    if not inventory_manager:
        return jsonify({'success': False, 'error': '库存管理器未初始化'})
    
    try:
        template = inventory_manager.get_export_template(template_id)
        if template:
            return jsonify({'success': True, 'template': template})
        else:
            return jsonify({'success': False, 'error': '导出模板不存在'})
    except Exception as e:
        print(f"获取导出模板时出错: {e}")
        return jsonify({'success': False, 'error': f"获取导出模板失败: {str(e)}"})

@app.route('/api/export/templates/<int:template_id>', methods=['PUT'])
def api_update_export_template(template_id):
    """更新导出模板"""
    if not inventory_manager:
        return jsonify({'success': False, 'error': '库存管理器未初始化'})
    
    try:
        data = request.get_json() or {} 
        name = data.get('name')
        description = data.get('description')
        config = data.get('config')
        
        success, message = inventory_manager.update_export_template(template_id, name, description, config)
        if success:
            return jsonify({'success': True, 'message': message})
        else:
            return jsonify({'success': False, 'error': message})
    except Exception as e:
        print(f"更新导出模板时出错: {e}")
        return jsonify({'success': False, 'error': f"更新导出模板失败: {str(e)}"})

@app.route('/api/export/templates/<int:template_id>', methods=['DELETE'])
def api_delete_export_template(template_id):
    """删除导出模板"""
    if not inventory_manager:
        return jsonify({'success': False, 'error': '库存管理器未初始化'})
    
    try:
        success, message = inventory_manager.delete_export_template(template_id)
        if success:
            return jsonify({'success': True, 'message': message})
        else:
            return jsonify({'success': False, 'error': message})
    except Exception as e:
        print(f"删除导出模板时出错: {e}")
        return jsonify({'success': False, 'error': f"删除导出模板失败: {str(e)}"})

@app.route('/api/export/with_template', methods=['POST'])
def api_export_with_template():
    """使用指定模板导出台账（直接使用模板中配置的台账信息）"""
    if not inventory_manager:
        return jsonify({'success': False, 'error': '库存管理器未初始化'})
    
    try:
        # 解析请求数据
        data = request.get_json()
        template_id = data.get('template_id')
        
        if not template_id:
            return jsonify({'success': False, 'error': '模板ID不能为空'})
        
        # 获取指定的导出模板
        template = inventory_manager.get_export_template(template_id)
        if not template:
            return jsonify({'success': False, 'error': '导出模板不存在'})
        
        # 使用模板中的配置进行导出（模板中已包含要导出的台账信息）
        export_config = template['config']
        
        # 调用库存管理器的导出方法
        excel_buffer = inventory_manager.export_ledgers_to_excel(export_config)
        
        # 构造文件名
        filename = f"{template['name']}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        
        # 转换为base64编码以便在前端下载
        import base64
        excel_base64 = base64.b64encode(excel_buffer.getvalue()).decode('utf-8')
        
        return jsonify({
            'success': True,
            'data': {
                'filename': filename,
                'excel_data': excel_base64
            }
        })
        
    except Exception as e:
        app.logger.error(f"导出台账失败: {str(e)}")
        return jsonify({'success': False, 'error': f'导出失败: {str(e)}'})

@app.route('/api/export/templates/<int:template_id>/export', methods=['POST'])
def api_export_using_template(template_id):
    """使用导出模板导出台账（从模板管理页面调用）"""
    if not inventory_manager:
        return jsonify({'success': False, 'error': '库存管理器未初始化'})
    
    try:
        # 获取指定的导出模板
        template = inventory_manager.get_export_template(template_id)
        if not template:
            return jsonify({'success': False, 'error': '导出模板不存在'})
        
        # 使用模板中的配置进行导出
        export_config = template['config']
        
        # 调用库存管理器的导出方法
        excel_buffer = inventory_manager.export_ledgers_to_excel(export_config)
        
        # 构造文件名
        filename = f"{template['name']}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        
        # 创建响应
        response = Response(
            excel_buffer.getvalue(),
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            headers={
                'Content-Disposition': f'attachment; filename={filename}'
            }
        )
        
        return response
    except Exception as e:
        print(f"使用模板导出台账时出错: {e}")
        return jsonify({'success': False, 'error': f"导出失败: {str(e)}"})

# API接口

@app.route('/api/stats')
@cache.cached(timeout=60)  # 缓存60秒
def api_stats():
    """获取统计信息"""
    if not inventory_manager:
        return jsonify({'error': '库存管理器未初始化'})
    
    try:
        stats = inventory_manager.get_statistics()
        return jsonify(stats)
    except Exception as e:
        return jsonify({'error': str(e)})

@app.route('/api/inventory/<mode>')
@cache.cached(timeout=300, query_string=True)  # 缓存5分钟，根据查询字符串缓存
def api_inventory_mode(mode):
    """获取库存数据（支持货架模式和类别模式）"""
    if not inventory_manager:
        return jsonify({'error': '库存管理器未初始化'})
    
    try:
        inventory = inventory_manager.get_inventory()
        
        if mode == 'shelf':
            # 货架模式，直接返回原始数据
            return jsonify(inventory)
        elif mode == 'category':
            # 类别模式，重新组织数据
            category_mode = {}
            for shelf, categories in inventory.items():
                for category, models in categories.items():
                    if category not in category_mode:
                        category_mode[category] = {}
                    if shelf not in category_mode[category]:
                        category_mode[category][shelf] = {}
                    category_mode[category][shelf].update(models)
            return jsonify(category_mode)
        else:
            return jsonify({'error': '不支持的模式'})
    except Exception as e:
        return jsonify({'error': str(e)})

@app.route('/api/inventory')
@cache.cached(timeout=300)  # 缓存5分钟
def api_inventory():
    """获取库存数据（默认货架模式）"""
    return api_inventory_mode('shelf')

@app.route('/api/inventory/flat')
@cache.cached(timeout=300)  # 缓存5分钟
def api_inventory_flat(): 
    """获取扁平化的库存数据"""
    if not inventory_manager:
        return jsonify({'error': '库存管理器未初始化'})
    
    try:
        inventory = inventory_manager.get_inventory()
        flat_list = []
        
        for shelf, shelf_data in inventory.items():
            for category, category_data in shelf_data.items():
                for model, item_data in category_data.items():
                    flat_list.append({
                        'shelf': shelf,
                        'category': category,
                        'model': model,
                        'quantity': item_data['quantity'],
                        'description': item_data.get('description', ''),
                        'created_time': item_data.get('created_time', '')
                    })
        
        return jsonify(flat_list)
    except Exception as e:
        return jsonify({'error': str(e)})

@app.route('/api/operation', methods=['POST'])
def api_operation():
    """执行操作（入库/出库）"""
    if not inventory_manager:
        return jsonify({'error': '库存管理器未初始化'})
    
    # 等待语音助手初始化完成
    import time
    max_wait_time = 5  # 最大等待时间（秒）
    wait_start_time = time.time()
    
    global voice_helper
    while voice_helper is None and (time.time() - wait_start_time) < max_wait_time:
        time.sleep(0.1)  # 等待0.1秒后再次检查
    
    if voice_helper is None:
        print("语音助手初始化超时，无法播放语音提示")
    
    try:
        data = request.json or request.form
        operation = data.get('operation', 'inbound')  # inbound 或 outbound
        shelf = data.get('shelf')
        category = data.get('category')
        model = data.get('model')
        quantity = int(data.get('quantity', 1))
        description = data.get('description', '')
        voice_enabled = True  # 总是开启语音提示
        
        # 获取客户端IP并判断是否为本地访问（仅127.0.0.1和::1视为本地）
        client_ip = request.remote_addr
        is_local = client_ip in ['127.0.0.1', '::1']
        
        # 非本地访问（包括192.168段）添加IP备注
        if not is_local:
            remark = f'IP: {client_ip}'
        else:
            remark = ''
        
        print(f"[操作] 客户端IP: {client_ip}, 本地访问: {is_local}, 备注: {remark}")
        
        if not all([shelf, category, model]):
            return jsonify({'error': '货架、类别、型号不能为空'})
        
        if operation == 'inbound':
            success, message = inventory_manager.add_item(shelf, category, model, quantity, description, remark)
        else:  # outbound
            success, message = inventory_manager.remove_item(shelf, category, model, quantity, remark)
        
        # 执行语音提示
        if voice_helper:
            print(f"执行语音提示: success={success}")
            
            if success:
                # 语音提示操作成功
                operation_type = "入库" if operation == "inbound" else "出库"
                print(f"朗读文本: {operation_type}操作成功")
                voice_helper.speak_text(f'{operation_type}操作成功')
            else:
                # 语音提示操作失败
                operation_type = "入库" if operation == "inbound" else "出库"
                print(f"朗读文本: {operation_type}操作失败")
                voice_helper.speak_text(f'{operation_type}操作失败')
        
        return jsonify({'success': success, 'message': message, 'operation': operation})
    except Exception as e:
        return jsonify({'error': str(e)})

@app.route('/api/generate_qr', methods=['POST'])
def api_generate_qr():
    """生成二维码（异步处理）"""
    if not qr_generator:
        return jsonify({'error': '二维码生成器未初始化'})
    
    try:
        data = request.json or request.form
        shelf = data.get('shelf')
        category = data.get('category')
        model = data.get('model')
        description = data.get('description', '')
        
        if not all([shelf, category, model]):
            return jsonify({'error': '货架、类别、型号不能为空'})
        
        # 提交异步任务到线程池
        future = thread_pool.submit(generate_qr_async, shelf, category, model, description)
        
        # 等待任务完成（设置超时时间为10秒）
        result = future.result(timeout=10)
        
        if 'error' in result:
            return jsonify(result)
        
        return jsonify(result)
        
    except Exception as e:
        print(f"处理二维码生成请求错误: {e}")
        return jsonify({'error': f'生成二维码失败: {str(e)}'})

@app.route('/api/search', methods=['POST'])
def api_search():
    """搜索库存"""
    if not inventory_manager:
        return jsonify({'error': '库存管理器未初始化'})
    
    try:
        data = request.json or request.form
        keyword = data.get('keyword', '')
        
        if not keyword:
            # 如果没有关键字，返回所有数据
            inventory = inventory_manager.get_inventory()
            results = []
            for shelf, shelf_data in inventory.items():
                for category, category_data in shelf_data.items():
                    for model, item_data in category_data.items():
                        results.append({
                            'shelf': shelf,
                            'category': category,
                            'model': model,
                            'quantity': item_data['quantity'],
                            'description': item_data.get('description', '')
                        })
            return jsonify({'results': results})
        
        results = inventory_manager.search_item(keyword)
        return jsonify({'results': results})
    except Exception as e:
        return jsonify({'error': str(e)})

@app.route('/api/admin/update_item', methods=['POST'])
def api_admin_update_item():
    """管理员更新物品信息（货架、类别、型号、数量和描述）"""
    if not inventory_manager:
        return jsonify({'error': '库存管理器未初始化'})
    
    try:
        data = request.json or request.form
        old_shelf = data.get('old_shelf')
        old_category = data.get('old_category')
        old_model = data.get('old_model')
        new_shelf = data.get('new_shelf')
        new_category = data.get('new_category')
        new_model = data.get('new_model')
        new_quantity = int(data.get('new_quantity', 0))
        new_description = data.get('new_description', '')
        
        if not all([old_shelf, old_category, old_model, new_shelf, new_category, new_model]):
            return jsonify({'error': '参数错误'})
        
        success, message = inventory_manager.update_item(old_shelf, old_category, old_model, new_shelf, new_category, new_model, new_quantity, new_description)
        return jsonify({'success': success, 'message': message})
    except Exception as e:
        return jsonify({'error': str(e)})

@app.route('/api/admin/update_quantity', methods=['POST'])
def api_admin_update_quantity():
    """管理员更新数量"""
    if not inventory_manager:
        return jsonify({'error': '库存管理器未初始化'})
    
    try:
        data = request.json or request.form
        shelf = data.get('shelf')
        category = data.get('category')
        model = data.get('model')
        new_quantity = int(data.get('quantity', 0))
        
        if not all([shelf, category, model]):
            return jsonify({'error': '参数错误'})
        
        success, message = inventory_manager.update_item_quantity(shelf, category, model, new_quantity)
        return jsonify({'success': success, 'message': message})
    except Exception as e:
        return jsonify({'error': str(e)})

@app.route('/api/admin/delete_item', methods=['POST'])
def api_admin_delete_item():
    """管理员删除物品"""
    if not inventory_manager:
        return jsonify({'error': '库存管理器未初始化'})
    
    try:
        data = request.json or request.form
        shelf = data.get('shelf')
        category = data.get('category')
        model = data.get('model')
        
        if not all([shelf, category, model]):
            return jsonify({'error': '参数错误'})
        
        success, message = inventory_manager.delete_item(shelf, category, model)
        return jsonify({'success': success, 'message': message})
    except Exception as e:
        return jsonify({'error': str(e)})

@app.route('/api/admin/clear_inventory', methods=['POST'])
def api_admin_clear_inventory():
    """管理员清空库存"""
    if not inventory_manager:
        return jsonify({'error': '库存管理器未初始化'})
    
    try:
        success, message = inventory_manager.clear_inventory()
        return jsonify({'success': success, 'message': message})
    except Exception as e:
        return jsonify({'error': str(e)})

@app.route('/api/logs')
def api_logs():
    """获取操作日志"""
    if not inventory_manager:
        return jsonify({'error': '库存管理器未初始化'})
    
    try:
        # 获取请求参数 - 移除数量限制，返回所有记录
        logs = inventory_manager.get_operation_logs(page=1, page_size=1000000)  # 大数值确保返回所有记录
        return jsonify(logs)
    except Exception as e:
        return jsonify({'error': str(e)})

@app.route('/api/export/csv')
def api_export_csv():
    """导出CSV文件"""
    if not inventory_manager:
        return "库存管理器未初始化", 500
    
    try:
        # 获取筛选参数
        shelf_filter = request.args.get('shelf', '').strip()
        category_filter = request.args.get('category', '').strip()
        model_filter = request.args.get('model', '').strip()
        
        inventory = inventory_manager.get_inventory()
        
        # 创建CSV输出
        output = io.StringIO()
        writer = csv.writer(output)
        
        # 写入标题行
        writer.writerow(['货架', '类别', '型号', '数量', '描述', '创建时间'])
        
        # 写入数据行
        for shelf, shelf_data in inventory.items():
            # 应用货架筛选
            if shelf_filter and shelf != shelf_filter:
                continue
                
            for category, category_data in shelf_data.items():
                # 应用类别筛选
                if category_filter and category != category_filter:
                    continue
                    
                for model, item_data in category_data.items():
                    # 应用型号筛选
                    if model_filter and model_filter.lower() not in model.lower():
                        continue
                    
                    writer.writerow([
                        shelf,
                        category,
                        model,
                        item_data['quantity'],
                        item_data.get('description', ''),
                        item_data.get('created_time', '')
                    ])
        
        # 构造文件名后缀（包含筛选条件）
        fileNameSuffix = ''
        if shelf_filter: fileNameSuffix += f'_{shelf_filter}'
        if category_filter: fileNameSuffix += f'_{category_filter}'
        if model_filter: fileNameSuffix += f'_{model_filter}'
        
        # 创建响应
        response = Response(
            output.getvalue(),
            mimetype='text/csv',
            headers={
                'Content-Disposition': f'attachment; filename=inventory_{datetime.now().strftime("%Y%m%d_%H%M%S")}{fileNameSuffix}.csv'
            }
        )
        
        return response
    except Exception as e:
        return f"导出失败: {str(e)}", 500

@app.route('/api/export/excel')
def api_export_excel():
    """导出Excel文件"""
    if not inventory_manager:
        return "库存管理器未初始化", 500
    
    try:
        # 检查是否安装了pandas
        try:
            import pandas as pd
        except ImportError:
            return "导出Excel功能需要pandas库支持。请安装: pip install pandas openpyxl", 500
        
        # 获取筛选参数
        shelf_filter = request.args.get('shelf', '').strip()
        category_filter = request.args.get('category', '').strip()
        model_filter = request.args.get('model', '').strip()
        
        inventory = inventory_manager.get_inventory()
        
        # 将数据转换为列表
        data = []
        for shelf, shelf_data in inventory.items():
            # 应用货架筛选
            if shelf_filter and shelf != shelf_filter:
                continue
                
            for category, category_data in shelf_data.items():
                # 应用类别筛选
                if category_filter and category != category_filter:
                    continue
                    
                for model, item_data in category_data.items():
                    # 应用型号筛选
                    if model_filter and model_filter.lower() not in model.lower():
                        continue
                    
                    data.append([
                        shelf,
                        category,
                        model,
                        item_data['quantity'],
                        item_data.get('description', ''),
                        item_data.get('created_time', '')
                    ])
        
        # 创建DataFrame
        df = pd.DataFrame(data, columns=["货架", "类别", "型号", "数量", "描述", "创建时间"])
        
        # 创建Excel输出
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, index=False, sheet_name='库存数据')
        
        output.seek(0)
        
        # 构造文件名后缀（包含筛选条件）
        fileNameSuffix = ''
        if shelf_filter: fileNameSuffix += f'_{shelf_filter}'
        if category_filter: fileNameSuffix += f'_{category_filter}'
        if model_filter: fileNameSuffix += f'_{model_filter}'
        
        # 创建响应
        response = Response(
            output.getvalue(),
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            headers={
                'Content-Disposition': f'attachment; filename=inventory_{datetime.now().strftime("%Y%m%d_%H%M%S")}{fileNameSuffix}.xlsx'
            }
        )
        
        return response
    except Exception as e:
        return f"导出失败: {str(e)}", 500

@app.route('/api/admin/login', methods=['POST'])
def api_admin_login():
    """管理员登录"""
    try:
        data = request.json or request.form
        password = data.get('password', '')
        
        # 简单密码验证
        if password == "admin123":  # 默认密码
            return jsonify({'success': True, 'message': '管理员模式已启用'})
        else:
            return jsonify({'success': False, 'message': '密码错误'})
    except Exception as e:
        return jsonify({'error': str(e)})

# 台账管理API接口
@app.route('/api/ledger/template', methods=['POST'])
def api_ledger_template_add():
    """添加台账模板"""
    if not inventory_manager:
        return jsonify({'error': '库存管理器未初始化'})
    
    try:
        data = request.get_json()
        name = data.get('name')
        description = data.get('description', '')
        columns = data.get('columns', [])
        
        if not name:
            return jsonify({'error': '台账模板名称不能为空'})
        
        success, message = inventory_manager.add_ledger_template(name, description, columns)
        if success:
            return jsonify({'success': True, 'message': message})
        else:
            return jsonify({'error': message})
    except Exception as e:
        return jsonify({'error': str(e)})

@app.route('/api/ledger/template/<int:template_id>', methods=['PUT'])
def api_ledger_template_update(template_id):
    """更新台账模板"""
    if not inventory_manager:
        return jsonify({'error': '库存管理器未初始化'})
    
    try:
        data = request.get_json()
        name = data.get('name')
        description = data.get('description')
        columns = data.get('columns')
        
        success, message = inventory_manager.update_ledger_template(template_id, name, description, columns)
        if success:
            return jsonify({'success': True, 'message': message})
        else:
            return jsonify({'error': message})
    except Exception as e:
        return jsonify({'error': str(e)})

@app.route('/api/ledger/template/<int:template_id>', methods=['DELETE'])
def api_ledger_template_delete(template_id):
    """删除台账模板"""
    if not inventory_manager:
        return jsonify({'error': '库存管理器未初始化'})
    
    try:
        success, message = inventory_manager.delete_ledger_template(template_id)
        if success:
            return jsonify({'success': True, 'message': message})
        else:
            return jsonify({'error': message})
    except Exception as e:
        return jsonify({'error': str(e)})

@app.route('/api/ledger/records/<int:template_id>', methods=['POST'])
def api_ledger_records_save(template_id):
    """批量保存台账记录"""
    if not inventory_manager:
        return jsonify({'error': '库存管理器未初始化'})
    
    try:
        data = request.get_json()
        records = data.get('records', [])
        
        success, message = inventory_manager.batch_update_ledger_records(template_id, records)
        if success:
            return jsonify({'success': True, 'message': message})
        else:
            return jsonify({'error': message})
    except Exception as e:
        return jsonify({'error': str(e)})

@app.route('/api/admin/refresh')
def api_admin_refresh(): 
    """刷新管理员界面的库存显示"""
    if not inventory_manager:
        return jsonify({'error': '库存管理器未初始化'})
    
    try:
        inventory = inventory_manager.get_inventory()
        return jsonify(inventory)
    except Exception as e:
        return jsonify({'error': str(e)})

# 启动应用
@app.route('/api/system/status')
def api_system_status():
    """获取系统状态"""
    return jsonify(system_status)

def run_app(host='0.0.0.0', port=5000):
    """启动Flask应用"""
    
    # 将初始化操作放到后台线程中
    initialize_thread = threading.Thread(target=initialize_app)
    initialize_thread.daemon = True
    initialize_thread.start()
    
    print("=" * 60)
    print("库存管理系统 - Web版")
    print("=" * 60)
    
    # 使用Waitress作为WSGI服务器
    print(f"访问地址: http://{host}:{port}/")
    print(f"扫码管理: http://{host}:{port}/scan")
    print(f"库存管理: http://{host}:{port}/inventory")
    print(f"物品注册: http://{host}:{port}/register")
    print(f"统计报表: http://{host}:{port}/reports")
    print(f"管理员: http://{host}:{port}/admin")
    print("=" * 60)
    print("建议部署到HTTPS服务器以使用手机摄像头扫码功能")
    print("\n按 Ctrl+C 停止服务")
    
    # 自动打开浏览器
    if host == '0.0.0.0':
        # 当监听所有接口时，自动打开localhost地址
        open_url = f"http://localhost:{port}/"
    else:
        open_url = f"http://{host}:{port}/"
    print(f"正在打开浏览器访问: {open_url}")
    webbrowser.open(open_url)
    
    # 使用Waitress作为WSGI服务器，提高并发处理能力
    from waitress import serve
    serve(app, host=host, port=port, threads=8)

if __name__ == '__main__':
    # 启动应用，启用HTTPS
    run_app()