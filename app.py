# -*- coding: utf-8 -*-
"""
================================================================================
检察院内部办公平台 - 主应用文件
================================================================================
这是整个应用的主入口文件，包含了所有的路由定义。

💡 如何运行：
    1. 确保已安装依赖：pip install flask
    2. 直接运行：python app.py
    3. 打开浏览器访问：http://localhost:5000

💡 登录信息：
    - 用户名: admin
    - 初始密码: 123456

作者：Matrix Agent
日期：2026-02-01
"""

import os
import ipaddress
import hashlib
from datetime import datetime, timedelta
from flask import Flask, render_template, request, redirect, url_for, session, make_response, send_file
from openpyxl import Workbook  # 用于Excel导出
from openpyxl.styles import Font, Alignment, Border, Side, PatternFill
from io import BytesIO
from models import init_db, get_db
from utils.helpers import (
    hash_password, verify_password, calculate_date_range,
    get_today_str, get_role_name, format_number, truncate_text, get_status_class
)
from utils.decorators import login_required, role_required, log_audit


# ==============================================================================
# Flask应用初始化
# ==============================================================================

app = Flask(__name__)

# 加载配置
# 这里直接硬编码配置，实际使用中可以从 config.py 导入
app.secret_key = os.environ.get(
    'SECRET_KEY',
    hashlib.sha256('检察院内部办公平台'.encode()).hexdigest()
)
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(hours=8)

# 数据库文件路径
DATABASE = os.path.join(os.path.dirname(__file__), 'office.db')

# 允许访问的内网IP段
INTERNAL_NETWORKS = ['192.168.0.0/16', '10.0.0.0/8', '172.16.0.0/12']


# ==============================================================================
# 全局模板变量（上下文处理器）
# ==============================================================================

@app.context_processor
def inject_now():
    """
    全局模板变量注入

    功能：
        将当前时间 `now` 注入到所有模板中

    说明：
        这样每个页面都可以直接使用 {{ now.strftime('%Y-%m-%d %H:%M:%S') }}
        不需要在每个路由函数中单独传递
    """
    return dict(now=datetime.now())


# ==============================================================================
# 安全中间件
# ==============================================================================

@app.before_request
def security_checks():
    """
    安全检查中间件

    功能：
        1. 跳过静态文件和登录页面
        2. 检查访问IP是否为内网IP

    说明：
        这个函数会在每个请求之前自动执行
    """
    # 跳过静态资源和登录页面
    if request.endpoint in ['login', 'logout', 'static']:
        return

    # 检查是否为内网访问
    client_ip = request.remote_addr
    is_internal = False

    try:
        ip_obj = ipaddress.ip_address(client_ip)
        for network in INTERNAL_NETWORKS:
            if ip_obj in ipaddress.ip_network(network):
                is_internal = True
                break
    except:
        is_internal = False

    # 允许本地访问
    if not is_internal and client_ip not in ['127.0.0.1', 'localhost', '::1']:
        return render_template('error/access_denied.html', ip=client_ip), 403


# ==============================================================================
# 错误处理
# ==============================================================================

@app.errorhandler(404)
def page_not_found(e):
    """404错误页面"""
    return render_template('error/404.html'), 404


@app.errorhandler(500)
def internal_server_error(e):
    """500错误页面"""
    return render_template('error/500.html'), 500


# ==============================================================================
# 基础路由
# ==============================================================================

@app.route('/')
def index():
    """
    首页

    功能：
        根据用户角色跳转到不同的默认页面

    跳转规则：
        - 检察长 -> 汇报状态页面
        - 系统管理员 -> 用户管理页面
        - 其他用户 -> 工作日志列表页面
    """
    if 'user_id' not in session:
        return redirect(url_for('login'))

    role = session.get('role')
    if role == 1:  # 检察长
        return redirect(url_for('report_status'))
    elif role == 5:  # 管理员
        return redirect(url_for('admin_users'))
    else:
        return redirect(url_for('work_log_list'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    """
    登录页面

    GET: 显示登录表单
    POST: 验证登录信息
    """
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        conn = get_db()
        cursor = conn.cursor()

        # 查找用户
        cursor.execute("SELECT * FROM users WHERE username=?", (username,))
        user = cursor.fetchone()

        if user and verify_password(user['password'], password):
            # 登录成功，更新最后登录时间
            cursor.execute(
                "UPDATE users SET last_login=CURRENT_TIMESTAMP WHERE id=?",
                (user['id'],)
            )
            conn.commit()

            # 保存会话信息
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['real_name'] = user['real_name']
            session['role'] = user['role']
            session['department'] = user['department']

            # 分管领导获取管理的部门列表
            if user['role'] == 2:
                cursor.execute(
                    "SELECT department_id FROM leader_departments WHERE leader_id=?",
                    (user['id'],)
                )
                managed_depts = [row['department_id'] for row in cursor.fetchall()]
                session['managed_departments'] = managed_depts

            # 检察长自动设置状态
            if user['role'] == 1:
                now = datetime.now()
                is_work_hour = 9 <= now.hour < 18 and now.weekday() < 5
                status = '繁忙' if is_work_hour else '下班'
                cursor.execute('''
                    INSERT OR REPLACE INTO report_status
                    (user_id, status, last_update) VALUES (?, ?, ?)
                ''', (user['id'], status, now.strftime('%Y-%m-%d %H:%M:%S')))
                conn.commit()

            conn.close()

            # 记录登录日志
            log_audit(user['id'], '登录系统')

            return redirect(url_for('index'))
        else:
            conn.close()
            log_audit(0, '登录失败', details=f"用户名: {username}")
            return render_template('login.html', error='用户名或密码错误！')

    return render_template('login.html')


@app.route('/logout')
def logout():
    """退出登录"""
    if 'user_id' in session:
        log_audit(session['user_id'], '退出系统')
    session.clear()
    return redirect(url_for('login'))


# ==============================================================================
# 工作日志路由
# ==============================================================================

@app.route('/work/logs')
@login_required
def work_log_list():
    """
    工作日志列表页面

    功能：
        根据用户角色显示不同范围的日志列表
        分管领导可以按所分管部门筛选查看
    """
    user_id = session['user_id']
    role = session.get('role')
    department = session.get('department')
    managed_depts = session.get('managed_departments', [])

    # 获取部门筛选参数（仅分管领导使用）
    dept_filter = request.args.get('dept', '')

    conn = get_db()
    cursor = conn.cursor()

    # 获取所分管的部门列表（用于下拉框）
    if role == 2 and managed_depts:
        placeholders = ','.join(['?'] * len(managed_depts))
        cursor.execute(f'''
            SELECT id, name FROM departments WHERE id IN ({placeholders}) ORDER BY name
        ''', managed_depts)
        managed_depts_list = cursor.fetchall()
    else:
        managed_depts_list = []

    # 根据角色构建查询
    if role in [1, 5]:  # 检察长和管理员
        query = '''
            SELECT wl.*, u.real_name, d.name as dept_name
            FROM work_logs wl
            JOIN users u ON wl.user_id = u.id
            LEFT JOIN departments d ON u.department = d.id
            ORDER BY wl.log_date DESC, wl.created_at DESC
            LIMIT 200
        '''
        cursor.execute(query)
    elif role == 2:  # 分管领导
        if managed_depts:
            # 如果选择了特定部门，只查看该部门的日志
            if dept_filter and int(dept_filter) in managed_depts:
                query = '''
                    SELECT wl.*, u.real_name, d.name as dept_name
                    FROM work_logs wl
                    JOIN users u ON wl.user_id = u.id
                    JOIN departments d ON u.department = d.id
                    WHERE u.department = ?
                    ORDER BY wl.log_date DESC, wl.created_at DESC
                    LIMIT 200
                '''
                cursor.execute(query, (dept_filter,))
            else:
                # 查看所有分管部门的日志
                placeholders = ','.join(['?'] * len(managed_depts))
                query = f'''
                    SELECT wl.*, u.real_name, d.name as dept_name
                    FROM work_logs wl
                    JOIN users u ON wl.user_id = u.id
                    JOIN departments d ON u.department = d.id
                    WHERE u.department IN ({placeholders})
                    ORDER BY wl.log_date DESC, wl.created_at DESC
                    LIMIT 200
                '''
                cursor.execute(query, managed_depts)
        else:
            cursor.execute("SELECT 1 FROM work_logs WHERE 1=0")
    elif role == 3:  # 部门负责人
        query = '''
            SELECT wl.*, u.real_name, d.name as dept_name
            FROM work_logs wl
            JOIN users u ON wl.user_id = u.id
            JOIN departments d ON u.department = d.id
            WHERE u.department = ?
            ORDER BY wl.log_date DESC, wl.created_at DESC
            LIMIT 200
        '''
        cursor.execute(query, (department,))
    else:  # 普通干警
        query = '''
            SELECT wl.*, u.real_name, d.name as dept_name
            FROM work_logs wl
            JOIN users u ON wl.user_id = u.id
            LEFT JOIN departments d ON u.department = d.id
            WHERE wl.user_id = ?
            ORDER BY wl.log_date DESC, wl.created_at DESC
            LIMIT 200
        '''
        cursor.execute(query, (user_id,))

    logs = cursor.fetchall()

    # 获取当前用户部门名称
    dept_name = ""
    if department:
        cursor.execute("SELECT name FROM departments WHERE id=?", (department,))
        dept_row = cursor.fetchone()
        dept_name = dept_row['name'] if dept_row else ""

    conn.close()

    # 渲染模板
    return render_template(
        'work_log/list.html',
        logs=logs,
        dept_name=dept_name,
        user_role_name=get_role_name(role),
        managed_depts_list=managed_depts_list,
        dept_filter=dept_filter,
        now=datetime.now()
    )


@app.route('/work/logs/export')
@login_required
def export_work_logs():
    """
    导出工作日志到Excel文件

    功能：
        根据用户角色导出相应范围的日志
        支持按时间段筛选（日/周/月/季度/半年/年）

    参数：
        - period: 时间段类型（day/week/month/quarter/half_year/year）
        - start_date: 开始日期（YYYY-MM-DD格式）
        - end_date: 结束日期（YYYY-MM-DD格式）
    """
    user_id = session['user_id']
    role = session.get('role')
    department = session.get('department')
    managed_depts = session.get('managed_departments', [])

    # 获取筛选参数
    period = request.args.get('period', 'all')
    start_date = request.args.get('start_date', '')
    end_date = request.args.get('end_date', '')

    # 根据时间段计算日期范围
    today = datetime.now().date()
    if period == 'day':
        start_date = today
        end_date = today
    elif period == 'week':
        # 本周（周一到周日）
        start_date = today - timedelta(days=today.weekday())
        end_date = start_date + timedelta(days=6)
    elif period == 'month':
        # 本月
        start_date = today.replace(day=1)
        if today.month == 12:
            end_date = today.replace(year=today.year + 1, month=1, day=1) - timedelta(days=1)
        else:
            end_date = today.replace(month=today.month + 1, day=1) - timedelta(days=1)
    elif period == 'quarter':
        # 本季度
        quarter = (today.month - 1) // 3
        start_date = today.replace(month=quarter * 3 + 1, day=1)
        if quarter == 3:
            end_date = today.replace(year=today.year + 1, month=1, day=1) - timedelta(days=1)
        else:
            end_date = today.replace(month=quarter * 3 + 4, day=1) - timedelta(days=1)
    elif period == 'half_year':
        # 本半年
        if today.month <= 6:
            start_date = today.replace(month=1, day=1)
            end_date = today.replace(month=6, day=30)
        else:
            start_date = today.replace(month=7, day=1)
            end_date = today.replace(month=12, day=31)
    elif period == 'year':
        # 本年
        start_date = today.replace(month=1, day=1)
        end_date = today.replace(month=12, day=31)
    else:
        # 自定义或全部
        if not start_date:
            start_date = today - timedelta(days=365)  # 默认最近一年
        else:
            start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
        if not end_date:
            end_date = today
        else:
            end_date = datetime.strptime(end_date, '%Y-%m-%d').date()

    # 转换为字符串用于SQL查询
    start_str = start_date.strftime('%Y-%m-%d')
    end_str = end_date.strftime('%Y-%m-%d')

    conn = get_db()
    cursor = conn.cursor()

    # 根据角色构建查询（与列表页保持一致）
    if role in [1, 5]:  # 检察长和管理员
        query = '''
            SELECT wl.*, u.real_name, d.name as dept_name
            FROM work_logs wl
            JOIN users u ON wl.user_id = u.id
            LEFT JOIN departments d ON u.department = d.id
            WHERE wl.log_date BETWEEN ? AND ?
            ORDER BY wl.log_date DESC, wl.created_at DESC
        '''
        cursor.execute(query, (start_str, end_str))
    elif role == 2:  # 分管领导
        if managed_depts:
            placeholders = ','.join(['?'] * len(managed_depts))
            params = managed_depts + [start_str, end_str]
            query = f'''
                SELECT wl.*, u.real_name, d.name as dept_name
                FROM work_logs wl
                JOIN users u ON wl.user_id = u.id
                JOIN departments d ON u.department = d.id
                WHERE u.department IN ({placeholders})
                AND u.role = 3
                AND wl.log_type IN ('阶段计划', '阶段总结')
                AND wl.log_date BETWEEN ? AND ?
                ORDER BY wl.log_date DESC, wl.created_at DESC
            '''
            cursor.execute(query, params)
        else:
            logs = []
    elif role == 3:  # 部门负责人
        query = '''
            SELECT wl.*, u.real_name, d.name as dept_name
            FROM work_logs wl
            JOIN users u ON wl.user_id = u.id
            JOIN departments d ON u.department = d.id
            WHERE u.department = ?
            AND wl.log_date BETWEEN ? AND ?
            ORDER BY wl.log_date DESC, wl.created_at DESC
        '''
        cursor.execute(query, (department, start_str, end_str))
    else:  # 普通干警
        query = '''
            SELECT wl.*, u.real_name, d.name as dept_name
            FROM work_logs wl
            JOIN users u ON wl.user_id = u.id
            LEFT JOIN departments d ON u.department = d.id
            WHERE wl.user_id = ?
            AND wl.log_date BETWEEN ? AND ?
            ORDER BY wl.log_date DESC, wl.created_at DESC
        '''
        cursor.execute(query, (user_id, start_str, end_str))

    logs = cursor.fetchall()
    conn.close()

    # 创建Excel工作簿
    wb = Workbook()
    ws = wb.active
    ws.title = "工作日志"

    # 设置标题行
    headers = ['序号', '日期', '姓名', '部门', '日志类型', '业务类别', '工作内容', '数据值', '创建时间']
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = Font(bold=True, size=11)
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
        cell.font = Font(bold=True, size=11, color="FFFFFF")

    # 填充数据行
    for row_idx, log in enumerate(logs, 2):
        ws.cell(row=row_idx, column=1, value=row_idx - 1)  # 序号
        ws.cell(row=row_idx, column=2, value=str(log['log_date']))  # 日期
        ws.cell(row=row_idx, column=3, value=log['real_name'])  # 姓名
        ws.cell(row=row_idx, column=4, value=log['dept_name'] or '')  # 部门
        ws.cell(row=row_idx, column=5, value=log['log_type'])  # 日志类型
        ws.cell(row=row_idx, column=6, value=log['category'])  # 业务类别
        ws.cell(row=row_idx, column=7, value=log['content'])  # 工作内容
        ws.cell(row=row_idx, column=8, value=log['data_value'] if log['data_value'] else '')  # 数据值
        ws.cell(row=row_idx, column=9, value=str(log['created_at']))  # 创建时间

        # 设置行高和列宽
        ws.row_dimensions[row_idx].height = 30
        ws.column_dimensions['A'].width = 8
        ws.column_dimensions['B'].width = 12
        ws.column_dimensions['C'].width = 12
        ws.column_dimensions['D'].width = 15
        ws.column_dimensions['E'].width = 12
        ws.column_dimensions['F'].width = 15
        ws.column_dimensions['G'].width = 50
        ws.column_dimensions['H'].width = 12
        ws.column_dimensions['I'].width = 20

    # 添加统计信息
    stats_row = len(logs) + 3
    ws.cell(row=stats_row, column=1, value="导出统计：")
    ws.cell(row=stats_row, column=1).font = Font(bold=True)
    ws.cell(row=stats_row + 1, column=1, value=f"总条数：{len(logs)}")
    ws.cell(row=stats_row + 2, column=1, value=f"导出时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    ws.cell(row=stats_row + 3, column=1, value=f"时间段：{start_str} 至 {end_str}")

    # 生成文件名
    filename = f"工作日志_{start_str}_{end_str}.xlsx"

    # 保存到内存并发送
    output = BytesIO()
    wb.save(output)
    output.seek(0)

    response = make_response(send_file(
        output,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name=filename
    ))
    return response


@app.route('/work/stats')
@app.route('/work/stats/category')
@login_required
def work_stats():
    """
    数据累加统计页面

    功能：
        按业务类别自动累加数据值
        支持按时间段筛选（日/周/月/季度/半年/年）

    说明：
        相同业务类别的日志中，如果填写了数据值，会自动累加计算
        例如：业务类别"审查案件"，多条日志分别为5、3、2，则显示累加值10
    """
    user_id = session['user_id']
    role = session.get('role')
    department = session.get('department')
    managed_depts = session.get('managed_departments', [])

    # 获取筛选参数
    period = request.args.get('period', 'month')

    # 根据时间段计算日期范围
    today = datetime.now().date()
    if period == 'day':
        start_date = today
        end_date = today
    elif period == 'week':
        start_date = today - timedelta(days=today.weekday())
        end_date = start_date + timedelta(days=6)
    elif period == 'month':
        start_date = today.replace(day=1)
        if today.month == 12:
            end_date = today.replace(year=today.year + 1, month=1, day=1) - timedelta(days=1)
        else:
            end_date = today.replace(month=today.month + 1, day=1) - timedelta(days=1)
    elif period == 'quarter':
        quarter = (today.month - 1) // 3
        start_date = today.replace(month=quarter * 3 + 1, day=1)
        if quarter == 3:
            end_date = today.replace(year=today.year + 1, month=1, day=1) - timedelta(days=1)
        else:
            end_date = today.replace(month=quarter * 3 + 4, day=1) - timedelta(days=1)
    elif period == 'half_year':
        if today.month <= 6:
            start_date = today.replace(month=1, day=1)
            end_date = today.replace(month=6, day=30)
        else:
            start_date = today.replace(month=7, day=1)
            end_date = today.replace(month=12, day=31)
    elif period == 'year':
        start_date = today.replace(month=1, day=1)
        end_date = today.replace(month=12, day=31)
    else:
        start_date = today - timedelta(days=30)
        end_date = today

    start_str = start_date.strftime('%Y-%m-%d')
    end_str = end_date.strftime('%Y-%m-%d')

    conn = get_db()
    cursor = conn.cursor()

    # 根据角色构建查询（只查询有数据值的日志，按业务类别分组累加）
    if role in [1, 5]:  # 检察长和管理员
        query = '''
            SELECT
                category,
                COUNT(*) as log_count,
                COALESCE(SUM(CAST(data_value AS FLOAT)), 0) as total_value,
                MAX(log_date) as last_date
            FROM work_logs
            WHERE data_value IS NOT NULL
            AND data_value > 0
            AND log_date BETWEEN ? AND ?
            GROUP BY category
            HAVING COUNT(*) > 0
            ORDER BY total_value DESC, category ASC
        '''
        cursor.execute(query, (start_str, end_str))
    elif role == 2:  # 分管领导
        if managed_depts:
            placeholders = ','.join(['?'] * len(managed_depts))
            params = managed_depts + [start_str, end_str]
            query = f'''
                SELECT
                    wl.category,
                    COUNT(*) as log_count,
                    COALESCE(SUM(CAST(wl.data_value AS FLOAT)), 0) as total_value,
                    MAX(wl.log_date) as last_date
                FROM work_logs wl
                JOIN users u ON wl.user_id = u.id
                WHERE wl.data_value IS NOT NULL
                AND wl.data_value > 0
                AND u.department IN ({placeholders})
                AND u.role = 3
                AND wl.log_type IN ('阶段计划', '阶段总结')
                AND wl.log_date BETWEEN ? AND ?
                GROUP BY wl.category
                HAVING COUNT(*) > 0
                ORDER BY total_value DESC, wl.category ASC
            '''
            cursor.execute(query, params)
        else:
            stats = []
    elif role == 3:  # 部门负责人
        query = '''
            SELECT
                wl.category,
                COUNT(*) as log_count,
                COALESCE(SUM(CAST(wl.data_value AS FLOAT)), 0) as total_value,
                MAX(wl.log_date) as last_date
            FROM work_logs wl
            JOIN users u ON wl.user_id = u.id
            WHERE wl.data_value IS NOT NULL
            AND wl.data_value > 0
            AND u.department = ?
            AND wl.log_date BETWEEN ? AND ?
            GROUP BY wl.category
            HAVING COUNT(*) > 0
            ORDER BY total_value DESC, wl.category ASC
        '''
        cursor.execute(query, (department, start_str, end_str))
    else:  # 普通干警
        query = '''
            SELECT
                category,
                COUNT(*) as log_count,
                COALESCE(SUM(CAST(data_value AS FLOAT)), 0) as total_value,
                MAX(log_date) as last_date
            FROM work_logs
            WHERE data_value IS NOT NULL
            AND data_value > 0
            AND user_id = ?
            AND log_date BETWEEN ? AND ?
            GROUP BY category
            HAVING COUNT(*) > 0
            ORDER BY total_value DESC, category ASC
        '''
        cursor.execute(query, (user_id, start_str, end_str))

    stats = cursor.fetchall()
    conn.close()

    # 计算总计
    total_count = sum(stat['log_count'] for stat in stats)
    total_value = sum(stat['total_value'] for stat in stats)

    # 渲染模板
    return render_template(
        'work_log/stats.html',
        stats=stats,
        period=period,
        start_date=start_str,
        end_date=end_str,
        total_count=total_count,
        total_value=total_value,
        user_role_name=get_role_name(role),
        now=datetime.now()
    )


@app.route('/work/logs/advanced')
@login_required
def work_logs_advanced():
    """
    高级查询页面

    功能：
        支持多维度筛选查询工作日志
        - 时间范围筛选
        - 业务类别筛选
        - 填报人筛选（根据角色权限）
        - 部门筛选（分管领导及以上）

    GET: 显示查询表单
    """
    user_id = session['user_id']
    role = session.get('role')
    department = session.get('department')
    managed_depts = session.get('managed_departments', [])

    conn = get_db()
    cursor = conn.cursor()

    # 获取筛选参数
    period = request.args.get('period', 'month')
    category_filter = request.args.get('category', '')
    user_filter = request.args.get('user_id', '')
    dept_filter = request.args.get('department', '')

    # 根据时间段计算日期范围
    today = datetime.now().date()
    if period == 'day':
        start_date = today
        end_date = today
    elif period == 'week':
        start_date = today - timedelta(days=today.weekday())
        end_date = start_date + timedelta(days=6)
    elif period == 'month':
        start_date = today.replace(day=1)
        if today.month == 12:
            end_date = today.replace(year=today.year + 1, month=1, day=1) - timedelta(days=1)
        else:
            end_date = today.replace(month=today.month + 1, day=1) - timedelta(days=1)
    elif period == 'quarter':
        quarter = (today.month - 1) // 3
        start_date = today.replace(month=quarter * 3 + 1, day=1)
        if quarter == 3:
            end_date = today.replace(year=today.year + 1, month=1, day=1) - timedelta(days=1)
        else:
            end_date = today.replace(month=quarter * 3 + 4, day=1) - timedelta(days=1)
    elif period == 'half_year':
        if today.month <= 6:
            start_date = today.replace(month=1, day=1)
            end_date = today.replace(month=6, day=30)
        else:
            start_date = today.replace(month=7, day=1)
            end_date = today.replace(month=12, day=31)
    elif period == 'year':
        start_date = today.replace(month=1, day=1)
        end_date = today.replace(month=12, day=31)
    else:  # custom
        start_date_str = request.args.get('start_date', '')
        end_date_str = request.args.get('end_date', '')
        if start_date_str and end_date_str:
            start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
            end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
        else:
            start_date = today - timedelta(days=30)
            end_date = today
    # 自定义日期范围参数
    custom_start = request.args.get('start_date', '')
    custom_end = request.args.get('end_date', '')

    start_str = start_date.strftime('%Y-%m-%d')
    end_str = end_date.strftime('%Y-%m-%d')

    # 构建查询条件
    where_conditions = ["wl.log_date BETWEEN ? AND ?"]
    query_params = [start_str, end_str]

    # 角色权限筛选（基础条件）
    if role in [1, 5]:  # 检察长和管理员
        if dept_filter:
            where_conditions.append("u.department = ?")
            query_params.append(dept_filter)
    elif role == 2:  # 分管领导
        if managed_depts:
            placeholders = ','.join(['?'] * len(managed_depts))
            where_conditions.append(f"u.department IN ({placeholders})")
            query_params.extend(managed_depts)
            if dept_filter and int(dept_filter) in managed_depts:
                # 替换为具体部门
                where_conditions[-1] = "u.department = ?"
                query_params = query_params[:-len(managed_depts)] + [dept_filter]
            where_conditions.append("u.role = 3")
            where_conditions.append("wl.log_type IN ('阶段计划', '阶段总结')")
    elif role == 3:  # 部门负责人
        where_conditions.append("u.department = ?")
        query_params.append(department)
    else:  # 普通干警
        where_conditions.append("wl.user_id = ?")
        query_params.append(user_id)

    # 用户筛选
    if user_filter:
        where_conditions.append("wl.user_id = ?")
        query_params.append(user_filter)

    # 业务类别筛选
    if category_filter:
        where_conditions.append("wl.category = ?")
        query_params.append(category_filter)

    # 执行查询
    where_clause = ' AND '.join(where_conditions)
    query = f'''
        SELECT wl.*, u.real_name, d.name as dept_name
        FROM work_logs wl
        JOIN users u ON wl.user_id = u.id
        LEFT JOIN departments d ON u.department = d.id
        WHERE {where_clause}
        ORDER BY wl.log_date DESC, wl.created_at DESC
        LIMIT 200
    '''
    cursor.execute(query, query_params)
    logs = cursor.fetchall()

    # 获取可选的业务类别（根据权限范围）
    if role in [1, 5]:  # 全部
        cursor.execute('''
            SELECT DISTINCT category FROM work_logs WHERE category IS NOT NULL AND category != ''
            ORDER BY category
        ''')
    elif role == 2 and managed_depts:
        placeholders = ','.join(['?'] * len(managed_depts))
        cursor.execute(f'''
            SELECT DISTINCT wl.category
            FROM work_logs wl
            JOIN users u ON wl.user_id = u.id
            WHERE u.department IN ({placeholders})
            AND wl.category IS NOT NULL AND wl.category != ''
            ORDER BY wl.category
        ''', managed_depts)
    elif role == 3:
        cursor.execute('''
            SELECT DISTINCT wl.category
            FROM work_logs wl
            JOIN users u ON wl.user_id = u.id
            WHERE u.department = ?
            AND wl.category IS NOT NULL AND wl.category != ''
            ORDER BY wl.category
        ''', (department,))
    categories = cursor.fetchall()

    # 获取可选的用户列表
    if role in [1, 5]:  # 全部用户
        cursor.execute('''
            SELECT id, real_name FROM users ORDER BY real_name
        ''')
    elif role == 2 and managed_depts:
        placeholders = ','.join(['?'] * len(managed_depts))
        cursor.execute(f'''
            SELECT id, real_name FROM users
            WHERE department IN ({placeholders}) AND role = 3
            ORDER BY real_name
        ''', managed_depts)
    elif role == 3:
        cursor.execute('''
            SELECT id, real_name FROM users
            WHERE department = ? ORDER BY real_name
        ''', (department,))
    else:
        cursor.execute('''
            SELECT id, real_name FROM users WHERE id = ?
        ''', (user_id,))
    users = cursor.fetchall()

    # 获取可选的部门列表
    if role in [1, 5]:
        cursor.execute('SELECT id, name FROM departments ORDER BY name')
    elif role == 2 and managed_depts:
        placeholders = ','.join(['?'] * len(managed_depts))
        cursor.execute(f'''
            SELECT id, name FROM departments
            WHERE id IN ({placeholders}) ORDER BY name
        ''', managed_depts)
    elif role == 3:
        cursor.execute('SELECT id, name FROM departments WHERE id = ?', (department,))
    else:
        cursor.execute('SELECT id, name FROM departments WHERE id = ?', (department,))
    departments = cursor.fetchall()

    conn.close()

    # 渲染模板
    return render_template(
        'work_log/advanced_search.html',
        logs=logs,
        categories=categories,
        users=users,
        departments=departments,
        period=period,
        category_filter=category_filter,
        user_filter=user_filter,
        dept_filter=dept_filter,
        start_date=custom_start or start_str,
        end_date=custom_end or end_str,
        user_role_name=get_role_name(role),
        now=datetime.now()
    )


@app.route('/work/summary')
@app.route('/work/summary/period')
@login_required
def work_summary():
    """
    周期汇总页面

    功能：
        对指定时间周期的工作日志进行汇总统计
        - 工作量概览（总日志数、工作天数、平均每天工作量）
        - 各类别工作明细和占比
        - 数据值累计
        - 自动生成文字总结报告

    支持：
        - 固定周期（今天/本周/本月/本季度/本年）
        - 自定义时间段
        - 权限控制（个人/部门/分管/全部）
    """
    user_id = session['user_id']
    role = session.get('role')
    department = session.get('department')
    managed_depts = session.get('managed_departments', [])

    # 获取时间周期参数
    period = request.args.get('period', 'month')
    custom_start = request.args.get('start_date', '')
    custom_end = request.args.get('end_date', '')

    # 计算日期范围
    today = datetime.now().date()
    if period == 'custom' and custom_start and custom_end:
        try:
            start_date = datetime.strptime(custom_start, '%Y-%m-%d').date()
            end_date = datetime.strptime(custom_end, '%Y-%m-%d').date()
        except:
            start_date = today.replace(day=1)
            end_date = today
    elif period == 'day':
        start_date = today
        end_date = today
    elif period == 'week':
        start_date = today - timedelta(days=today.weekday())
        end_date = start_date + timedelta(days=6)
    elif period == 'month':
        start_date = today.replace(day=1)
        if today.month == 12:
            end_date = today.replace(year=today.year + 1, month=1, day=1) - timedelta(days=1)
        else:
            end_date = today.replace(month=today.month + 1, day=1) - timedelta(days=1)
    elif period == 'quarter':
        quarter = (today.month - 1) // 3
        start_date = today.replace(month=quarter * 3 + 1, day=1)
        if quarter == 3:
            end_date = today.replace(year=today.year + 1, month=1, day=1) - timedelta(days=1)
        else:
            end_date = today.replace(month=quarter * 3 + 4, day=1) - timedelta(days=1)
    elif period == 'half_year':
        if today.month <= 6:
            start_date = today.replace(month=1, day=1)
            end_date = today.replace(month=6, day=30)
        else:
            start_date = today.replace(month=7, day=1)
            end_date = today.replace(month=12, day=31)
    elif period == 'year':
        start_date = today.replace(month=1, day=1)
        end_date = today.replace(month=12, day=31)
    else:  # 默认本月
        start_date = today.replace(day=1)
        if today.month == 12:
            end_date = today.replace(year=today.year + 1, month=1, day=1) - timedelta(days=1)
        else:
            end_date = today.replace(month=today.month + 1, day=1) - timedelta(days=1)

    start_str = start_date.strftime('%Y-%m-%d')
    end_str = end_date.strftime('%Y-%m-%d')

    conn = get_db()
    cursor = conn.cursor()

    # 根据角色构建查询条件
    if role in [1, 5]:  # 检察长和管理员 - 查看全部
        query = '''
            SELECT wl.*, u.real_name, d.name as dept_name
            FROM work_logs wl
            JOIN users u ON wl.user_id = u.id
            LEFT JOIN departments d ON u.department = d.id
            WHERE wl.log_date BETWEEN ? AND ?
            ORDER BY wl.log_date ASC, wl.created_at ASC
        '''
        cursor.execute(query, (start_str, end_str))
    elif role == 2:  # 分管领导 - 查看分管部门
        if managed_depts:
            placeholders = ','.join(['?'] * len(managed_depts))
            params = managed_depts + [start_str, end_str]
            query = f'''
                SELECT wl.*, u.real_name, d.name as dept_name
                FROM work_logs wl
                JOIN users u ON wl.user_id = u.id
                JOIN departments d ON u.department = d.id
                WHERE u.department IN ({placeholders})
                AND wl.log_date BETWEEN ? AND ?
                ORDER BY wl.log_date ASC, wl.created_at ASC
            '''
            cursor.execute(query, params)
        else:
            logs = []
    elif role == 3:  # 部门负责人 - 查看本部门
        query = '''
            SELECT wl.*, u.real_name, d.name as dept_name
            FROM work_logs wl
            JOIN users u ON wl.user_id = u.id
            JOIN departments d ON u.department = d.id
            WHERE u.department = ?
            AND wl.log_date BETWEEN ? AND ?
            ORDER BY wl.log_date ASC, wl.created_at ASC
        '''
        cursor.execute(query, (department, start_str, end_str))
    else:  # 普通干警 - 只看自己
        query = '''
            SELECT wl.*, u.real_name, d.name as dept_name
            FROM work_logs wl
            JOIN users u ON wl.user_id = u.id
            LEFT JOIN departments d ON u.department = d.id
            WHERE wl.user_id = ?
            AND wl.log_date BETWEEN ? AND ?
            ORDER BY wl.log_date ASC, wl.created_at ASC
        '''
        cursor.execute(query, (user_id, start_str, end_str))

    logs = cursor.fetchall()

    # 统计计算
    total_logs = len(logs)

    # 计算工作天数（有日志的天数）
    log_dates = set()
    for log in logs:
        if log['log_date']:
            log_dates.add(log['log_date'])
    work_days = len(log_dates)

    # 平均每天工作量
    avg_daily = round(total_logs / work_days, 1) if work_days > 0 else 0

    # 按业务类别分组统计
    category_stats = {}
    for log in logs:
        cat = log['category'] or '未分类'
        if cat not in category_stats:
            category_stats[cat] = {
                'count': 0,
                'data_value': 0,
                'logs': []
            }
        category_stats[cat]['count'] += 1
        try:
            data_val = float(log['data_value']) if log['data_value'] else 0
            category_stats[cat]['data_value'] += data_val
        except:
            pass

    # 按数据值排序类别
    sorted_categories = sorted(
        category_stats.items(),
        key=lambda x: x[1]['data_value'],
        reverse=True
    )

    # 计算各类别占比
    total_data_value = sum(cat[1]['data_value'] for cat in sorted_categories)
    category_details = []
    for cat, stats in sorted_categories:
        percentage = round(stats['data_value'] / total_data_value * 100, 1) if total_data_value > 0 else 0
        category_details.append({
            'category': cat,
            'count': stats['count'],
            'data_value': stats['data_value'],
            'percentage': percentage
        })

    # 获取部门名称
    if department:
        cursor.execute("SELECT name FROM departments WHERE id=?", (department,))
        dept_row = cursor.fetchone()
        dept_name = dept_row['name'] if dept_row else ""
    else:
        dept_name = ""

    conn.close()

    # 生成文字总结报告
    period_names = {
        'day': '今日',
        'week': '本周',
        'month': '本月',
        'quarter': '本季度',
        'half_year': '本半年',
        'year': '本年',
        'custom': f'{start_str} 至 {end_str}'
    }
    period_display = period_names.get(period, '本月')

    # 生成总结报告
    summary_lines = []

    # 角色范围说明
    if role in [1, 5]:
        scope_name = '全院'
    elif role == 2:
        scope_name = '分管部门'
    elif role == 3:
        scope_name = dept_name or '本部门'
    else:
        scope_name = '个人'

    summary_lines.append(f'【{period_display}工作汇总】')
    summary_lines.append(f'统计范围：{scope_name}')
    summary_lines.append('')
    summary_lines.append('一、工作量概览')
    summary_lines.append(f'  - 填报日志：{total_logs} 条')
    summary_lines.append(f'  - 工作天数：{work_days} 天')
    summary_lines.append(f'  - 日均工作量：{avg_daily} 条')
    summary_lines.append('')
    summary_lines.append('二、业务类别统计')
    if category_details:
        for detail in category_details[:5]:  # 只显示前5个类别
            summary_lines.append(f'  {detail["category"]}：{detail["count"]}条，数据值合计{detail["data_value"]}（占比{detail["percentage"]}%）')
        if len(category_details) > 5:
            summary_lines.append(f'  ... 其他{len(category_details)-5}个类别')
    else:
        summary_lines.append('  本周期暂无业务数据')
    summary_lines.append('')
    summary_lines.append('三、数据值累计')
    summary_lines.append(f'  总计：{total_data_value}')
    summary_lines.append('')

    # 总体评价
    if total_logs > 0:
        if total_logs >= 20:
           评价 = '工作饱满'
        elif total_logs >= 10:
            评价 = '工作正常'
        else:
            评价 = '工作量较少'
    else:
        评价 = '无工作记录'
    summary_lines.append(f'四、总体评价：{评价}')
    summary_lines.append('')
    summary_lines.append(f'统计时间：{datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')

    summary_text = '\n'.join(summary_lines)

    # 渲染模板
    return render_template(
        'work_log/summary.html',
        logs=logs,
        period=period,
        custom_start=custom_start,
        custom_end=custom_end,
        start_date=start_str,
        end_date=end_str,
        total_logs=total_logs,
        work_days=work_days,
        avg_daily=avg_daily,
        total_data_value=total_data_value,
        category_details=category_details,
        summary_text=summary_text,
        user_role_name=get_role_name(role),
        dept_name=dept_name,
        now=datetime.now()
    )


@app.route('/work/log/add', methods=['GET', 'POST'])
@login_required
def add_work_log():
    """
    新增工作日志

    GET: 显示新增表单
    POST: 保存日志
    """
    # 管理员不能添加日志
    if session.get('role') == 5:
        return render_template('error/no_permission.html', message='系统管理员账号无法新增工作日志')

    if request.method == 'POST':
        user_id = session['user_id']
        role = session['role']

        # 获取表单数据
        log_type = request.form.get('log_type', '日常工作')
        category = request.form.get('category', '').strip()
        content = request.form.get('content', '').strip()
        data_value = request.form.get('data_value', '')
        log_date = request.form.get('log_date', '')

        # 验证
        if not category or not log_date:
            return render_template(
                'work_log/form.html',
                error='业务类别和日期不能为空',
                today=get_today_str(),
                role=role
            )

        # 角色限制
        if role == 4:
            log_type = '日常工作'
        elif role == 3:
            if log_type not in ['日常工作', '阶段计划', '阶段总结']:
                log_type = '日常工作'

        # 处理数据值
        data_value = float(data_value) if data_value and float(data_value) > 0 else None

        conn = get_db()
        cursor = conn.cursor()

        try:
            # 插入日志
            cursor.execute('''
                INSERT INTO work_logs (user_id, log_type, category, content, data_value, log_date)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (user_id, log_type, category, content, data_value, log_date))

            conn.commit()
            log_audit(user_id, '新增工作日志', 'log', cursor.lastrowid, f"类别: {category}")

            return redirect(url_for('work_log_list'))

        except Exception as e:
            conn.rollback()
            return render_template(
                'work_log/form.html',
                error=f'保存失败: {str(e)}',
                today=get_today_str(),
                role=role
            )
        finally:
            conn.close()

    # GET请求
    role = session['role']
    return render_template('work_log/form.html', today=get_today_str(), role=role)


@app.route('/work/log/edit/<int:log_id>', methods=['GET', 'POST'])
@login_required
def edit_work_log(log_id):
    """
    编辑工作日志
    """
    if session.get('role') == 5:
        return render_template('error/no_permission.html', message='系统管理员账号无法编辑工作日志')

    conn = get_db()
    cursor = conn.cursor()

    # 获取日志
    cursor.execute('''
        SELECT wl.*, u.real_name FROM work_logs wl
        JOIN users u ON wl.user_id = u.id
        WHERE wl.id=?
    ''', (log_id,))
    log = cursor.fetchone()

    if not log:
        conn.close()
        return render_template('error/404.html'), 404

    # 权限检查
    user_id = session['user_id']
    role = session['role']
    can_edit = (role == 1) or (log['user_id'] == user_id)

    if not can_edit:
        conn.close()
        return render_template('error/no_permission.html', message='您无权编辑此日志')

    if request.method == 'POST':
        log_type = request.form.get('log_type', '日常工作')
        category = request.form.get('category', '').strip()
        content = request.form.get('content', '').strip()
        data_value = request.form.get('data_value', '')
        data_value = float(data_value) if data_value and float(data_value) > 0 else None

        try:
            cursor.execute('''
                UPDATE work_logs
                SET log_type=?, category=?, content=?, data_value=?, last_modified=CURRENT_TIMESTAMP
                WHERE id=?
            ''', (log_type, category, content, data_value, log_id))

            conn.commit()
            log_audit(user_id, '编辑工作日志', 'log', log_id, f"类别: {category}")

            return redirect(url_for('work_log_list'))

        except Exception as e:
            conn.rollback()
            return render_template(
                'work_log/form.html',
                log=log,
                error=f'更新失败: {str(e)}',
                role=role
            )
        finally:
            conn.close()

    conn.close()
    return render_template('work_log/form.html', log=log, role=role)


@app.route('/work/log/delete/<int:log_id>')
@login_required
def delete_work_log(log_id):
    """
    删除工作日志
    """
    conn = get_db()
    cursor = conn.cursor()

    # 获取日志
    cursor.execute('SELECT * FROM work_logs WHERE id=?', (log_id,))
    log = cursor.fetchone()

    if not log:
        conn.close()
        return redirect(url_for('work_log_list'))

    # 权限检查
    user_id = session['user_id']
    role = session['role']
    can_delete = (role == 1) or (log['user_id'] == user_id)

    if can_delete:
        log_audit(user_id, '删除工作日志', 'log', log_id, f"类别: {log['category']}")
        cursor.execute('DELETE FROM work_logs WHERE id=?', (log_id,))
        conn.commit()

    conn.close()
    return redirect(url_for('work_log_list'))


# ==============================================================================
# 汇报状态路由
# ==============================================================================

@app.route('/report/status', methods=['GET', 'POST'])
@login_required
@role_required([1])
def report_status():
    """
    检察长设置汇报状态

    GET: 显示状态设置页面
    POST: 更新状态
    """
    user_id = session['user_id']

    if request.method == 'POST':
        status = request.form.get('status', '繁忙')

        conn = get_db()
        conn.execute('''
            INSERT OR REPLACE INTO report_status (user_id, status, last_update)
            VALUES (?, ?, ?)
        ''', (user_id, status, datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
        conn.commit()
        conn.close()

        log_audit(user_id, '更新汇报状态', details=f"状态: {status}")
        return redirect(url_for('report_status'))

    # GET请求
    conn = get_db()
    cursor = conn.cursor()

    # 获取当前状态
    cursor.execute(
        "SELECT status, last_update FROM report_status WHERE user_id=?",
        (user_id,)
    )
    current_status = cursor.fetchone()

    # 如果没有状态，自动创建
    if not current_status:
        now = datetime.now()
        is_work_hour = 9 <= now.hour < 18 and now.weekday() < 5
        status = '繁忙' if is_work_hour else '下班'
        conn.execute('''
            INSERT INTO report_status (user_id, status, last_update)
            VALUES (?, ?, ?)
        ''', (user_id, status, now.strftime('%Y-%m-%d %H:%M:%S')))
        conn.commit()
        current_status = {'status': status, 'last_update': now.strftime('%Y-%m-%d %H:%M:%S')}

    conn.close()

    return render_template(
        'report/status.html',
        status=current_status,
        now=datetime.now()
    )


@app.route('/report/view')
@login_required
@role_required([2, 3])
def view_report_status():
    """
    查看检察长汇报状态（副检察长和部门负责人用）
    """
    conn = get_db()
    cursor = conn.cursor()

    # 获取检察长状态
    cursor.execute('''
        SELECT u.real_name, rs.status, rs.last_update
        FROM report_status rs
        JOIN users u ON rs.user_id = u.id
        WHERE u.role = 1
        ORDER BY rs.last_update DESC
        LIMIT 1
    ''')
    chief_status = cursor.fetchone()

    conn.close()

    now = datetime.now()
    is_work_hour = 9 <= now.hour < 18 and now.weekday() < 5

    if not chief_status:
        status_display = "下班" if not is_work_hour else "未设置"
        last_update = "-"
        chief_name = "检察长"
    else:
        status_display = chief_status['status']
        last_update = chief_status['last_update']
        chief_name = chief_status['real_name']

    return render_template(
        'report/view.html',
        status_display=status_display,
        status_class=get_status_class(status_display),
        last_update=last_update,
        chief_name=chief_name,
        now=now
    )


# ==============================================================================
# 管理员路由
# ==============================================================================

@app.route('/admin/users')
@login_required
@role_required([5])
def admin_users():
    """
    用户管理页面
    """
    conn = get_db()
    cursor = conn.cursor()

    # 获取所有用户
    cursor.execute('''
        SELECT u.*, d.name as dept_name,
               CASE u.role
                   WHEN 1 THEN '检察长'
                   WHEN 2 THEN '分管领导'
                   WHEN 3 THEN '部门负责人'
                   WHEN 4 THEN '普通干警'
                   WHEN 5 THEN '系统管理员'
               END as role_name
        FROM users u
        LEFT JOIN departments d ON u.department = d.id
        ORDER BY u.role, u.real_name
    ''')
    users = cursor.fetchall()

    # 获取分管关系
    cursor.execute('''
        SELECT ld.leader_id, d.name as dept_name
        FROM leader_departments ld
        JOIN departments d ON ld.department_id = d.id
    ''')
    leader_depts = cursor.fetchall()

    # 组织分管数据
    leader_dept_map = {}
    for row in leader_depts:
        lid = row['leader_id']
        if lid not in leader_dept_map:
            leader_dept_map[lid] = []
        leader_dept_map[lid].append(row['dept_name'])

    # 获取所有部门
    cursor.execute("SELECT * FROM departments ORDER BY sort_order")
    departments = cursor.fetchall()

    conn.close()

    return render_template(
        'admin/users.html',
        users=users,
        departments=departments,
        leader_dept_map=leader_dept_map
    )


@app.route('/admin/user/add', methods=['POST'])
@login_required
@role_required([5])
def add_user():
    """
    添加用户
    """
    username = request.form.get('username', '').strip()
    password = request.form.get('password', '')
    real_name = request.form.get('real_name', '').strip()
    role = int(request.form.get('role', 0))

    if not all([username, password, real_name]):
        return render_template('admin/users.html', error='请填写完整信息')

    if len(password) < 6:
        return render_template('admin/users.html', error='密码长度不能少于6位')

    conn = get_db()
    cursor = conn.cursor()

    try:
        # 检查用户名是否已存在
        cursor.execute("SELECT id FROM users WHERE username=?", (username,))
        if cursor.fetchone():
            return render_template('admin/users.html', error='用户名已存在')

        # 处理部门
        department = None
        if role in [3, 4]:  # 部门负责人和普通干警
            department = request.form.get('department')
            if not department:
                return render_template('admin/users.html', error='请选择所属部门')
            department = int(department)

        # 插入用户
        password_hash = hash_password(password)
        cursor.execute('''
            INSERT INTO users (username, password, real_name, role, department)
            VALUES (?, ?, ?, ?, ?)
        ''', (username, password_hash, real_name, role, department))

        new_user_id = cursor.lastrowid

        # 处理分管领导
        if role == 2:
            selected_depts = [int(d) for d in request.form.getlist('managed_departments') if d]

            # 检查冲突
            for dept_id in selected_depts:
                cursor.execute('''
                    SELECT u.real_name FROM leader_departments ld
                    JOIN users u ON ld.leader_id = u.id
                    WHERE ld.department_id=? AND u.role=2
                ''', (dept_id,))
                if cursor.fetchone():
                    conn.rollback()
                    return render_template('admin/users.html',
                        error=f'部门ID {dept_id} 已被其他分管领导管理')

            # 插入分管关系
            for dept_id in selected_depts:
                cursor.execute(
                    "INSERT INTO leader_departments (leader_id, department_id) VALUES (?, ?)",
                    (new_user_id, dept_id)
                )

        conn.commit()
        log_audit(session['user_id'], '添加用户', 'user', new_user_id, f"用户名: {username}")

        return redirect(url_for('admin_users'))

    except Exception as e:
        conn.rollback()
        return render_template('admin/users.html', error=f'添加失败: {str(e)}')
    finally:
        conn.close()


@app.route('/admin/user/reset/<int:user_id>')
@login_required
@role_required([5])
def reset_user_password(user_id):
    """重置用户密码"""
    if user_id == session['user_id']:
        return render_template('admin/users.html', error='不能重置自己的密码')

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("SELECT real_name FROM users WHERE id=?", (user_id,))
    user = cursor.fetchone()

    if user:
        password_hash = hash_password('123456')
        cursor.execute("UPDATE users SET password=? WHERE id=?", (password_hash, user_id))
        conn.commit()
        log_audit(session['user_id'], '重置密码', 'user', user_id, f"用户名: {user['real_name']}")

    conn.close()
    return redirect(url_for('admin_users'))


@app.route('/admin/user/delete/<int:user_id>')
@login_required
@role_required([5])
def delete_user(user_id):
    """删除用户"""
    if user_id == session['user_id']:
        return render_template('admin/users.html', error='不能删除自己')

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("SELECT real_name, role FROM users WHERE id=?", (user_id,))
    user = cursor.fetchone()

    if not user:
        conn.close()
        return redirect(url_for('admin_users'))

    if user['role'] == 1:
        conn.close()
        return render_template('admin/users.html', error='不能删除检察长')

    log_audit(session['user_id'], '删除用户', 'user', user_id, f"用户名: {user['real_name']}")
    cursor.execute("DELETE FROM users WHERE id=?", (user_id,))
    conn.commit()
    conn.close()

    return redirect(url_for('admin_users'))


@app.route('/admin/departments')
@login_required
@role_required([5])
def manage_departments():
    """
    部门管理页面
    """
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM departments ORDER BY sort_order")
    departments = cursor.fetchall()

    # 获取统计信息
    cursor.execute('''
        SELECT d.id, d.name as dept_name,
               COUNT(DISTINCT CASE WHEN u.role IN (3, 4) THEN u.id END) as user_count,
               COUNT(DISTINCT ld.leader_id) as leader_count
        FROM departments d
        LEFT JOIN users u ON d.id = u.department
        LEFT JOIN leader_departments ld ON d.id = ld.department_id
        GROUP BY d.id
        ORDER BY d.sort_order
    ''')
    stats_rows = cursor.fetchall()

    dept_stats = {row['id']: {
        'user_count': row['user_count'] or 0,
        'leader_count': row['leader_count'] or 0
    } for row in stats_rows}

    conn.close()

    return render_template(
        'admin/departments.html',
        departments=departments,
        dept_stats=dept_stats
    )


@app.route('/admin/department/add', methods=['POST'])
@login_required
@role_required([5])
def add_department():
    """添加部门"""
    name = request.form.get('name', '').strip()
    sort_order = int(request.form.get('sort_order', 999))

    if not name:
        return render_template('admin/departments.html', error='部门名称不能为空')

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("SELECT id FROM departments WHERE name=?", (name,))
    if cursor.fetchone():
        conn.close()
        return render_template('admin/departments.html', error='部门名称已存在')

    cursor.execute(
        "INSERT INTO departments (name, sort_order) VALUES (?, ?)",
        (name, sort_order)
    )
    conn.commit()
    conn.close()

    return redirect(url_for('manage_departments'))


@app.route('/admin/department/delete/<int:dept_id>')
@login_required
@role_required([5])
def delete_department(dept_id):
    """删除部门"""
    conn = get_db()
    cursor = conn.cursor()

    # 检查是否有用户
    cursor.execute("SELECT COUNT(*) FROM users WHERE department=?", (dept_id,))
    if cursor.fetchone()[0] > 0:
        conn.close()
        return render_template('admin/departments.html', error='该部门下还有用户，无法删除')

    # 检查是否有分管领导
    cursor.execute("SELECT COUNT(*) FROM leader_departments WHERE department_id=?", (dept_id,))
    if cursor.fetchone()[0] > 0:
        conn.close()
        return render_template('admin/departments.html', error='有分管领导管理该部门，无法删除')

    cursor.execute("DELETE FROM departments WHERE id=?", (dept_id,))
    conn.commit()
    conn.close()

    return redirect(url_for('manage_departments'))


# ==============================================================================
# 密码修改路由
# ==============================================================================

@app.route('/change_password', methods=['GET', 'POST'])
@login_required
def change_password():
    """修改密码"""
    if request.method == 'POST':
        old_pwd = request.form.get('old_password', '')
        new_pwd = request.form.get('new_password', '')
        confirm_pwd = request.form.get('confirm_password', '')

        if new_pwd != confirm_pwd:
            return render_template('change_password.html', error='两次输入的密码不一致')

        if len(new_pwd) < 6:
            return render_template('change_password.html', error='新密码长度不能少于6位')

        conn = get_db()
        cursor = conn.cursor()

        cursor.execute("SELECT password FROM users WHERE id=?", (session['user_id'],))
        user = cursor.fetchone()

        if not verify_password(user['password'], old_pwd):
            conn.close()
            return render_template('change_password.html', error='原密码错误')

        new_hash = hash_password(new_pwd)
        cursor.execute("UPDATE users SET password=? WHERE id=?", (new_hash, session['user_id']))
        conn.commit()
        conn.close()

        log_audit(session['user_id'], '修改密码')
        return render_template('change_password.html', success='密码修改成功')

    return render_template('change_password.html')


# ==============================================================================
# 应用启动
# ==============================================================================

if __name__ == '__main__':
    print("=" * 60)
    print("检察院内部办公平台")
    print("=" * 60)
    print("正在初始化数据库...")

    # 初始化数据库
    init_db()

    print()
    print("启动服务...")
    print("访问地址: http://localhost:5000")
    print("初始管理员账号: admin / 123456")
    print("=" * 60)

    # 启动应用
    app.run(host='0.0.0.0', port=5000, debug=False)
