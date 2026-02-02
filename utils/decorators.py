# -*- coding: utf-8 -*-
"""
================================================================================
装饰器模块
================================================================================
这个模块包含Flask应用中常用的装饰器，用于处理权限验证和审计日志。

💡 什么是装饰器？
    装饰器是Python的一个特性，可以用来修改函数的行为。
    放在路由函数前面，可以给路由添加额外的功能。

💡 包含的装饰器：
1. @login_required      : 检查用户是否已登录
2. @role_required       : 检查用户是否有特定角色
3. @audit_log           : 记录操作审计日志

作者：Matrix Agent
日期：2026-02-01
"""

from functools import wraps
from flask import redirect, url_for, session, render_template_string, request
from models import get_db


# ==============================================================================
# 登录验证装饰器
# ==============================================================================

def login_required(f):
    """
    登录验证装饰器

    功能说明：
        使用这个装饰器的路由，只有登录后才能访问。
        未登录用户会自动跳转到登录页面。

    使用方法：
        @app.route('/secret')
        @login_required
        def secret_page():
            return "只有登录用户才能看到这个页面！"

    原理：
        检查session中是否有'user_id'，
        如果没有则跳转到登录页面，
        如果有则正常执行原函数。
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # 检查用户是否已登录
        if 'user_id' not in session:
            # 记录未授权访问
            _log_audit_simple(0, '未授权访问', f"访问 {request.endpoint}")
            # 跳转到登录页面
            return redirect(url_for('login'))

        # 已登录，正常执行原函数
        return f(*args, **kwargs)

    return decorated_function


def role_required(allowed_roles):
    """
    角色权限验证装饰器

    功能说明：
        使用这个装饰器的路由，只有指定角色的用户才能访问。
        其他角色的用户会看到"权限不足"的提示。

    参数：
        allowed_roles (list): 允许访问的角色ID列表
            例如：[1, 2] 表示只有检察长和分管领导可以访问

    使用方法：
        @app.route('/admin')
        @login_required
        @role_required([5])  # 只有系统管理员可以访问
        def admin_page():
            return "管理员专属页面！"

    原理：
        检查session中的'role'是否在允许的角色列表中，
        如果不在则显示权限不足的提示。
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            # 先检查是否登录
            if 'user_id' not in session:
                return redirect(url_for('login'))

            # 检查角色权限
            user_role = session.get('role')
            if user_role not in allowed_roles:
                # 记录权限不足的访问尝试
                _log_audit_simple(
                    session.get('user_id'),
                    '权限不足',
                    f"尝试访问 {request.endpoint}"
                )
                # 返回权限不足的提示页面
                return render_template_string('''
                    <!DOCTYPE html>
                    <html>
                    <head>
                        <title>权限不足</title>
                        <meta charset="utf-8">
                        <style>
                            body {
                                font-family: 'Microsoft YaHei', sans-serif;
                                display: flex;
                                justify-content: center;
                                align-items: center;
                                height: 100vh;
                                margin: 0;
                                background: #f5f7fa;
                            }
                            .error-container {
                                text-align: center;
                                padding: 40px;
                                background: white;
                                border-radius: 10px;
                                box-shadow: 0 4px 12px rgba(0,0,0,0.1);
                            }
                            h1 { color: #dc3545; }
                            p { color: #666; }
                            a {
                                display: inline-block;
                                margin-top: 20px;
                                padding: 10px 20px;
                                background: #2c80ff;
                                color: white;
                                text-decoration: none;
                                border-radius: 5px;
                            }
                        </style>
                    </head>
                    <body>
                        <div class="error-container">
                            <h1>🚫 权限不足</h1>
                            <p>您无权访问此页面。</p>
                            <p>如需获取权限，请联系系统管理员。</p>
                            <a href="{{ url_for('index') }}">返回首页</a>
                        </div>
                    </body>
                    </html>
                '''), 403

            # 有权限，正常执行原函数
            return f(*args, **kwargs)

        return decorated_function
    return decorator


# ==============================================================================
# 审计日志装饰器
# ==============================================================================

def audit_log(action, target_type=None):
    """
    审计日志装饰器

    功能说明：
        自动记录用户操作到审计日志。

    参数：
        action (str): 操作类型，如 '登录系统', '新增日志', '删除用户' 等
        target_type (str): 操作对象类型，如 'user', 'log', 'department' 等

    使用方法：
        @app.route('/user/add')
        @login_required
        @role_required([5])
        @audit_log('新增用户', 'user')
        def add_user():
            # 这里添加用户的代码
            pass

    注意：
        这个装饰器要放在 @login_required 和 @role_required 后面
        因为需要先确认用户已登录并有权限
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            # 执行原函数
            result = f(*args, **kwargs)

            # 记录审计日志
            user_id = session.get('user_id', 0)
            _log_audit(user_id, action, target_type)

            return result
        return decorated_function
    return decorator


# ==============================================================================
# 审计日志记录函数
# ==============================================================================

def log_audit(user_id, action, target_type=None, target_id=None, details=None):
    """
    记录审计日志

    功能说明：
        将用户的操作记录到数据库中，便于后续追溯和审计。

    参数：
        user_id (int): 执行操作的用户ID
        action (str): 操作类型
        target_type (str): 操作对象类型（可选）
        target_id (int): 操作对象ID（可选）
        details (str): 详细信息（可选）

    使用示例：
        # 记录用户登录
        log_audit(user_id, '登录系统')

        # 记录删除日志
        log_audit(user_id, '删除工作日志', 'log', log_id, f"日志ID: {log_id}")

    注意：
        这个函数会捕获异常，不会因为日志记录失败而影响主流程
    """
    conn = get_db()
    try:
        conn.execute('''
            INSERT INTO audit_logs
            (user_id, action, target_type, target_id, details, ip_address, user_agent)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (
            user_id,
            action,
            target_type,
            target_id,
            details,
            request.remote_addr,
            request.user_agent.string if request.user_agent else None
        ))
        conn.commit()
    except Exception as e:
        # 日志记录失败不应影响主流程
        print(f"审计日志记录失败: {e}")
    finally:
        conn.close()


def _log_audit(user_id, action, target_type=None):
    """
    内部使用的简化审计日志记录函数

    参数：
        user_id: 用户ID
        action: 操作类型
        target_type: 对象类型
    """
    try:
        log_audit(user_id, action, target_type)
    except:
        pass


def _log_audit_simple(user_id, action, details):
    """
    内部使用的简化审计日志记录函数

    参数：
        user_id: 用户ID
        action: 操作类型
        details: 详细信息
    """
    try:
        log_audit(user_id, action, details=details)
    except:
        pass


# ==============================================================================
# 权限检查辅助函数
# ==============================================================================

def can_edit_log(user_id, log_user_id, role):
    """
    检查是否可以编辑某条日志

    参数：
        user_id: 当前用户ID
        log_user_id: 日志的创建者ID
        role: 当前用户角色

    返回：
        bool: 可以编辑返回True，否则返回False
    """
    # 检察长可以编辑所有日志
    if role == 1:
        return True
    # 其他人只能编辑自己的日志
    return user_id == log_user_id


def can_delete_log(user_id, log_user_id, role):
    """
    检查是否可以删除某条日志

    参数：
        user_id: 当前用户ID
        log_user_id: 日志的创建者ID
        role: 当前用户角色

    返回：
        bool: 可以删除返回True，否则返回False
    """
    # 检察长可以删除所有日志
    if role == 1:
        return True
    # 其他人只能删除自己的日志
    return user_id == log_user_id


def can_view_log(user_id, log_user_id, role, department, log_department=None, managed_depts=None):
    """
    检查是否可以查看某条日志

    参数：
        user_id: 当前用户ID
        log_user_id: 日志的创建者ID
        role: 当前用户角色
        department: 当前用户的部门ID
        log_department: 日志创建者的部门ID
        managed_depts: 当前用户管理的部门列表（分管领导用）

    返回：
        bool: 可以查看返回True，否则返回False
    """
    # 检察长和管理员可以查看所有
    if role in [1, 5]:
        return True

    # 普通用户只能看自己的
    if role == 4:
        return user_id == log_user_id

    # 部门负责人可以看本部门的
    if role == 3:
        return department == log_department

    # 分管领导可以看分管部门的
    if role == 2:
        return log_department in (managed_depts or [])

    return False


# ==============================================================================
# 演示装饰器的使用
# ==============================================================================

if __name__ == '__main__':
    print("=" * 60)
    print("装饰器模块说明")
    print("=" * 60)
    print("""
这个模块提供了几个实用的装饰器：

1. @login_required
   - 确保用户已登录才能访问
   - 未登录会自动跳转到登录页面

2. @role_required([角色ID列表])
   - 确保用户有特定角色才能访问
   - 例如：@role_required([5]) 表示只有管理员可以访问

3. @audit_log('操作类型', '对象类型')
   - 自动记录用户的操作到审计日志
   - 例如：@audit_log('新增用户', 'user')

使用示例：
    @app.route('/protected')
    @login_required
    @role_required([1, 5])  # 只有检察长和管理员可以访问
    @audit_log('访问受保护页面')
    def protected_page():
        return "这是受保护的页面！"
    """)
    print("=" * 60)
